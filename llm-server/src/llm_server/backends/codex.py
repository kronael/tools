import asyncio
import json
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Self
from typing import cast

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from jsonschema.protocols import Validator
from llm_server.backends.model_types import ChatMessage
from llm_server.backends.model_types import Diagnostics
from llm_server.backends.model_types import OverloadedError
from llm_server.backends.model_types import ProviderError
from llm_server.backends.model_types import Reply
from llm_server.backends.model_types import RequestError
from llm_server.backends.model_types import Subtype
from llm_server.cli_utils import parse_members
from llm_server.cli_utils import prepare_messages
from llm_server.config_ import Configuration
from llm_server.config_ import codex_home
from llm_server.process import spawn_process
from openai.types.shared import ReasoningEffort
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from referencing import Registry
from referencing.exceptions import Unresolvable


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
        return cls.UNKNOWN if isinstance(value, str) else None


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


@dataclass(frozen=True, slots=True)
class Codex:
    name: str
    home: Path
    temp_dir: str | os.PathLike[str] | None = None

    @classmethod
    def from_config(
        cls,
        name: str,
        cfg: Configuration,  # noqa: ARG003 -- Model protocol.
        temp_dir: Path,
    ) -> Self:
        return cls(name, Path(codex_home()), temp_dir=temp_dir)

    def with_options(self, max_tokens: int | None) -> Self:
        if max_tokens is not None:
            raise RequestError('Codex does not support max_tokens')
        return self

    def count_prompt_tokens(self, usage: dict[str, int]) -> int:
        return usage.get('input_tokens', 0)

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
        generic_object = schema == {'type': 'object'}
        if generic_object:
            system = (system + '\n\n' if system.strip() else '') + (
                'Respond with one JSON object and no other text.'
            )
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
            '--disable',
            'apps',
            '--disable',
            'browser_use',
            '--disable',
            'computer_use',
            '--disable',
            'image_generation',
            '--disable',
            'plugins',
            '--disable',
            'shell_tool',
            '--disable',
            'unified_exec',
            '--disable',
            'multi_agent',
            '--disable',
            'multi_agent_v2',
            '--disable',
            'view_image',
            '--disable',
            'goals',
            '--disable',
            'sleep_tool',
            '--disable',
            'skill_search',
            '--disable',
            'tool_suggest',
            '--disable',
            'code_mode_host',
            '--disable',
            'code_mode',
            '--disable',
            'code_mode_only',
            '--disable',
            'workspace_dependencies',
            '--disable',
            'hooks',
            '--json',
            '--color',
            'never',
        ]
        for key, value in {
            **(
                {'model_reasoning_effort': reasoning_effort} if reasoning_effort is not None else {}
            ),
            'forced_login_method': 'chatgpt',
            'cli_auth_credentials_store': 'file',
            'web_search': 'disabled',
            'project_doc_max_bytes': 0,
            'tools.experimental_request_user_input.enabled': False,
            'tools.update_plan.enabled': False,
        }.items():
            encoded = json.dumps(value, ensure_ascii=False).replace('\x7f', '\\u007f')
            args.extend(('-c', f'{key}={encoded}'))
        env = os.environ.copy()
        env['CODEX_HOME'] = str(self.home.resolve())
        started = monotonic()
        with (
            TemporaryDirectory(prefix='model-codex-', dir=self.temp_dir) as cwd,
            TemporaryDirectory(prefix='model-codex-output-', dir=self.temp_dir) as artifacts,
        ):
            instructions_file = Path(artifacts).resolve() / 'instructions.txt'
            instructions_file.write_text(
                system if system.strip() else 'Respond to the user request.',
                encoding='utf-8',
            )
            encoded = json.dumps(str(instructions_file), ensure_ascii=False)
            args.extend(('-c', f'model_instructions_file={encoded}'))
            answer_file = Path(artifacts).resolve() / 'answer.txt'
            if schema is not None and not generic_object:
                schema_file = Path(artifacts).resolve() / 'schema.json'
                schema_file.write_text(json.dumps(schema, allow_nan=False))
                args.extend(('--output-schema', str(schema_file)))
            for image in images:
                image_file = Path(cwd).resolve() / image.name
                image_file.write_bytes(image.data)
                args.extend(('-i', str(image_file)))
            args.extend(('-o', str(answer_file), '-'))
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
            if proc.returncode and stderr.startswith(
                (
                    b'error: unexpected argument',
                    b'error: invalid value',
                    b'error: unknown option',
                    b'error: unsupported option',
                )
            ):
                raise RequestError('Unsupported Codex flag or option', diagnostics)
            try:
                events: list[_CodexEvent] = []
                for line in stdout.splitlines():
                    decoded = json.loads(line, object_pairs_hook=parse_members)
                    encoded = json.dumps(decoded, allow_nan=False)
                    events.append(_CodexEvent.model_validate_json(encoded))
            except ValueError, UnicodeError:
                raise ProviderError('Invalid CLI result', diagnostics) from None
            failures = [
                event
                for event in events
                if event.type in {_EventType.ERROR, _EventType.TURN_FAILED}
            ]
            completed = [event for event in events if event.type is _EventType.TURN_COMPLETED]
            subtype = (
                Subtype.ERROR_DURING_EXECUTION
                if failures
                else (Subtype.SUCCESS if completed else Subtype.UNKNOWN)
            )
            usage = completed[-1].usage if completed else None
            errors = [
                (event.error.message if event.error else event.message or '').lower()
                for event in failures
            ]
            statuses = [
                int(status)
                for error in errors
                for status in re.findall(
                    r'\b(?:http(?: status)?|status(?: code)?)[: =]+([45]\d{2})\b', error
                )
            ]
            transient_status = next(
                (status for status in statuses if status in {408, 429} or status >= 500),
                None,
            )
            diagnostics = Diagnostics(
                diagnostics.elapsed,
                diagnostics.exit_code,
                subtype,
                bool(failures) or proc.returncode != 0,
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
            if any('overloaded' in error or 'at capacity' in error for error in errors):
                raise OverloadedError('Provider overloaded', diagnostics)
            if transient_status is not None or any(
                code in error
                for error in errors
                for code in (
                    'rate limit',
                    'usage limit',
                    'too many requests',
                )
            ):
                raise ProviderError('Usage limit or unavailable provider', diagnostics)
            if any(status in {400, 401, 402, 403, 404, 422} for status in statuses) or any(
                code in error
                for error in errors
                for code in (
                    'unauthorized',
                    'authentication',
                    'not logged in',
                    'please log in',
                    'please run codex login',
                    'refresh token',
                    'token has expired',
                    'invalid model',
                    'model does not exist',
                    'not supported',
                    'invalid request',
                )
            ):
                raise RequestError('Invalid Codex request or authentication', diagnostics)
            if (
                proc.returncode != 0
                or failures
                or len(completed) != 1
                or events[-1].type is not _EventType.TURN_COMPLETED
                or usage is None
            ):
                raise ProviderError('Unsuccessful CLI result', diagnostics)
            try:
                text = answer_file.read_text(encoding='utf-8')
            except FileNotFoundError, UnicodeError:
                raise ProviderError('Missing or invalid text result', diagnostics) from None
            if not text.strip():
                raise ProviderError('Missing text result', diagnostics)
            if schema is not None:
                try:
                    answer = json.loads(text, object_pairs_hook=parse_members)
                    json.dumps(answer, allow_nan=False)
                    validator = cast(Validator, Draft202012Validator(schema, registry=Registry()))
                    validator.validate(answer)
                except ValueError, ValidationError, Unresolvable:
                    raise ProviderError('Invalid structured output', diagnostics) from None
            return Reply(text, diagnostics)
