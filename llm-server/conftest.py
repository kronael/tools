# pyright: basic
import asyncio
import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
import pytest_asyncio
from llm_server import limits
from llm_server.backends.claude import Claude
from llm_server.backends.codex import Codex
from llm_server.backends.model_types import ChatMessage
from llm_server.backends.model_types import Diagnostics
from llm_server.backends.model_types import Reply
from llm_server.backends.model_types import Role
from llm_server.config_ import ModelConfiguration
from llm_server.limits import Credential

REAL_SLEEP = asyncio.sleep
REAL_TIMEOUT = asyncio.timeout


def is_running(pid):
    path = Path(f'/proc/{pid}/stat')
    try:
        return path.read_text().split()[2] != 'Z'
    except FileNotFoundError, ProcessLookupError:
        return False


@dataclass(frozen=True)
class FakeCLI:
    home: Path
    executable: Path
    config: str
    calls: str

    def configure(self, **config):
        (self.home / self.config).write_text(json.dumps(config))

    def read_calls(self):
        path = self.home / self.calls
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@pytest.fixture
def fake_claude(tmp_path, monkeypatch, pytestconfig):
    home = tmp_path / 'home'
    home.mkdir()
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    executable = bin_dir / 'claude'
    source = pytestconfig.rootpath / 'tests/assets/fake_claude.py'
    shutil.copyfile(source, executable)
    executable.chmod(0o755)
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('PATH', f'{bin_dir}{os.pathsep}{Path(sys.executable).parent}')
    return FakeCLI(home, executable, 'reply.json', 'calls.jl')


@pytest.fixture
def fake_codex(fake_claude, pytestconfig):
    executable = fake_claude.executable.with_name('codex')
    source = pytestconfig.rootpath / 'tests/assets/fake_codex.py'
    shutil.copyfile(source, executable)
    executable.chmod(0o755)
    (fake_claude.home / 'codex').mkdir(mode=0o700)
    return FakeCLI(fake_claude.home, executable, 'codex-reply.json', 'codex-calls.jl')


@dataclass
class Sleep:
    caller: str
    seconds: float
    deadline: int
    future: asyncio.Future


@dataclass(frozen=True)
class Start:
    caller: int
    seconds: float


class Clock:
    def __init__(self):
        self.now = 0
        self.sleeps = []

    def time_ns(self):
        return self.now

    async def sleep(self, seconds):
        future = asyncio.get_running_loop().create_future()
        self.sleeps.append(
            Sleep(
                asyncio.current_task().get_name(),
                seconds,
                self.now + round(seconds * 1e9),
                future,
            )
        )
        await future

    def advance(self, seconds):
        self.now = round(seconds * 1e9)
        for sleep in self.sleeps:
            if not sleep.future.done() and sleep.deadline <= self.now:
                sleep.future.set_result(None)

    async def settle(self):
        for _ in range(12):
            await REAL_SLEEP(0)


class Calls:
    def __init__(self, clock):
        self.clock = clock
        self.starts = []
        self.blocked = False
        self.release = asyncio.Event()

    async def query(self, model, messages, **kwargs):  # noqa: ARG002 -- fixture or callback signature
        self.starts.append(Start(int(messages[-1].content), self.clock.now / 1e9))
        if self.blocked:
            await self.release.wait()
        return Reply('ok', Diagnostics(0.0, 0))


def messages(caller=0):
    return [ChatMessage(Role.USER, str(caller))]


@pytest.fixture
def make_chat(tmp_path):
    def create(burst=16, rate=1.0, provider='claude'):
        config = ModelConfiguration.model_validate(
            {
                'name': f'{provider}/sonnet',
                'bucket_burst': burst,
                'bucket_rate_seconds': burst * rate,
            }
        )
        if provider == 'claude':
            model = Claude('sonnet', 'synthetic-oauth', 4096, temp_dir=tmp_path)
        else:
            model = Codex('sonnet', tmp_path / 'codex', temp_dir=tmp_path)
        return limits.ChatClient(config, model, Credential())

    return create


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(limits, 'monotonic_ns', clock.time_ns)
    monkeypatch.setattr(limits.asyncio, 'sleep', clock.sleep)
    return clock


@pytest.fixture
def calls(clock, monkeypatch):
    calls = Calls(clock)

    async def query(model, messages, **kwargs):
        return await calls.query(model, messages, **kwargs)

    monkeypatch.setattr(Claude, 'query', query)
    monkeypatch.setattr(Codex, 'query', query)
    return calls


@pytest_asyncio.fixture
async def tasks():
    tasks = []
    yield tasks
    for task in tasks:
        if not task.done():
            task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


@pytest.fixture
def fake_cli(request, fake_claude, fake_codex):
    case = getattr(request.node, 'callspec', None)
    provider = case.params.get('provider', 'claude') if case else 'claude'
    return fake_codex if provider == 'codex' else fake_claude
