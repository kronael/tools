import pytest
from llm_server.config_ import ModelConfiguration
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
