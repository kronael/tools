import os
import tomllib
from datetime import date
from datetime import datetime
from datetime import time
from math import isfinite
from pathlib import Path
from typing import Self

from llm_server.backend import Provider
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import SecretStr
from pydantic import model_validator

type _TomlValue = (
    str | int | float | bool | datetime | date | time | list[_TomlValue] | dict[str, _TomlValue]
)
type _TomlTable = dict[str, _TomlValue]


class _Section(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)


class ModelConfiguration(_Section):
    name: str
    bucket_burst: float = Field(default=1, ge=1, allow_inf_nan=False)
    bucket_rate_seconds: float = Field(default=5, gt=0, allow_inf_nan=False)

    @model_validator(mode='after')
    def validate_model(self) -> Self:
        provider, separator, model = self.name.partition('/')
        if not separator or not model or any(ch.isspace() for ch in model):
            raise ValueError('Model must use provider/model with a nonempty name')
        Provider(provider)
        interval = self.bucket_rate_seconds * 1e9
        if not isfinite(interval) or not isfinite(self.bucket_burst / interval):
            raise ValueError('Invalid bucket refill rate')
        return self

    def split_name(self) -> tuple[Provider, str]:
        provider, _, model = self.name.partition('/')
        return Provider(provider), model


class PathsConfiguration(_Section):
    key_dir: str = Field(min_length=1)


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

    @model_validator(mode='after')
    def validate_unique_models(self) -> Self:
        if len({item.name for item in self.model}) != len(self.model):
            raise ValueError('Duplicate model name')
        return self


def prefix_path(path: str) -> Path:
    return Path(os.getenv('PREFIX', str(Path.home() / '.local/share/llm-server'))) / path


def spool_dir() -> Path:
    return prefix_path('spool/llm_server')


def _merge(target: _TomlTable, values: _TomlTable) -> None:
    for key, value in values.items():
        existing = target.get(key)
        if isinstance(existing, dict) and isinstance(value, dict):
            _merge(existing, value)
        else:
            target[key] = value


def load_config(path: str) -> Configuration:
    base = Path(path)
    fragments = sorted(base.with_suffix('.d').glob('*.toml'))
    if not base.is_file() and not fragments:
        raise FileNotFoundError(base)
    config: _TomlTable = {}
    for file in ([base] if base.is_file() else []) + fragments:
        _merge(config, tomllib.loads(file.read_text()))
    secrets = config.get('secrets')
    secrets_path = secrets.pop('load_from', None) if isinstance(secrets, dict) else None
    if secrets_path is not None and not isinstance(secrets_path, str):
        raise ValueError('secrets.load_from must be a string')
    paths = config.get('paths')
    key_dir = paths.get('key_dir') if isinstance(paths, dict) else None
    if not secrets_path and isinstance(key_dir, str) and key_dir:
        secrets_path = os.path.join(key_dir, 'secrets.toml')
    if secrets_path:
        try:
            loaded = tomllib.loads(prefix_path(secrets_path).read_text())
        except tomllib.TOMLDecodeError:
            raise ValueError('Secrets file is not valid TOML') from None
        if isinstance(secrets, dict):
            secrets.update(loaded)
        else:
            config['secrets'] = loaded
    return Configuration.model_validate(config)
