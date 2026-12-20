import argparse
import logging
from collections.abc import AsyncIterator
from collections.abc import Callable
from pathlib import Path

from aiohttp import web
from llm_server.app import create_app
from llm_server.backends.claude import Claude
from llm_server.backends.codex import Codex
from llm_server.backends.model_types import Model
from llm_server.backends.model_types import ModelName
from llm_server.backends.model_types import Provider
from llm_server.config_ import Configuration
from llm_server.config_ import load_config
from llm_server.config_ import spool_dir
from llm_server.limits import ChatClient
from llm_server.limits import Credential
from llm_server.request_utils import CLIENTS_KEY

BACKENDS: dict[Provider, type[Model]] = {Provider.CLAUDE: Claude, Provider.CODEX: Codex}


def app_main_task(
    cfg: Configuration,
) -> Callable[[web.Application], AsyncIterator[None]]:
    async def context(app: web.Application) -> AsyncIterator[None]:
        spool_path = Path(spool_dir())
        spool_path.mkdir(parents=True, exist_ok=True)
        credentials: dict[type[Model], Credential] = {}
        clients: dict[str, ChatClient] = {}
        for config in cfg.model:
            name = ModelName.parse(config.name)
            if config.name in clients:
                raise ValueError('Duplicate model name')
            backend = BACKENDS[name.provider]
            credential = credentials.setdefault(backend, Credential())
            model = backend.from_config(name.name, cfg, spool_path)
            clients[config.name] = ChatClient(config, model, credential)
        app[CLIENTS_KEY] = clients
        yield

    return context


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description='Serve configured models over HTTP')
    parser.add_argument('config', metavar='CONFIG', help='TOML configuration file')
    args = parser.parse_args()
    cfg = load_config(Configuration, args.config)
    app = create_app()
    app.cleanup_ctx.append(app_main_task(cfg))
    web.run_app(app, host=cfg.server.host, port=cfg.server.port, handler_cancellation=True)


if __name__ == '__main__':
    main()
