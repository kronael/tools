import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from enum import Enum
from pathlib import Path
from tempfile import NamedTemporaryFile
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Literal

from jsonschema.exceptions import ValidationError
from llm_server.backend import AUTH_ERROR_STATUSES
from llm_server.backend import CLIENT_ERROR_STATUSES
from llm_server.backend import DEFAULT_SYSTEM_PROMPT
from llm_server.backend import AuthError
from llm_server.backend import ChatMessage
from llm_server.backend import Diagnostics
from llm_server.backend import OverloadedError
from llm_server.backend import Prompt
from llm_server.backend import ProviderError
from llm_server.backend import RefusalError
from llm_server.backend import Reply
from llm_server.backend import RequestError
from llm_server.backend import Subtype
from llm_server.backend import UsageLimitError
from llm_server.backend import is_transient_status
from llm_server.backend import parse_json_model
from llm_server.backend import prepare_messages
from llm_server.backend import validate_schema_value
from llm_server.process import ProcessResult
from llm_server.process import run_process
from openai.types.shared import ReasoningEffort
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import JsonValue
from referencing.exceptions import Unresolvable

IMAGES_NOTICE = (
    'Each name in square brackets below is an image file in the working directory. '
    'Read every one of them before answering.\n\n'
)
_ISOLATION_ARGS = (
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
)
_FIXED_ENV = {
    'MAX_STRUCTURED_OUTPUT_RETRIES': '2',
    'CLAUDE_CODE_MAX_RETRIES': '0',
    'DISABLE_AUTOUPDATER': '1',
    'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1',
}
_USAGE_KEYS = (
    'input_tokens',
    'output_tokens',
    'cache_read_input_tokens',
    'cache_creation_input_tokens',
)
_UNSUPPORTED_OPTIONS = (
    b'error: unknown option',
    b'error: invalid option',
    b'error: unsupported option',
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
        if not isinstance(value, str):
            return None
        return cls.UNKNOWN


_USAGE_LIMIT_CODES = frozenset(
    {
        _ErrorCode.RATE_LIMIT_ERROR,
        _ErrorCode.RATE_LIMIT_EXCEEDED,
        _ErrorCode.USAGE_LIMIT,
        _ErrorCode.USAGE_LIMIT_REACHED,
    }
)
_USAGE_LIMIT_NAMES = frozenset(code.value for code in _USAGE_LIMIT_CODES)


class _StopReason(Enum):
    UNKNOWN = 'unknown'
    END_TURN = 'end_turn'
    MAX_TOKENS = 'max_tokens'
    STOP_SEQUENCE = 'stop_sequence'
    REFUSAL = 'refusal'
    TOOL_USE = 'tool_use'

    @classmethod
    def _missing_(cls, value: object) -> _StopReason | None:
        if not isinstance(value, str):
            return None
        return cls.UNKNOWN


_TEXT_STOPS = frozenset(
    {None, _StopReason.END_TURN, _StopReason.STOP_SEQUENCE, _StopReason.MAX_TOKENS}
)
_SCHEMA_STOPS = frozenset(
    {None, _StopReason.END_TURN, _StopReason.STOP_SEQUENCE, _StopReason.TOOL_USE}
)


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


def _classify_result(
    result: _ClaudeResult,
    diagnostics: Diagnostics,
    schema: dict[str, object] | None,
    max_turns: int,
) -> Reply:
    status = result.api_error_status
    if (
        result.code is _ErrorCode.OVERLOADED_ERROR
        or result.error == _ErrorCode.OVERLOADED_ERROR.value
        or status == 529
    ):
        raise OverloadedError('Provider overloaded', diagnostics)
    if status == 429:
        raise UsageLimitError('API status 429', diagnostics)
    if status is not None and is_transient_status(status):
        raise ProviderError(f'API status {status}', diagnostics)
    if result.code in _USAGE_LIMIT_CODES or result.error in _USAGE_LIMIT_NAMES:
        if status is None:
            raise UsageLimitError('Usage or rate limit', diagnostics)
        raise ProviderError('Usage or rate limit', diagnostics)
    if status in AUTH_ERROR_STATUSES:
        raise AuthError(f'API status {status}', diagnostics)
    if status in CLIENT_ERROR_STATUSES:
        raise RequestError(f'API status {status}', diagnostics)
    if result.stop_reason is _StopReason.REFUSAL or result.subtype is Subtype.ERROR_REFUSAL:
        raise RefusalError('Model refused', diagnostics)
    allowed_stops = _SCHEMA_STOPS if schema is not None else _TEXT_STOPS
    if (
        diagnostics.exit_code != 0
        or result.subtype is not Subtype.SUCCESS
        or result.is_error
        or status is not None
        or result.error
        or result.code not in {None, _ErrorCode.EMPTY}
        or result.errors
        or result.permission_denials
        or result.terminal_reason not in {None, 'completed'}
        or result.stop_reason not in allowed_stops
        or (result.num_turns is not None and not 1 <= result.num_turns <= max_turns)
    ):
        raise ProviderError('Unsuccessful CLI result', diagnostics)
    if schema is not None:
        if result.structured_output is None:
            raise ProviderError('Missing structured output', diagnostics)
        try:
            validate_schema_value(result.structured_output, schema)
            text = json.dumps(result.structured_output, allow_nan=False)
        except ValidationError, ValueError, Unresolvable:
            raise ProviderError('Invalid structured output', diagnostics) from None
        return Reply(text, diagnostics)
    if not result.result.strip():
        raise ProviderError('Missing text result', diagnostics)
    finish_reason = 'length' if result.stop_reason is _StopReason.MAX_TOKENS else 'stop'
    return Reply(result.result, diagnostics, finish_reason)


@dataclass(frozen=True, slots=True)
class Claude:
    name: str
    oauth_token: str = field(repr=False)
    temp_dir: str | os.PathLike[str] | None = None

    def count_prompt_tokens(self, usage: dict[str, int]) -> int:
        return (
            usage.get('input_tokens', 0)
            + usage.get('cache_read_input_tokens', 0)
            + usage.get('cache_creation_input_tokens', 0)
        )

    def _parse_result(
        self, proc: ProcessResult, elapsed: float
    ) -> tuple[_ClaudeResult, Diagnostics]:
        base = Diagnostics(elapsed, proc.returncode)
        try:
            result = parse_json_model(_ClaudeResult, proc.stdout)
        except ValueError, UnicodeError:
            if proc.returncode and proc.stderr.startswith(_UNSUPPORTED_OPTIONS):
                raise RequestError('Unsupported Claude Code flag', base) from None
            raise ProviderError('Invalid CLI result', base) from None
        models = [
            (name.replace(self.oauth_token, '***REDACTED***') if self.oauth_token else name)[:100]
            for name in result.model_usage
            if name.startswith('claude-')
        ][:16]
        usage = {key: value for key in _USAGE_KEYS if type(value := result.usage.get(key)) is int}
        diagnostics = Diagnostics(
            elapsed,
            proc.returncode,
            result.subtype,
            result.is_error,
            result.api_error_status,
            result.num_turns,
            usage,
            tuple(models),
        )
        return result, diagnostics

    async def query(
        self,
        messages: Sequence[ChatMessage],
        *,
        schema: dict[str, object] | None = None,
        max_tokens: int | None = None,
        reasoning_effort: ReasoningEffort = None,
        prepared: Prompt | None = None,
    ) -> Reply:
        prompt = prepared or prepare_messages(messages, schema)
        images = [image for message in messages for image in message.images]
        max_turns = (2 if schema is not None else 1) + len(images)
        user = IMAGES_NOTICE + prompt.user if images else prompt.user
        args = [
            'claude',
            '-p',
            '--input-format',
            'text',
            '--output-format',
            'json',
            '--model',
            self.name,
        ]
        if reasoning_effort is not None:
            args.extend(('--effort', reasoning_effort))
        args.extend(('--max-turns', str(max_turns), '--tools', 'Read' if images else ''))
        args.extend(_ISOLATION_ARGS)
        if schema is not None:
            args.extend(('--json-schema', json.dumps(schema, allow_nan=False)))
        env = os.environ | _FIXED_ENV | {'CLAUDE_CODE_OAUTH_TOKEN': self.oauth_token}
        if max_tokens is not None:
            env['CLAUDE_CODE_MAX_OUTPUT_TOKENS'] = str(max_tokens)
        started = monotonic()
        with (
            TemporaryDirectory(prefix='model-claude-', dir=self.temp_dir) as cwd,
            NamedTemporaryFile(
                'w', encoding='utf-8', prefix='model-claude-system-', dir=self.temp_dir
            ) as system_file,
        ):
            system_file.write(prompt.system if prompt.system.strip() else DEFAULT_SYSTEM_PROMPT)
            system_file.flush()
            args.extend(('--system-prompt-file', system_file.name))
            for image in images:
                image_path = Path(cwd) / image.name
                image_path.write_bytes(image.data)
                args.extend(('--allowedTools', f'Read({image_path})'))
            proc = await run_process(args, cwd=cwd, env=env, stdin=user.encode())
        result, diagnostics = self._parse_result(proc, monotonic() - started)
        return _classify_result(result, diagnostics, schema, max_turns)
