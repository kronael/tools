# pyright: basic
import pytest
from conftest import messages
from llm_server import limits
from llm_server.backends.model_types import OverloadedError
from llm_server.backends.model_types import ProviderError
from llm_server.limits import COOLDOWN_SECONDS
from llm_server.limits import RateLimitError


async def test_quota_stops_models_with_the_same_credential_and_recovers(
    make_chat,
    fake_claude,
    fake_codex,  # noqa: ARG001 -- fixture starts fake executable
    monkeypatch,
):
    now = [100.0]
    monkeypatch.setattr(limits, 'monotonic', lambda: now[0])
    first = make_chat(burst=3)
    second = make_chat(burst=3)
    second.credential = first.credential
    independent = make_chat(provider='codex')
    fake_claude.configure(response={'is_error': True, 'api_error_status': 429})
    with pytest.raises(RateLimitError) as raised:
        await first.query(messages())
    assert raised.value.retry_after == COOLDOWN_SECONDS
    assert first.credential.until == 160
    now[0] = 100.2
    with pytest.raises(RateLimitError) as raised:
        await second.query(messages())
    assert raised.value.retry_after == 60
    assert second.bucket.bucket == 3
    assert len(fake_claude.read_calls()) == 1
    now[0] = 159.2
    with pytest.raises(RateLimitError) as raised:
        await second.query(messages())
    assert raised.value.retry_after == 1
    assert second.bucket.bucket == 3
    assert len(fake_claude.read_calls()) == 1
    assert (await independent.query(messages())).text == 'because'
    now[0] = 160
    fake_claude.configure()
    assert (await second.query(messages())).text == 'because'
    assert len(fake_claude.read_calls()) == 2


@pytest.mark.parametrize('provider', ['claude', 'codex'])
async def test_usage_limit_without_http_status_starts_cooldown(make_chat, fake_cli, provider):
    if provider == 'claude':
        fake_cli.configure(response={'is_error': True, 'code': 'usage_limit_reached'})
    else:
        fake_cli.configure(events=[{'type': 'error', 'message': 'Usage limit reached'}])
    client = make_chat(provider=provider)
    plan = 'Claude' if provider == 'claude' else 'ChatGPT'
    with pytest.raises(RateLimitError) as raised:
        await client.query(messages())
    assert str(raised.value) == f'{plan} usage or rate limit reached; retry after 60 s'
    with pytest.raises(RateLimitError) as raised:
        await client.query(messages())
    assert str(raised.value).startswith(f'{plan} usage or rate limit reached; retry after ')
    assert len(fake_cli.read_calls()) == 1


@pytest.mark.parametrize('status', [408, 500, 503, 529])
async def test_transient_errors_do_not_start_credential_cooldown(make_chat, fake_claude, status):
    fake_claude.configure(response={'is_error': True, 'api_error_status': status})
    client = make_chat()
    with pytest.raises(ProviderError):
        await client.query(messages())
    assert client.credential.until == 0


async def test_retry_after_budget_refusal_checks_new_cooldown_before_charging(
    make_chat, clock, fake_claude, monkeypatch
):
    monkeypatch.setattr(limits, 'monotonic', lambda: clock.now / 1e9)
    client = make_chat(burst=1, rate=1)
    await client.query(messages())
    with pytest.raises(RateLimitError) as raised:
        await client.query(messages())
    assert raised.value.retry_after == 1
    client.credential.until = 60
    clock.advance(1)
    bucket = client.bucket.bucket
    last_refill = client.bucket.last_refill
    with pytest.raises(RateLimitError) as raised:
        await client.query(messages())
    assert raised.value.retry_after == 59
    assert client.bucket.bucket == bucket == 0
    assert client.bucket.last_refill == last_refill == 0
    assert len(fake_claude.read_calls()) == 1
    clock.advance(60)
    assert (await client.query(messages())).text == 'because'
    assert len(fake_claude.read_calls()) == 2


@pytest.mark.parametrize('provider', ['claude', 'codex'])
async def test_overload_does_not_start_credential_cooldown(make_chat, fake_cli, provider):
    if provider == 'claude':
        fake_cli.configure(response={'is_error': True, 'error': 'overloaded_error'})
    else:
        fake_cli.configure(events=[{'type': 'error', 'message': 'Selected model is overloaded'}])
    client = make_chat(provider=provider)
    with pytest.raises(OverloadedError):
        await client.query(messages())
    assert client.credential.until == 0


@pytest.mark.parametrize('provider', ['claude', 'codex'])
async def test_overload_with_http_status_is_still_overload(make_chat, fake_cli, provider):
    if provider == 'claude':
        fake_cli.configure(
            response={'is_error': True, 'error': 'overloaded_error', 'api_error_status': 529}
        )
    else:
        fake_cli.configure(
            events=[{'type': 'error', 'message': 'HTTP 503: Selected model is overloaded'}]
        )
    client = make_chat(provider=provider)
    with pytest.raises(OverloadedError):
        await client.query(messages())
    assert client.credential.until == 0


@pytest.mark.parametrize('provider', ['claude', 'codex'])
async def test_overload_with_429_status_does_not_start_credential_cooldown(
    make_chat, fake_cli, provider
):
    if provider == 'claude':
        fake_cli.configure(
            response={'is_error': True, 'error': 'overloaded_error', 'api_error_status': 429}
        )
    else:
        fake_cli.configure(
            events=[{'type': 'error', 'message': 'HTTP 429: Selected model is overloaded'}]
        )
    client = make_chat(provider=provider)
    with pytest.raises(OverloadedError):
        await client.query(messages())
    assert client.credential.until == 0


async def test_claude_status_529_alone_is_overload(make_chat, fake_claude):
    fake_claude.configure(response={'is_error': True, 'api_error_status': 529})
    with pytest.raises(OverloadedError):
        await make_chat().query(messages())


async def test_codex_model_at_capacity_is_overload(make_chat, fake_codex):
    fake_codex.configure(events=[{'type': 'error', 'message': 'Selected model is at capacity'}])
    with pytest.raises(OverloadedError):
        await make_chat(provider='codex').query(messages())
