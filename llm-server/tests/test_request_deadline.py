# pyright: basic

import asyncio
import os
from pathlib import Path
from time import monotonic

import pytest
from conftest import REAL_SLEEP
from conftest import messages
from llm_server import limits
from llm_server.backends.model_types import RefusalError
from llm_server.backends.model_types import RequestError
from llm_server.limits import RateLimitError


async def wait_for_calls(fake_cli, count):
    async with asyncio.timeout(3):
        while len(fake_cli.read_calls()) < count:
            await REAL_SLEEP(0.005)


@pytest.mark.parametrize('provider', ['claude', 'codex'])
async def test_cli_timeout_makes_one_attempt_keeps_one_charge_and_reaps_child(
    make_chat, fake_cli, tasks, provider, monkeypatch
):
    fake_cli.configure(delay=60)
    client = make_chat(burst=2, rate=1000, provider=provider)
    monkeypatch.setattr(limits, 'DEADLINE_SECONDS', 2)
    started = monotonic()
    task = asyncio.create_task(client.query(messages()))
    tasks.append(task)
    await wait_for_calls(fake_cli, 1)

    with pytest.raises(TimeoutError):
        await task
    assert monotonic() - started < 6
    assert len(fake_cli.read_calls()) == 1
    assert client.bucket.bucket == pytest.approx(1, abs=0.001)
    call = fake_cli.read_calls()[0]
    with pytest.raises(ProcessLookupError):
        os.kill(call['pid'], 0)
    assert not Path(call['cwd']).exists()


@pytest.mark.parametrize('provider', ['claude', 'codex'])
async def test_cli_cancellation_makes_no_retry_or_budget_refund_and_reaps_child(
    make_chat, fake_cli, tasks, provider
):
    fake_cli.configure(delay=60)
    client = make_chat(burst=2, rate=1000, provider=provider)
    task = asyncio.create_task(client.query(messages()))
    tasks.append(task)
    await wait_for_calls(fake_cli, 1)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    assert len(fake_cli.read_calls()) == 1
    assert client.bucket.bucket == pytest.approx(1, abs=0.001)
    call = fake_cli.read_calls()[0]
    with pytest.raises(ProcessLookupError):
        os.kill(call['pid'], 0)
    assert not Path(call['cwd']).exists()


@pytest.mark.parametrize('provider', ['claude', 'codex'])
async def test_fake_cli_success_charges_exactly_one_request(make_chat, fake_cli, provider):
    client = make_chat(burst=2, rate=1000, provider=provider)

    assert (await client.query(messages())).text == 'because'
    assert len(fake_cli.read_calls()) == 1
    assert client.bucket.bucket == pytest.approx(1, abs=0.001)


@pytest.mark.parametrize(
    ('response', 'error'),
    [
        ({'is_error': True, 'api_error_status': 429}, RateLimitError),
        ({'is_error': True, 'api_error_status': 401}, RequestError),
        ({'stop_reason': 'refusal'}, RefusalError),
    ],
    ids=['rate-limit', 'authentication', 'refusal'],
)
async def test_provider_failure_keeps_one_charge_and_never_retries(
    make_chat, fake_cli, response, error
):
    fake_cli.configure(response=response)
    client = make_chat(burst=2, rate=1000)

    with pytest.raises(error):
        await client.query(messages())
    assert len(fake_cli.read_calls()) == 1
    assert client.bucket.bucket == pytest.approx(1, abs=0.001)


async def test_invalid_schema_spends_no_budget_and_starts_no_cli(make_chat, fake_cli):
    client = make_chat(burst=2)

    with pytest.raises(ValueError, match=r'Out of range float|Invalid JSON schema'):
        await client.query(messages(), {'minimum': float('nan')})
    assert client.bucket.bucket == 2
    assert fake_cli.read_calls() == []
