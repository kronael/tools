from aiohttp import web
from llm_server.request_utils import CLIENTS_KEY
from openai.pagination import SyncPage
from openai.types import Model


async def models(request: web.Request) -> web.Response:
    clients = request.app.get(CLIENTS_KEY)
    out = SyncPage[Model](
        object='list',
        data=[
            Model(id=name, object='model', created=0, owned_by='llm-server')
            for name in clients or {}
        ],
    )
    return web.json_response(out.model_dump(exclude_unset=True))
