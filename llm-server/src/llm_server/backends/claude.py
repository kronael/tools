import asyncio
import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from enum import Enum
from pathlib import Path
from tempfile import NamedTemporaryFile
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Literal
from typing import Self
from typing import cast

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from jsonschema.protocols import Validator
from llm_server.backends.model_types import ChatMessage
from llm_server.backends.model_types import Diagnostics
from llm_server.backends.model_types import OverloadedError
from llm_server.backends.model_types import ProviderError
from llm_server.backends.model_types import RefusalError
from llm_server.backends.model_types import Reply
from llm_server.backends.model_types import RequestError
from llm_server.backends.model_types import Subtype
from llm_server.cli_utils import parse_members
from llm_server.cli_utils import prepare_messages
from llm_server.config_ import Configuration
from llm_server.process import spawn_process
from openai.types.shared import ReasoningEffort
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import JsonValue
from referencing import Registry
from referencing.exceptions import Unresolvable

IMAGES_NOTICE = (
    'Each name in square brackets below is an image file in the working directory. '
    'Read every one of them before answering.\n\n'
)


class _ErrorCode(Enum):
    EMPTY = ''
    UNKNOWN = 'unknown'
    RATE_LIMIT_ERROR = 'rate_limit_error'
    RATE_LIMIT_EXCEEDED = 'rate_limit_exceeded'
    USAGE_LIMIT = 'usage_limit'
    USAGE_LIMIT_REACHED = 'usage_limit_reached'
    OVERLOADED_ERROR = 'overloaded_error'

    @classmethod
    def _missing_(cls, value: object) -> _ErrorCode | None:
        return cls.UNKNOWN if isinstance(value, str) else None


class _StopReason(Enum):
    UNKNOWN = 'unknown'
    END_TURN = 'end_turn'
    MAX_TOKENS = 'max_tokens'
    STOP_SEQUENCE = 'stop_sequence'
    REFUSAL = 'refusal'
    TOOL_USE = 'tool_use'

    @classmethod
    def _missing_(cls, value: object) -> _StopReason | None:
        return cls.UNKNOWN if isinstance(value, str) else None


class _UsageKey(Enum):
    INPUT_TOKENS = 'input_tokens'
    OUTPUT_TOKENS = 'output_tokens'
    CACHE_READ_INPUT_TOKENS = 'cache_read_input_tokens'
    CACHE_CREATION_INPUT_TOKENS = 'cache_creation_input_tokens'


class _ClaudeResult(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)
    type: Literal['result']
    subtype: Subtype
    is_error: bool
    result: str = ''
    structured_output: JsonValue = None
    api_error_status: int | None = None
    error: str | None = None
    code: _ErrorCode | None = None
    stop_reason: _StopReason | None = None
    terminal_reason: str | None = None
    errors: list[str] = Field(default_factory=list)
    permission_denials: list[JsonValue] = Field(default_factory=list[JsonValue])
    num_turns: int | None = None
    usage: dict[str, JsonValue] = Field(default_factory=dict[str, JsonValue])
    model_usage: dict[str, JsonValue] = Field(
        default_factory=dict[str, JsonValue], alias='modelUsage'
    )


