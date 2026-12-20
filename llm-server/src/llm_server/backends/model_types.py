from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from enum import Enum
from pathlib import Path
from typing import Literal
from typing import Protocol
from typing import Self

from llm_server.config_ import Configuration
from openai.types.shared import ReasoningEffort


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
        return cls.UNKNOWN if isinstance(value, str) else None


@dataclass(frozen=True, slots=True)
class ModelName:
    provider: Provider
    name: str

    @classmethod
    def parse(cls, value: str) -> Self:
        provider, separator, name = value.partition('/')
        if not separator or not name.strip():
            raise RequestError('Model must use provider/model with a nonempty name')
        try:
            parsed = Provider(provider)
        except ValueError:
            raise RequestError('Unsupported model provider') from None
        return cls(parsed, name)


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


class RequestError(ValueError):
    def __init__(self, message: str, diagnostics: Diagnostics | None = None) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics


class RefusalError(ValueError):
    def __init__(self, message: str, diagnostics: Diagnostics | None = None) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics


class Model(Protocol):
    @property
    def name(self) -> str: ...

    @classmethod
    def from_config(cls, name: str, cfg: Configuration, temp_dir: Path) -> Self: ...

    def with_options(self, max_tokens: int | None) -> Self: ...

    def count_prompt_tokens(self, usage: dict[str, int]) -> int: ...

    async def query(
        self,
        messages: Sequence[ChatMessage],
        *,
        schema: dict[str, object] | None = None,
        reasoning_effort: ReasoningEffort = None,
        prepared: tuple[str, str] | None = None,
    ) -> Reply:
        """Start one child; the caller owns deadlines, budgets and history.

        `prepared` is the `prepare_messages` result, when the caller has it.

        ProviderError marks an unavailable or invalid result. RequestError marks
        invalid options or authentication. RefusalError marks explicit refusal.
        Executable errors and cancellation propagate unchanged. Diagnostics
        exclude prompts, raw provider payloads and stderr.
        """
        ...
