import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from math import ceil
from time import monotonic
from time import monotonic_ns

from llm_server.backend import AuthError
from llm_server.backend import ChatMessage
from llm_server.backend import Provider
from llm_server.backend import ProviderError
from llm_server.backend import RefusalError
from llm_server.backend import Reply
from llm_server.backend import RequestError
from llm_server.backend import UsageLimitError
from llm_server.backend import prepare_messages
from llm_server.claude import Claude
from llm_server.codex import Codex
from llm_server.config import ModelConfiguration
from openai.types.shared import ReasoningEffort

type Backend = Claude | Codex

log = logging.getLogger(__name__)
COOLDOWN_SECONDS = 60
DEADLINE_SECONDS = 90
PLANS = {Provider.CLAUDE: 'Claude', Provider.CODEX: 'ChatGPT'}


class LeakyBucket:
    def __init__(self, now: int, burst: float, interval: float) -> None:
        self.burst = burst
        self.rate = burst / interval
        self.bucket = burst
        self.last_refill = now

    def backoff(self, now: int, budget: float = 1.0) -> float:
        level = min(self.burst, self.bucket + self.rate * (now - self.last_refill))
        return max(0.0, (budget - level) / self.rate)

    def spend(self, now: int, budget: float = 1.0) -> None:
        self.bucket = min(self.burst, self.bucket + self.rate * (now - self.last_refill)) - budget
        self.last_refill = now


class RateLimitError(Exception):
    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(f'{message}; retry after {retry_after} s')
        self.retry_after = retry_after


@dataclass
class Credential:
    until: float = 0
    auth_failed: bool = False

    def is_ready(self, now: float) -> bool:
        return self.until <= now and not self.auth_failed

    def check(self, plan: str) -> None:
        remaining = self.until - monotonic()
        if remaining > 0:
            raise RateLimitError(f'{plan} usage or rate limit reached', max(1, ceil(remaining)))


class ChatClient:
    def __init__(self, config: ModelConfiguration, model: Backend, credential: Credential) -> None:
        provider, _ = config.split_name()
        self.name = config.name
        self.plan = PLANS[provider]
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
        if max_tokens is not None and isinstance(self.model, Codex):
            raise RequestError('Codex does not support max_tokens')
        self.credential.check(self.plan)
        now = monotonic_ns()
        backoff = self.bucket.backoff(now) / 1e9
        if backoff > 0:
            raise RateLimitError(f'Request budget of {self.name} spent', max(1, ceil(backoff)))
        self.bucket.spend(now, 1.0)
        diagnostics = None
        try:
            async with asyncio.timeout(DEADLINE_SECONDS):
                if isinstance(self.model, Claude):
                    reply = await self.model.query(
                        messages,
                        schema=schema,
                        max_tokens=max_tokens,
                        reasoning_effort=reasoning_effort,
                        prepared=prepared,
                    )
                else:
                    reply = await self.model.query(
                        messages,
                        schema=schema,
                        reasoning_effort=reasoning_effort,
                        prepared=prepared,
                    )
                self.credential.auth_failed = False
                diagnostics = reply.diagnostics
                return reply
        except UsageLimitError as exc:
            diagnostics = exc.diagnostics
            self.credential.until = max(self.credential.until, monotonic() + COOLDOWN_SECONDS)
            raise RateLimitError(
                f'{self.plan} usage or rate limit reached', COOLDOWN_SECONDS
            ) from None
        except AuthError as exc:
            diagnostics = exc.diagnostics
            self.credential.auth_failed = True
            log.error('model=%s authentication failed: %s', self.name, exc)  # noqa: TRY400 -- a failed login needs no traceback
            raise
        except (ProviderError, RequestError, RefusalError) as exc:
            diagnostics = exc.diagnostics
            raise
        finally:
            if diagnostics is not None:
                log.info(
                    'model=%s effort=%s elapsed=%.3f exit=%s subtype=%s '
                    'is_error=%s api_status=%s turns=%s usage=%s models=%s',
                    self.name,
                    reasoning_effort,
                    diagnostics.elapsed,
                    diagnostics.exit_code,
                    diagnostics.subtype.value,
                    diagnostics.is_error,
                    diagnostics.api_status,
                    diagnostics.turns,
                    diagnostics.usage,
                    list(diagnostics.models),
                )
