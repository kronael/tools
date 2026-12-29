import base64
from collections.abc import Awaitable
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from time import time
from uuid import uuid4

from aiohttp import web
from aiohttp.web import AppKey
from llm_server.backend import AuthError
from llm_server.backend import ChatMessage
from llm_server.backend import Image
from llm_server.backend import OverloadedError
from llm_server.backend import ProviderError
from llm_server.backend import RefusalError
from llm_server.backend import RequestError
from llm_server.backend import Role
from llm_server.limits import ChatClient
from llm_server.limits import RateLimitError
from openai.pagination import SyncPage
from openai.types import CompletionUsage
from openai.types import Model
from openai.types.chat import ChatCompletion
from openai.types.chat import ChatCompletionMessage
from openai.types.chat.chat_completion import Choice
from openai.types.chat.completion_create_params import CompletionCreateParamsNonStreaming
from openai.types.shared import ErrorObject
from openai.types.shared import ReasoningEffort
from pydantic import BaseModel
from pydantic import TypeAdapter
from pydantic_core import from_json

MAX_BODY_BYTES = 32 * 1024 * 1024
CLIENTS_KEY = AppKey('clients', dict[str, ChatClient])
COMPLETIONS_ADAPTER = TypeAdapter(CompletionCreateParamsNonStreaming)
IMAGE_EXTENSIONS = {
    'image/jpeg': 'jpg',
    'image/png': 'png',
    'image/webp': 'webp',
    'image/gif': 'gif',
}
IMAGE_ERROR = 'Images must be base64 data URLs of image/jpeg, image/png, image/webp or image/gif'


@dataclass(frozen=True, slots=True)
class CompletionRequest:
    model: str
    messages: list[ChatMessage]
    schema: dict[str, object] | None
    max_tokens: int | None
    reasoning_effort: ReasoningEffort


class ReadyResponse(BaseModel):
    unready: list[str]


def parse_image(url: str, number: int) -> Image:
    header, _, payload = url.partition(',')
    media_type = header.removeprefix('data:').removesuffix(';base64')
    extension = IMAGE_EXTENSIONS.get(media_type)
    if extension is None or header != f'data:{media_type};base64':
        raise RequestError(IMAGE_ERROR)
    try:
        data = base64.b64decode(payload, validate=True)
    except ValueError:
        raise RequestError(IMAGE_ERROR) from None
    if not data:
        raise RequestError(IMAGE_ERROR)
    return Image(f'image-{number}.{extension}', data)


def parse_completion_request(data: bytes) -> CompletionRequest:
    body = COMPLETIONS_ADAPTER.validate_python(from_json(data, allow_inf_nan=False), strict=True)
    if body.get('n') not in {None, 1}:
        raise RequestError('Only n=1 is supported')
    messages: list[ChatMessage] = []
    count = 0
    for message in body['messages']:
        content = message.get('content')
        images: list[Image] = []
        if not isinstance(content, str):
            if content is None:
                raise RequestError(
                    'Messages must contain text or images; tool calls are not supported'
                )
            parts: list[str] = []
            for part in content:
                if part['type'] == 'text':
                    parts.append(part['text'])
                elif part['type'] == 'image_url':
                    count += 1
                    image = parse_image(part['image_url']['url'], count)
                    images.append(image)
                    parts.append(f'[{image.name}]')
                else:
                    raise RequestError('Messages must contain text or images')
            content = ''.join(parts)
        messages.append(ChatMessage(Role(message['role']), content, tuple(images)))
    schema: dict[str, object] | None = None
    response_format = body.get('response_format')
    if response_format is not None:
        if response_format['type'] == 'json_schema':
            schema = response_format['json_schema'].get('schema')
            if schema is None:
                raise RequestError('JSON schema is required')
        elif response_format['type'] == 'json_object':
            schema = {'type': 'object'}
    return CompletionRequest(
        model=body['model'],
        messages=messages,
        schema=schema,
        max_tokens=body.get('max_tokens'),
        reasoning_effort=body.get('reasoning_effort'),
    )


def _error_response(
    status: int,
    message: str,
    kind: str,
    code: str,
    headers: dict[str, str] | None = None,
) -> web.Response:
    out = ErrorObject(message=message, type=kind, code=code, param=None)
    return web.json_response(
        {'error': out.model_dump(exclude_unset=True)},
        status=status,
        headers=headers,
    )


async def completions(request: web.Request) -> web.Response:
    raw = await request.read()
    try:
        completion = parse_completion_request(raw)
    except RequestError:
        raise
    except ValueError:
        raise RequestError('Invalid completion request') from None
    client = request.app[CLIENTS_KEY].get(completion.model)
    if client is None:
        raise RequestError('Unknown model')
    reply = await client.query(
        completion.messages,
        completion.schema,
        completion.max_tokens,
        completion.reasoning_effort,
    )
    usage = reply.diagnostics.usage
    prompt_tokens = client.model.count_prompt_tokens(usage)
    completion_tokens = usage.get('output_tokens', 0)
    out = ChatCompletion(
        id=f'chatcmpl-{uuid4().hex}',
        object='chat.completion',
        created=int(time()),
        model=completion.model,
        choices=[
            Choice(
                index=0,
                message=ChatCompletionMessage(role='assistant', content=reply.text),
                finish_reason=reply.finish_reason,
                logprobs=None,
            )
        ],
        usage=CompletionUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        ),
    )
    return web.json_response(out.model_dump(exclude_unset=True))


async def models(request: web.Request) -> web.Response:
    out = SyncPage[Model](
        object='list',
        data=[
            Model(id=name, object='model', created=0, owned_by='llm-server')
            for name in request.app[CLIENTS_KEY]
        ],
    )
    return web.json_response(out.model_dump(exclude_unset=True))


async def ready(request: web.Request) -> web.Response:
    now = monotonic()
    unready = [
        name
        for name, client in request.app[CLIENTS_KEY].items()
        if not client.credential.is_ready(now)
    ]
    out = ReadyResponse(unready=unready)
    return web.json_response(out.model_dump(), status=200 if not unready else 503)


def create_app(clients: dict[str, ChatClient]) -> web.Application:
    @web.middleware
    async def errors(
        request: web.Request,
        handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
    ) -> web.StreamResponse:
        try:
            return await handler(request)
        except RateLimitError as exc:
            return _error_response(
                429,
                str(exc),
                'rate_limit_error',
                'rate_limit_exceeded',
                headers={'Retry-After': str(exc.retry_after)},
            )
        except (web.HTTPBadRequest, RequestError, RefusalError) as exc:
            return _error_response(400, str(exc), 'invalid_request_error', 'invalid_request')
        except web.HTTPRequestEntityTooLarge:
            return _error_response(
                400, 'Request body too large', 'invalid_request_error', 'invalid_request'
            )
        except TimeoutError:
            return _error_response(504, 'Model request timed out', 'server_error', 'timeout')
        except AuthError, FileNotFoundError, PermissionError:
            return _error_response(503, 'Model unavailable', 'server_error', 'unavailable')
        except OverloadedError:
            return _error_response(503, 'Model overloaded', 'server_error', 'overloaded')
        except ProviderError, OSError:
            return _error_response(502, 'Model request failed', 'server_error', 'provider_error')

    application = web.Application(middlewares=[errors], client_max_size=MAX_BODY_BYTES)
    application[CLIENTS_KEY] = clients
    application.add_routes(
        [
            web.post('/v1/chat/completions', completions),
            web.get('/v1/models', models),
            web.get('/ready', ready),
        ]
    )
    return application
