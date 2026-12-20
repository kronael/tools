# pyright: basic
import asyncio

import pytest
from conftest import REAL_SLEEP
from conftest import REAL_TIMEOUT
from conftest import messages
from llm_server import limits
from llm_server.limits import RateLimitError


async def test_available_budget_starts_24_concurrent_calls_immediately(
    make_chat, clock, calls, tasks
):
    client = make_chat(burst=24)
    calls.blocked = True
    for k in range(24):
        tasks.append(asyncio.create_task(client.query(messages(k))))
    await REAL_SLEEP(0)

    assert len(calls.starts) == 24
    assert all(not task.done() for task in tasks)
    assert [call.seconds for call in calls.starts] == [0.0] * 24
    assert clock.sleeps == []
    calls.release.set()
    assert [reply.text for reply in await asyncio.gather(*tasks)] == ['ok'] * 24


async def test_available_budget_adds_no_sleep_or_virtual_time(make_chat, clock, calls):
    client = make_chat(burst=3)

    assert (await client.query(messages())).text == 'ok'
    assert clock.sleeps == []
    assert calls.starts[0].seconds == 0
    assert client.bucket.bucket == 2


@pytest.mark.parametrize('provider', ['claude', 'codex'])
async def test_concurrent_excess_calls_reject_then_one_retry_per_refill_starts(
    make_chat, clock, calls, tasks, provider
):
    client = make_chat(burst=3, rate=0.25, provider=provider)
    for k in range(7):
        tasks.append(asyncio.create_task(client.query(messages(k)), name=f'caller-{k}'))
    await clock.settle()
    assert [call.caller for call in calls.starts] == [0, 1, 2]
    assert [task.done() for task in tasks] == [True] * 7
    results = await asyncio.gather(*tasks, return_exceptions=True)
    assert [reply.text for reply in results[:3]] == ['ok'] * 3
    assert all(isinstance(error, RateLimitError) for error in results[3:])
    assert [error.retry_after for error in results[3:]] == [1] * 4
    assert client.bucket.bucket == 0
    for caller, seconds in enumerate([0.25, 0.5, 0.75, 1.0], start=3):
        clock.advance(seconds)
        assert (await client.query(messages(caller))).text == 'ok'

    assert [call.caller for call in calls.starts] == list(range(7))
    assert [call.seconds for call in calls.starts] == [0, 0, 0, 0.25, 0.5, 0.75, 1.0]
    assert clock.sleeps == []


async def test_rejected_calls_create_no_future_debt_at_one_request_per_minute(
    make_chat, clock, calls, tasks
):
    client = make_chat(burst=20, rate=60)
    for k in range(28):
        tasks.append(asyncio.create_task(client.query(messages(k))))
    await clock.settle()

    assert all(task.done() for task in tasks)
    results = await asyncio.gather(*tasks, return_exceptions=True)
    assert [reply.text for reply in results[:20]] == ['ok'] * 20
    assert all(isinstance(error, RateLimitError) for error in results[20:])
    assert [error.retry_after for error in results[20:]] == [60] * 8
    assert client.bucket.bucket == 0
    assert len(calls.starts) == 20
    clock.advance(59.5)
    for _ in range(8):
        with pytest.raises(RateLimitError) as raised:
            await client.query(messages(28))
        assert raised.value.retry_after == 1
    clock.advance(60)
    assert (await client.query(messages(28))).text == 'ok'
    with pytest.raises(RateLimitError) as raised:
        await client.query(messages(29))
    assert raised.value.retry_after == 60
    assert client.bucket.bucket == 0
    assert [call.caller for call in calls.starts] == [*range(20), 28]
    assert clock.sleeps == []


async def test_total_budget_spend_equals_cli_calls_without_double_charging(
    make_chat, clock, calls, tasks, monkeypatch
):
    client = make_chat(burst=2, rate=0.25)
    spends = []
    spend = client.bucket.spend

    def record(now, budget):
        spends.append(budget)
        return spend(now, budget)

    monkeypatch.setattr(client.bucket, 'spend', record)
    for k in range(6):
        tasks.append(asyncio.create_task(client.query(messages(k))))
    await clock.settle()
    assert all(task.done() for task in tasks)
    results = await asyncio.gather(*tasks, return_exceptions=True)
    assert all(isinstance(error, RateLimitError) for error in results[2:])
    assert spends == [1.0] * 2
    for caller, seconds in enumerate([0.25, 0.5, 0.75, 1.0], start=2):
        clock.advance(seconds)
        assert (await client.query(messages(caller))).text == 'ok'

    assert spends == [1.0] * 6
    assert len(calls.starts) == sum(spends) == 6


