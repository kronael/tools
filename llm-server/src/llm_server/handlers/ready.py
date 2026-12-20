from time import monotonic

from aiohttp import web
from llm_server.request_utils import CLIENTS_KEY
from pydantic import BaseModel


class ReadyResponse(BaseModel):
    unready: list[str]


async def ready(request: web.Request) -> web.Response:
    now = monotonic()
    clients = request.app.get(CLIENTS_KEY)
    unready = (
        [name for name, client in clients.items() if client.credential.until > now]
        if clients
        else []
    )
    out = ReadyResponse(unready=unready)
    return web.json_response(out.model_dump(), status=200 if clients and not unready else 503)
