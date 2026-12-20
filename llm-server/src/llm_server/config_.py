import os
import tomllib
from math import isfinite
from pathlib import Path
from typing import Any
from typing import Self
from typing import cast

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import SecretStr
from pydantic import model_validator


class _Section(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)


class ModelConfiguration(_Section):
    name: str = Field(pattern=r'^(claude|codex)/\S+$')
    bucket_burst: float = Field(default=1, ge=1, allow_inf_nan=False)
    bucket_rate_seconds: float = Field(default=5, gt=0, allow_inf_nan=False)

    @model_validator(mode='after')
    def validate_bucket(self) -> Self:
        interval = self.bucket_rate_seconds * 1e9
        if not isfinite(interval) or interval == 0:
            raise ValueError('Invalid bucket refill interval')
        rate = self.bucket_burst / interval
        if not isfinite(rate) or rate == 0:
            raise ValueError('Invalid bucket refill rate')
        return self


class PathsConfiguration(_Section):
    key_dir: str = Field(min_length=1)


def spool_dir() -> str:
    return prefix_path('spool/llm_server')


def codex_home() -> str:
    return os.path.join(spool_dir(), 'codex')


class SecretsConfiguration(_Section):
    claude_code_oauth_token: SecretStr | None = Field(default=None, min_length=1)


class ServerConfiguration(_Section):
    host: str
    port: int = Field(ge=1, le=65535)


class Configuration(_Section):
    model: list[ModelConfiguration] = Field(min_length=1)
    paths: PathsConfiguration
    secrets: SecretsConfiguration = Field(default_factory=SecretsConfiguration)
    server: ServerConfiguration


def prefix_path(path: str) -> str:
    return os.path.join(os.getenv('PREFIX', str(Path.home() / '.local/share/llm-server')), path)


def load_config(config_class: type[Configuration], path: str) -> Configuration:
    base = Path(path)
    fragments = sorted(base.with_suffix('.d').glob('*.toml'))
    if not base.is_file() and not fragments:
        raise FileNotFoundError(base)
    config: dict[str, Any] = {}

    def merge(target: dict[str, Any], values: dict[str, Any]) -> None:
        for key, value in values.items():
            if isinstance(target.get(key), dict) and isinstance(value, dict):
                merge(target[key], cast(dict[str, Any], value))
            else:
                target[key] = value

    for file in ([base] if base.is_file() else []) + fragments:
        merge(config, tomllib.loads(file.read_text()))
    secrets = config.get('secrets', {})
    secrets_path = secrets.pop('load_from', None)
    key_dir = config.get('paths', {}).get('key_dir')
    if not secrets_path and key_dir:
        secrets_path = os.path.join(key_dir, 'secrets.toml')
    if secrets_path:
        try:
            config.setdefault('secrets', {}).update(
                tomllib.loads(Path(prefix_path(secrets_path)).read_text())
            )
        except tomllib.TOMLDecodeError:
            raise ValueError('Secrets file is not valid TOML') from None
    return config_class.model_validate(config)