@pytest.mark.parametrize(
    ('rate', 'retry_after'),
    [(0.125, 1), (1, 1), (1.001, 2), (60, 60), (60.000_000_001, 61)],
)
async def test_retry_after_rounds_up_and_exact_refill_boundary_admits(
    make_chat, clock, calls, rate, retry_after
):
    client = make_chat(burst=1, rate=rate)
    assert (await client.query(messages(0))).text == 'ok'
    with pytest.raises(RateLimitError) as raised:
        await client.query(messages(1))
    assert raised.value.retry_after == retry_after
    assert client.bucket.bucket == 0
    clock.advance(rate - 0.000_000_001)
    with pytest.raises(RateLimitError) as raised:
        await client.query(messages(1))
    assert raised.value.retry_after == 1
    assert len(calls.starts) == 1
    clock.advance(rate)
    assert (await client.query(messages(1))).text == 'ok'
    assert calls.starts[1].seconds == rate
    assert clock.sleeps == []


@pytest.mark.parametrize('primitive', [asyncio.Semaphore, asyncio.Lock])
async def test_query_never_awaits_a_semaphore_or_lock_acquisition(
    make_chat,
    clock,  # noqa: ARG001 -- fixture controls time
    calls,
    monkeypatch,
    primitive,
):
    client = make_chat()

    async def forbidden(self):  # noqa: ARG001 -- fixture or callback signature
        pytest.fail(f'ChatClient awaited {primitive.__name__}.acquire')

    with monkeypatch.context() as patch:
        patch.setattr(primitive, 'acquire', forbidden)
        assert (await client.query(messages())).text == 'ok'
    assert len(calls.starts) == 1


async def test_rejected_callers_do_not_reserve_priority_over_a_new_caller(
    make_chat, clock, calls, tasks, monkeypatch
):
    client = make_chat(burst=1, rate=1)
    spends = []
    spend = client.bucket.spend

    def record(now, budget):
        spends.append(budget)
        return spend(now, budget)

    monkeypatch.setattr(client.bucket, 'spend', record)
    await client.query(messages(0))
    for caller in 1, 2:
        with pytest.raises(RateLimitError):
            await client.query(messages(caller))
    assert client.bucket.bucket == 0
    assert spends == [1.0]
    clock.advance(1)
    for caller in 3, 1, 2:
        tasks.append(asyncio.create_task(client.query(messages(caller))))
    await clock.settle()
    assert all(task.done() for task in tasks)
    results = await asyncio.gather(*tasks, return_exceptions=True)
    assert results[0].text == 'ok'
    assert all(isinstance(error, RateLimitError) for error in results[1:])
    clock.advance(2)
    assert (await client.query(messages(2))).text == 'ok'
    clock.advance(3)
    assert (await client.query(messages(1))).text == 'ok'
    assert [call.caller for call in calls.starts] == [0, 3, 2, 1]
    assert [call.seconds for call in calls.starts] == [0, 1, 2, 3]
    assert spends == [1.0] * 4
    assert clock.sleeps == []


async def test_cancellation_before_query_starts_spends_nothing(make_chat, clock, calls, tasks):
    client = make_chat(burst=2)
    task = asyncio.create_task(client.query(messages()))
    tasks.append(task)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert client.bucket.bucket == 2
    assert calls.starts == []
    assert clock.sleeps == []


async def test_cancelling_an_active_cli_keeps_its_one_budget_charge(make_chat, clock, calls, tasks):
    client = make_chat(burst=2)
    calls.blocked = True
    task = asyncio.create_task(client.query(messages()))
    tasks.append(task)
    await clock.settle()
    assert len(calls.starts) == 1
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert client.bucket.bucket == 1
    assert len(calls.starts) == 1


async def test_exactly_one_timeout_surrounds_the_cli_call(
    make_chat,
    clock,  # noqa: ARG001 -- fixture controls time
    calls,  # noqa: ARG001 -- fixture replaces provider
    monkeypatch,
):
    client = make_chat()
    deadlines = []

    def timeout(seconds):
        deadlines.append(seconds)
        return REAL_TIMEOUT(seconds)

    monkeypatch.setattr(limits.asyncio, 'timeout', timeout)
    assert (await client.query(messages())).text == 'ok'
    assert deadlines == [90]


async def test_budget_refusal_starts_no_inference_deadline(make_chat, clock, calls, monkeypatch):
    client = make_chat(burst=1, rate=1)
    await client.query(messages(0))

    def forbidden(seconds):  # noqa: ARG001 -- fixture or callback signature
        pytest.fail('Rejected request started an inference deadline')

    monkeypatch.setattr(limits.asyncio, 'timeout', forbidden)
    with pytest.raises(RateLimitError):
        await client.query(messages(1))
    assert [call.caller for call in calls.starts] == [0]
    assert client.bucket.bucket == 0
    assert clock.sleeps == []


async def test_one_models_empty_bucket_does_not_reject_another_model(make_chat, clock, calls):
    slow = make_chat(burst=1, rate=10)
    fast = make_chat(burst=1, rate=10, provider='codex')
    shared = make_chat(burst=1, rate=10)
    shared.credential = slow.credential
    await slow.query(messages(0))
    with pytest.raises(RateLimitError):
        await slow.query(messages(1))

    assert (await fast.query(messages(2))).text == 'ok'
    assert (await shared.query(messages(3))).text == 'ok'
    assert [call.caller for call in calls.starts] == [0, 2, 3]
    assert calls.starts[-1].seconds == 0
    assert slow.credential.until == 0
    assert clock.sleeps == []
