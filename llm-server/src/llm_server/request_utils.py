from collections.abc import Callable

from aiohttp import web
from aiohttp.web import AppKey
from llm_server.backends.model_types import RequestError
from llm_server.limits import ChatClient

CLIENTS_KEY = AppKey('clients', dict[str, ChatClient])


def parse[D, M](validate: Callable[[D], M], data: D) -> M:
    try:
        return validate(data)
    except RequestError:
        raise
    except ValueError:
        raise web.HTTPBadRequest(text='Invalid completion request') from None


def require_client(request: web.Request, model: str) -> ChatClient:
    clients = request.app.get(CLIENTS_KEY)
    if clients is None:
        raise web.HTTPServiceUnavailable(text='Server not running')
    if model not in clients:
        raise web.HTTPBadRequest(text='Unknown model')
    return clients[model]
