import pytest
from llm_server.config import ModelConfiguration
from llm_server.config import load_config
from pydantic import ValidationError


@pytest.mark.parametrize(
    ('burst', 'seconds'),
    [
        (float('inf'), 5),
        (float('nan'), 5),
        (1, float('inf')),
        (1, float('nan')),
        (1, 1e308),
        (1e308, 1e-300),
        (1, 1e-320),
    ],
)
def test_invalid_bucket_math_is_rejected(burst, seconds):
    with pytest.raises(ValidationError):
        ModelConfiguration(name='codex/test', bucket_burst=burst, bucket_rate_seconds=seconds)


def test_bucket_minimum_burst_and_positive_seconds_are_valid():
    cfg = ModelConfiguration(name='codex/test', bucket_burst=1, bucket_rate_seconds=1e-6)
    assert cfg.bucket_burst == 1
    assert cfg.bucket_rate_seconds == 1e-6


@pytest.mark.parametrize(
    ('name', 'secrets'),
    [('synthetic-secret/example', '[secrets]'), ('codex/test', 'secrets = "synthetic-secret"')],
)
def test_malformed_config_is_rejected_without_its_values(tmp_path, monkeypatch, name, secrets):
    monkeypatch.setenv('PREFIX', str(tmp_path))
    (tmp_path / 'secrets.toml').write_text('claude_code_oauth_token = "synthetic-oauth"')
    path = tmp_path / 'config.toml'
    path.write_text(
        f'{secrets}\n[paths]\nkey_dir = "."\n[server]\nhost = "127.0.0.1"\nport = 1\n'
        f'[[model]]\nname = "{name}"\n'
    )
    with pytest.raises(ValidationError) as raised:
        load_config(str(path))
    assert 'synthetic' not in str(raised.value)