@dataclass(frozen=True, slots=True)
class Claude:
    name: str
    oauth_token: str = field(repr=False)
    max_tokens: int | None = None
    temp_dir: str | os.PathLike[str] | None = None

    @classmethod
    def from_config(cls, name: str, cfg: Configuration, temp_dir: Path) -> Self:
        token = cfg.secrets.claude_code_oauth_token
        return cls(name, token.get_secret_value() if token else '', temp_dir=temp_dir)

    def with_options(self, max_tokens: int | None) -> Self:
        return replace(self, max_tokens=max_tokens)

    def count_prompt_tokens(self, usage: dict[str, int]) -> int:
        return (
            usage.get('input_tokens', 0)
            + usage.get('cache_read_input_tokens', 0)
            + usage.get('cache_creation_input_tokens', 0)
        )

    async def query(
        self,
        messages: Sequence[ChatMessage],
        *,
        schema: dict[str, object] | None = None,
        reasoning_effort: ReasoningEffort = None,
        prepared: tuple[str, str] | None = None,
    ) -> Reply:
        system, user = prepared or prepare_messages(messages, schema)
        images = [image for message in messages for image in message.images]
        max_turns = (2 if schema is not None else 1) + len(images)
        if images:
            user = IMAGES_NOTICE + user
        args = [
            'claude',
            '-p',
            '--input-format',
            'text',
            '--output-format',
            'json',
            '--model',
            self.name,
            *(['--effort', reasoning_effort] if reasoning_effort is not None else []),
            '--max-turns',
            str(max_turns),
            '--tools',
            'Read' if images else '',
            '--no-session-persistence',
            '--safe-mode',
            '--restricted',
            '--setting-sources',
            '',
            '--strict-mcp-config',
            '--disable-slash-commands',
            '--no-chrome',
            '--permission-prompts',
            'none',
        ]
        if schema is not None:
            args.extend(('--json-schema', json.dumps(schema, allow_nan=False)))
        env = os.environ.copy()
        env.update(
            {
                'CLAUDE_CODE_OAUTH_TOKEN': self.oauth_token,
                'MAX_STRUCTURED_OUTPUT_RETRIES': '2',
                'CLAUDE_CODE_MAX_RETRIES': '0',
                'DISABLE_AUTOUPDATER': '1',
                'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1',
            }
        )
        if self.max_tokens is not None:
            env['CLAUDE_CODE_MAX_OUTPUT_TOKENS'] = str(self.max_tokens)
        started = monotonic()
        with (
            TemporaryDirectory(prefix='model-claude-', dir=self.temp_dir) as cwd,
            NamedTemporaryFile(
                'w', encoding='utf-8', prefix='model-claude-system-', dir=self.temp_dir
            ) as system_file,
        ):
            system_file.write(system if system.strip() else 'Respond to the user request.')
            system_file.flush()
            args.extend(('--system-prompt-file', system_file.name))
            for image in images:
                image_path = Path(cwd) / image.name
                image_path.write_bytes(image.data)
                args.extend(('--allowedTools', f'Read({image_path})'))
            async with spawn_process(
                *args,
                cwd=cwd,
                env=env,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            ) as proc:
                stdout, stderr = await proc.communicate(user.encode())
        diagnostics = Diagnostics(monotonic() - started, proc.returncode)
        try:
            decoded = json.loads(stdout, object_pairs_hook=parse_members)
            encoded = json.dumps(decoded, allow_nan=False)
            result = _ClaudeResult.model_validate_json(encoded)
        except ValueError, UnicodeError:
            if proc.returncode and stderr.startswith(
                (
                    b'error: unknown option',
                    b'error: invalid option',
                    b'error: unsupported option',
                )
            ):
                raise RequestError('Unsupported Claude Code flag', diagnostics) from None
            raise ProviderError('Invalid CLI result', diagnostics) from None
        models = [
            (name.replace(self.oauth_token, '***REDACTED***') if self.oauth_token else name)[:100]
            for name in result.model_usage
            if name.startswith('claude-')
        ][:16]
        diagnostics = Diagnostics(
            diagnostics.elapsed,
            diagnostics.exit_code,
            result.subtype,
            result.is_error,
            result.api_error_status,
            result.num_turns,
            {
                key.value: value
                for key in _UsageKey
                if type(value := result.usage.get(key.value)) is int
            },
            tuple(models),
        )
        status = result.api_error_status
        if (
            result.code is _ErrorCode.OVERLOADED_ERROR
            or result.error == _ErrorCode.OVERLOADED_ERROR.value
            or status == 529
        ):
            raise OverloadedError('Provider overloaded', diagnostics)
        if status in {408, 429} or (status is not None and status >= 500):
            raise ProviderError(f'API status {status}', diagnostics)
        transient = set(_ErrorCode) - {
            _ErrorCode.UNKNOWN,
            _ErrorCode.EMPTY,
            _ErrorCode.OVERLOADED_ERROR,
        }
        if result.code in transient or result.error in {code.value for code in transient}:
            raise ProviderError('Usage or rate limit', diagnostics)
        if status in {400, 401, 402, 403, 404, 422}:
            raise RequestError(f'API status {status}', diagnostics)
        if result.stop_reason is _StopReason.REFUSAL or result.subtype is Subtype.ERROR_REFUSAL:
            raise RefusalError('Model refused', diagnostics)
        if (
            proc.returncode != 0
            or result.subtype is not Subtype.SUCCESS
            or result.is_error
            or status is not None
            or result.error
            or result.code not in {None, _ErrorCode.EMPTY}
            or result.errors
            or result.permission_denials
            or result.terminal_reason not in {None, 'completed'}
            or result.stop_reason
            not in (
                {
                    None,
                    _StopReason.END_TURN,
                    _StopReason.STOP_SEQUENCE,
                    _StopReason.TOOL_USE,
                }
                if schema is not None
                else {
                    None,
                    _StopReason.END_TURN,
                    _StopReason.STOP_SEQUENCE,
                    _StopReason.MAX_TOKENS,
                }
            )
            or (result.num_turns is not None and not 1 <= result.num_turns <= max_turns)
        ):
            raise ProviderError('Unsuccessful CLI result', diagnostics)
        if schema is not None:
            if result.structured_output is None:
                raise ProviderError('Missing structured output', diagnostics)
            try:
                validator = cast(Validator, Draft202012Validator(schema, registry=Registry()))
                validator.validate(result.structured_output)
                text = json.dumps(result.structured_output, allow_nan=False)
            except ValidationError, ValueError, Unresolvable:
                raise ProviderError('Invalid structured output', diagnostics) from None
            return Reply(text, diagnostics)
        if not result.result.strip():
            raise ProviderError('Missing text result', diagnostics)
        finish_reason = 'length' if result.stop_reason is _StopReason.MAX_TOKENS else 'stop'
        return Reply(result.result, diagnostics, finish_reason)
