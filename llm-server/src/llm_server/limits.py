import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from math import ceil
from time import monotonic
from time import monotonic_ns

from llm_server.backends.model_types import ChatMessage
from llm_server.backends.model_types import Model
from llm_server.backends.model_types import ModelName
from llm_server.backends.model_types import OverloadedError
from llm_server.backends.model_types import Provider
from llm_server.backends.model_types import ProviderError
from llm_server.backends.model_types import RefusalError
from llm_server.backends.model_types import Reply
from llm_server.backends.model_types import RequestError
from llm_server.bucket import LeakyBucket
from llm_server.cli_utils import prepare_messages
from llm_server.config_ import ModelConfiguration
from openai.types.shared import ReasoningEffort

log = logging.getLogger(__name__)
COOLDOWN_SECONDS = 60
DEADLINE_SECONDS = 90
PLANS = {Provider.CLAUDE: 'Claude', Provider.CODEX: 'ChatGPT'}


class RateLimitError(Exception):
    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(f'{message}; retry after {retry_after} s')
        self.retry_after = retry_after


@dataclass
class Credential:
    until: float = 0

    def check(self, plan: str) -> None:
        remaining = self.until - monotonic()
        if remaining > 0:
            raise RateLimitError(f'{plan} usage or rate limit reached', max(1, ceil(remaining)))


class ChatClient:
    def __init__(self, config: ModelConfiguration, model: Model, credential: Credential) -> None:
        self.name = config.name
        self.plan = PLANS[ModelName.parse(config.name).provider]
        self.model = model
        self.credential = credential
        self.bucket = LeakyBucket(
            monotonic_ns(), config.bucket_burst, config.bucket_rate_seconds * 1e9
        )

    async def query(
        self,
        messages: Sequence[ChatMessage],
        schema: dict[str, object] | None = None,
        max_tokens: int | None = None,
        reasoning_effort: ReasoningEffort = None,
    ) -> Reply:
        prepared = prepare_messages(messages, schema)
        model = self.model.with_options(max_tokens)
        queued = monotonic()
        self.credential.check(self.plan)
        now = monotonic_ns()
        backoff = self.bucket.get_backoff(now, 1.0) / 1e9
        if backoff > 0:
            raise RateLimitError(f'Request budget of {self.name} spent', max(1, ceil(backoff)))
        self.bucket.spend(now, 1.0)
        queue_wait = monotonic() - queued
        diagnostics = None
        try:
            async with asyncio.timeout(DEADLINE_SECONDS):
                reply = await model.query(
                    messages,
                    schema=schema,
                    reasoning_effort=reasoning_effort,
                    prepared=prepared,
                )
                diagnostics = reply.diagnostics
                return reply
        except OverloadedError as exc:
            diagnostics = exc.diagnostics
            raise
        except ProviderError as exc:
            diagnostics = exc.diagnostics
            status = diagnostics.api_status if diagnostics is not None else None
            if status == 429 or (
                status is None
                and str(exc) in {'Usage or rate limit', 'Usage limit or unavailable provider'}
            ):
                self.credential.until = max(self.credential.until, monotonic() + COOLDOWN_SECONDS)
                raise RateLimitError(
                    f'{self.plan} usage or rate limit reached', COOLDOWN_SECONDS
                ) from None
            raise
        except (RequestError, RefusalError) as exc:
            diagnostics = exc.diagnostics
            raise
        finally:
            if diagnostics is not None:
                log.info(
                    'model=%s effort=%s elapsed=%.3f queue_wait=%.3f exit=%s subtype=%s '
                    'is_error=%s api_status=%s turns=%s usage=%s models=%s',
                    self.name,
                    reasoning_effort,
                    diagnostics.elapsed,
                    queue_wait,
                    diagnostics.exit_code,
                    diagnostics.subtype.value,
                    diagnostics.is_error,
                    diagnostics.api_status,
                    diagnostics.turns,
                    diagnostics.usage,
                    list(diagnostics.models),
                )
