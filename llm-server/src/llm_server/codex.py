import json
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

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
from llm_server.backend import Reply
from llm_server.backend import RequestError
from llm_server.backend import Subtype
from llm_server.backend import UsageLimitError
from llm_server.backend import is_transient_status
from llm_server.backend import parse_json
from llm_server.backend import parse_json_model
from llm_server.backend import prepare_messages
from llm_server.backend import validate_schema_value
from llm_server.process import run_process
from openai.types.shared import ReasoningEffort
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from referencing.exceptions import Unresolvable

_DISABLED_FEATURES = (
    'apps',
    'browser_use',
    'computer_use',
    'image_generation',
    'plugins',
    'shell_tool',
    'unified_exec',
    'multi_agent',
    'multi_agent_v2',
    'view_image',
    'goals',
    'sleep_tool',
    'skill_search',
    'tool_suggest',
    'code_mode_host',
    'code_mode',
    'code_mode_only',
    'workspace_dependencies',
    'hooks',
)
_FIXED_SETTINGS: tuple[tuple[str, str | int | bool], ...] = (
    ('forced_login_method', 'chatgpt'),
    ('cli_auth_credentials_store', 'file'),
    ('web_search', 'disabled'),
    ('project_doc_max_bytes', 0),
    ('tools.experimental_request_user_input.enabled', False),
    ('tools.update_plan.enabled', False),
)
_UNSUPPORTED_OPTIONS = (
    b'error: unexpected argument',
    b'error: invalid value',
    b'error: unknown option',
    b'error: unsupported option',
)
_HTTP_STATUS_RE = re.compile(r'\b(?:http(?: status)?|status(?: code)?)[: =]+([45]\d{2})\b')
_OVERLOAD_PHRASES = ('overloaded', 'at capacity')
_USAGE_LIMIT_PHRASES = ('rate limit', 'usage limit', 'too many requests')
_AUTH_PHRASES = (
    'unauthorized',
    'authentication',
    'not logged in',
    'please log in',
    'please run codex login',
    'refresh token',
    'token has expired',
)
_REQUEST_PHRASES = ('invalid model', 'model does not exist', 'not supported', 'invalid request')


class _EventType(Enum):
    UNKNOWN = 'unknown'
    ERROR = 'error'
    THREAD_STARTED = 'thread.started'
    TURN_STARTED = 'turn.started'
    TURN_FAILED = 'turn.failed'
    TURN_COMPLETED = 'turn.completed'
    ITEM_STARTED = 'item.started'
    ITEM_UPDATED = 'item.updated'
    ITEM_COMPLETED = 'item.completed'

    @classmethod
    def _missing_(cls, value: object) -> _EventType | None:
        if not isinstance(value, str):
            return None
        return cls.UNKNOWN


class _CodexError(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)
    message: str


class _CodexUsage(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)
    input_tokens: int = Field(ge=0)
    cached_input_tokens: int = Field(ge=0)
    cache_write_input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(ge=0)
    reasoning_output_tokens: int = Field(default=0, ge=0)


class _CodexEvent(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)
    type: _EventType
    usage: _CodexUsage | None = None
    error: _CodexError | None = None
    message: str | None = None


def _encode_setting(key: str, value: str | int | bool) -> str:
    encoded = json.dumps(value, ensure_ascii=False).replace('\x7f', '\\u007f')
    return f'{key}={encoded}'


def _classify_events(
    events: list[_CodexEvent], elapsed: float, returncode: int | None
) -> Diagnostics:
    failures = [
        event for event in events if event.type in {_EventType.ERROR, _EventType.TURN_FAILED}
    ]
    completed = [event for event in events if event.type is _EventType.TURN_COMPLETED]
    subtype = (
        Subtype.ERROR_DURING_EXECUTION
        if failures
        else (Subtype.SUCCESS if completed else Subtype.UNKNOWN)
    )
    usage = completed[-1].usage if completed else None
    errors = [
        (event.error.message if event.error else event.message or '').lower() for event in failures
    ]
    statuses = [int(match) for error in errors for match in _HTTP_STATUS_RE.findall(error)]
    transient_status = next((status for status in statuses if is_transient_status(status)), None)
    diagnostics = Diagnostics(
        elapsed,
        returncode,
        subtype,
        bool(failures) or returncode != 0,
        api_status=transient_status or next(iter(statuses), None),
        turns=len(completed),
        usage=(
            {
                'input_tokens': usage.input_tokens,
                'output_tokens': usage.output_tokens,
                'cache_read_input_tokens': usage.cached_input_tokens,
                'cache_creation_input_tokens': usage.cache_write_input_tokens,
                'reasoning_output_tokens': usage.reasoning_output_tokens,
            }
            if usage is not None
            else {}
        ),
    )
    if any(phrase in error for error in errors for phrase in _OVERLOAD_PHRASES):
        raise OverloadedError('Provider overloaded', diagnostics)
    has_usage_limit = any(phrase in error for error in errors for phrase in _USAGE_LIMIT_PHRASES)
    if transient_status == 429 or (transient_status is None and has_usage_limit):
        raise UsageLimitError('Usage limit or unavailable provider', diagnostics)
    if transient_status is not None:
        raise ProviderError('Usage limit or unavailable provider', diagnostics)
    if any(status in AUTH_ERROR_STATUSES for status in statuses) or any(
        phrase in error for error in errors for phrase in _AUTH_PHRASES
    ):
        raise AuthError('Codex authentication failed', diagnostics)
    if any(status in CLIENT_ERROR_STATUSES for status in statuses) or any(
        phrase in error for error in errors for phrase in _REQUEST_PHRASES
    ):
        raise RequestError('Invalid Codex request', diagnostics)
    if (
        returncode != 0
        or failures
        or len(completed) != 1
        or events[-1].type is not _EventType.TURN_COMPLETED
        or usage is None
    ):
        raise ProviderError('Unsuccessful CLI result', diagnostics)
    return diagnostics


