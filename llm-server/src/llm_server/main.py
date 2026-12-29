import argparse
import logging

from aiohttp import web
from llm_server.app import create_app
from llm_server.backend import Provider
from llm_server.claude import Claude
from llm_server.codex import Codex
from llm_server.config import Configuration
from llm_server.config import load_config
from llm_server.config import spool_dir
from llm_server.limits import Backend
from llm_server.limits import ChatClient
from llm_server.limits import Credential


def build_app(cfg: Configuration) -> web.Application:
    spool_path = spool_dir()
    spool_path.mkdir(parents=True, exist_ok=True)
    credentials: dict[Provider, Credential] = {}
    clients: dict[str, ChatClient] = {}
    for item in cfg.model:
        provider, model_name = item.split_name()
        credential = credentials.setdefault(provider, Credential())
        model: Backend
        if provider is Provider.CLAUDE:
            token = cfg.secrets.claude_code_oauth_token
            secret = token.get_secret_value() if token else ''
            model = Claude(model_name, secret, temp_dir=spool_path)
        else:
            model = Codex(model_name, spool_path / 'codex', temp_dir=spool_path)
        clients[item.name] = ChatClient(item, model, credential)
    return create_app(clients)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description='Serve configured models over HTTP')
    parser.add_argument('config', metavar='CONFIG', help='TOML configuration file')
    args = parser.parse_args()
    cfg = load_config(args.config)
    web.run_app(
        build_app(cfg),
        host=cfg.server.host,
        port=cfg.server.port,
        handler_cancellation=True,
    )


if __name__ == '__main__':
    main()
