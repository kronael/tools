import json
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from enum import Enum
from typing import Literal
from typing import cast

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from jsonschema.protocols import Validator
from pydantic import BaseModel
from pydantic import JsonValue
from referencing import Registry

DEFAULT_SYSTEM_PROMPT = 'Respond to the user request.'
AUTH_ERROR_STATUSES = frozenset({401, 403})
CLIENT_ERROR_STATUSES = frozenset({400, 402, 404, 422})


class Provider(Enum):
    CLAUDE = 'claude'
    CODEX = 'codex'


class Role(Enum):
    SYSTEM = 'system'
    DEVELOPER = 'developer'
    USER = 'user'
    ASSISTANT = 'assistant'
    TOOL = 'tool'
    FUNCTION = 'function'


class Subtype(Enum):
    UNKNOWN = 'unknown'
    SUCCESS = 'success'
    ERROR_MAX_TURNS = 'error_max_turns'
    ERROR_MAX_STRUCTURED_OUTPUT_RETRIES = 'error_max_structured_output_retries'
    ERROR_DURING_EXECUTION = 'error_during_execution'
    ERROR_REFUSAL = 'error_refusal'

    @classmethod
    def _missing_(cls, value: object) -> Subtype | None:
        if not isinstance(value, str):
            return None
        return cls.UNKNOWN


@dataclass(frozen=True, slots=True)
class Image:
    name: str
    data: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: Role
    content: str
    images: tuple[Image, ...] = ()


@dataclass(frozen=True, slots=True)
class Prompt:
    system: str
    user: str
    images: tuple[Image, ...] = ()


@dataclass(frozen=True, slots=True)
class Diagnostics:
    elapsed: float
    exit_code: int | None
    subtype: Subtype = Subtype.UNKNOWN
    is_error: bool | None = None
    api_status: int | None = None
    turns: int | None = None
    usage: dict[str, int] = field(default_factory=dict[str, int])
    models: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Reply:
    text: str
    diagnostics: Diagnostics
    finish_reason: Literal['stop', 'length'] = 'stop'


class ProviderError(Exception):
    def __init__(self, message: str, diagnostics: Diagnostics | None = None) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics


class OverloadedError(ProviderError):
    pass


class UsageLimitError(ProviderError):
    pass


class AuthError(ProviderError):
    pass


class RequestError(ValueError):
    def __init__(self, message: str, diagnostics: Diagnostics | None = None) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics


class RefusalError(ValueError):
    def __init__(self, message: str, diagnostics: Diagnostics | None = None) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics


def is_transient_status(status: int) -> bool:
    return status in {408, 429} or status >= 500


def prepare_messages(
    messages: Sequence[ChatMessage],
    schema: dict[str, object] | None,
) -> Prompt:
    if schema is not None:
        try:
            Draft202012Validator.check_schema(schema)
            json.dumps(schema, allow_nan=False)
        except SchemaError, ValueError, TypeError:
            raise RequestError('Invalid JSON schema') from None
    system: list[str] = []
    user: list[str] = []
    history: list[dict[str, str]] = []
    has_non_user = False
    for message in messages:
        if message.role in (Role.SYSTEM, Role.DEVELOPER):
            system.append(message.content)
        else:
            history.append({'role': message.role.value, 'content': message.content})
            if message.role is not Role.USER:
                has_non_user = True
            else:
                user.append(message.content)
    return Prompt(
        '\n\n---\n\n'.join(system),
        json.dumps(history, ensure_ascii=False) if has_non_user else '\n\n---\n\n'.join(user),
        tuple(image for message in messages for image in message.images),
    )


def _parse_members(members: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    result: dict[str, JsonValue] = {}
    for key, value in members:
        if key in result:
            raise ValueError('Duplicate JSON member')
        result[key] = value
    return result


def parse_json(raw: bytes | str) -> JsonValue:
    decoded: JsonValue = json.loads(raw, object_pairs_hook=_parse_members)
    json.dumps(decoded, allow_nan=False)
    return decoded


def parse_json_model[M: BaseModel](model: type[M], raw: bytes | str) -> M:
    decoded: JsonValue = json.loads(raw, object_pairs_hook=_parse_members)
    encoded = json.dumps(decoded, allow_nan=False)
    return model.model_validate_json(encoded)


def validate_schema_value(value: JsonValue, schema: dict[str, object]) -> None:
    validator = cast(Validator, Draft202012Validator(schema, registry=Registry()))
    validator.validate(value)
