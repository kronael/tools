from collections.abc import Awaitable
from collections.abc import Callable

from aiohttp import web
from llm_server.backends.model_types import OverloadedError
from llm_server.backends.model_types import ProviderError
from llm_server.backends.model_types import RefusalError
from llm_server.backends.model_types import RequestError
from llm_server.handlers.completions import completions
from llm_server.handlers.models import models
from llm_server.handlers.ready import ready
from llm_server.limits import RateLimitError
from openai.types.shared import ErrorObject

MAX_BODY_BYTES = 32 * 1024 * 1024


def create_app() -> web.Application:
    @web.middleware
    async def errors(
        request: web.Request,
        handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
    ) -> web.StreamResponse:
        headers: dict[str, str] = {}
        try:
            return await handler(request)
        except RateLimitError as exc:
            status, message, kind, code = (
                429,
                str(exc),
                'rate_limit_error',
                'rate_limit_exceeded',
            )
            headers['Retry-After'] = str(exc.retry_after)
        except (web.HTTPBadRequest, RequestError, RefusalError) as exc:
            status, message, kind, code = (
                400,
                str(exc),
                'invalid_request_error',
                'invalid_request',
            )
        except web.HTTPRequestEntityTooLarge:
            status, message, kind, code = (
                400,
                'Request body too large',
                'invalid_request_error',
                'invalid_request',
            )
        except TimeoutError:
            status, message, kind, code = (
                504,
                'Model request timed out',
                'server_error',
                'timeout',
            )
        except web.HTTPServiceUnavailable, FileNotFoundError, PermissionError:
            status, message, kind, code = (
                503,
                'Model unavailable',
                'server_error',
                'unavailable',
            )
        except OverloadedError:
            status, message, kind, code = (
                503,
                'Model overloaded',
                'server_error',
                'overloaded',
            )
        except ProviderError, OSError:
            status, message, kind, code = (
                502,
                'Model request failed',
                'server_error',
                'provider_error',
            )
        out = ErrorObject(message=message, type=kind, code=code, param=None)
        return web.json_response(
            {'error': out.model_dump(exclude_unset=True)},
            status=status,
            headers=headers,
        )

    application = web.Application(middlewares=[errors], client_max_size=MAX_BODY_BYTES)
    application.add_routes(
        [
            web.post('/v1/chat/completions', completions),
            web.get('/v1/models', models),
            web.get('/ready', ready),
        ]
    )
    return application