@dataclass(frozen=True, slots=True)
class Codex:
    name: str
    home: Path
    temp_dir: str | os.PathLike[str] | None = None

    def count_prompt_tokens(self, usage: dict[str, int]) -> int:
        return usage.get('input_tokens', 0)

    async def query(
        self,
        messages: Sequence[ChatMessage],
        *,
        schema: dict[str, object] | None = None,
        reasoning_effort: ReasoningEffort = None,
        prepared: Prompt | None = None,
    ) -> Reply:
        prompt = prepared or prepare_messages(messages, schema)
        images = [image for message in messages for image in message.images]
        generic_object = schema == {'type': 'object'}
        system = prompt.system
        if generic_object:
            prefix = system + '\n\n' if system.strip() else ''
            system = prefix + 'Respond with one JSON object and no other text.'
        args = [
            'codex',
            'exec',
            '--model',
            self.name,
            '--sandbox',
            'read-only',
            '--ephemeral',
            '--skip-git-repo-check',
            '--ignore-user-config',
            '--ignore-rules',
        ]
        for feature in _DISABLED_FEATURES:
            args.extend(('--disable', feature))
        args.extend(('--json', '--color', 'never'))
        if reasoning_effort is not None:
            args.extend(('-c', _encode_setting('model_reasoning_effort', reasoning_effort)))
        for key, value in _FIXED_SETTINGS:
            args.extend(('-c', _encode_setting(key, value)))
        env = os.environ | {'CODEX_HOME': str(self.home.resolve())}
        started = monotonic()
        with (
            TemporaryDirectory(prefix='model-codex-', dir=self.temp_dir) as cwd,
            TemporaryDirectory(prefix='model-codex-output-', dir=self.temp_dir) as artifacts,
        ):
            artifacts_dir = Path(artifacts).resolve()
            instructions_file = artifacts_dir / 'instructions.txt'
            instructions_file.write_text(
                system if system.strip() else DEFAULT_SYSTEM_PROMPT, encoding='utf-8'
            )
            args.extend(('-c', _encode_setting('model_instructions_file', str(instructions_file))))
            answer_file = artifacts_dir / 'answer.txt'
            if schema is not None and not generic_object:
                schema_file = artifacts_dir / 'schema.json'
                schema_file.write_text(json.dumps(schema, allow_nan=False))
                args.extend(('--output-schema', str(schema_file)))
            cwd_dir = Path(cwd).resolve()
            for image in images:
                image_file = cwd_dir / image.name
                image_file.write_bytes(image.data)
                args.extend(('-i', str(image_file)))
            args.extend(('-o', str(answer_file), '-'))
            proc = await run_process(args, cwd=cwd, env=env, stdin=prompt.user.encode())
            answer_bytes = answer_file.read_bytes() if answer_file.exists() else None
        elapsed = monotonic() - started
        base = Diagnostics(elapsed, proc.returncode)
        if proc.returncode and proc.stderr.startswith(_UNSUPPORTED_OPTIONS):
            raise RequestError('Unsupported Codex flag or option', base)
        try:
            events = [parse_json_model(_CodexEvent, line) for line in proc.stdout.splitlines()]
        except ValueError, UnicodeError:
            raise ProviderError('Invalid CLI result', base) from None
        diagnostics = _classify_events(events, elapsed, proc.returncode)
        if answer_bytes is None:
            raise ProviderError('Missing or invalid text result', diagnostics)
        try:
            text = answer_bytes.decode('utf-8')
        except UnicodeError:
            raise ProviderError('Missing or invalid text result', diagnostics) from None
        if not text.strip():
            raise ProviderError('Missing text result', diagnostics)
        if schema is not None:
            try:
                validate_schema_value(parse_json(text), schema)
            except ValueError, ValidationError, Unresolvable:
                raise ProviderError('Invalid structured output', diagnostics) from None
        return Reply(text, diagnostics)
