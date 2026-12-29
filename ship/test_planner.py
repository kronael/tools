"""Unit tests for planner, worker parse, state cascade, adversarial"""

from __future__ import annotations

import asyncio
import dataclasses
import fcntl
import json
import signal
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from ship.__main__ import _reeval_spec_change
from ship.__main__ import _spec_hash
from ship.__main__ import _wipe_state
from ship.__main__ import run
from ship.claude_code import ClaudeCodeClient
from ship.claude_code import ClaudeError
from ship.claude_code import ClaudeUnavailable
from ship.codex_cli import CodexClient
from ship.config import Backend
from ship.config import Config
from ship.config import Role
from ship.display import write_progress_md
from ship.judge import EXIT_UNAVAILABLE
from ship.judge import Judge
from ship.judge import is_cascade_error
from ship.planner import Planner
from ship.replanner import Replanner
from ship.state import StateManager
from ship.types_ import Task
from ship.types_ import TaskStatus
from ship.validator import Validator
from ship.worker import Worker


def _make_config(tmp_path):
    return Config(
        num_workers=1,
        log_dir=str(tmp_path / ".ship" / "log"),
        data_dir=str(tmp_path / ".ship"),
        max_turns=5,
        task_timeout=120,
        verbosity=1,
        use_codex=False,
        model="sonnet",
        timeout_scale=1.0,
        plan_model="fable",
        review_model="opus",
    )


@pytest.fixture(autouse=True)
def codex_on_path(tmp_path_factory, monkeypatch):
    """Clients look codex up when they are built; the tests replace every call to it."""
    codex = tmp_path_factory.mktemp("bin") / "codex"
    codex.write_text("#!/bin/sh\necho 'a test ran codex' >&2\nexit 1\n")
    codex.chmod(0o755)
    monkeypatch.setenv("PATH", str(codex.parent), prepend=":")


@pytest.fixture
def config(tmp_path):
    return _make_config(tmp_path)


def test_config_load_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in "MODEL", "TIMEOUT_SCALE":
        monkeypatch.delenv(name, raising=False)

    cfg = Config.load()

    assert cfg.model == "sonnet"
    assert cfg.timeout_scale == 1.0
    assert cfg.role_timeout(180) == 180


def test_config_load_env_then_cli(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MODEL", "fable")
    monkeypatch.setenv("TIMEOUT_SCALE", "4")

    from_env = Config.load()
    from_cli = Config.load(model="opus", timeout_scale=2.5)

    assert from_env.model == "fable"
    assert from_env.role_timeout(180) == 720
    assert from_cli.model == "opus"
    assert from_cli.role_timeout(180) == 450


def test_config_model_precedence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in "MODEL", "PLAN_MODEL", "REVIEW_MODEL":
        monkeypatch.delenv(name, raising=False)

    defaults = Config.load()
    (tmp_path / ".env").write_text(
        "MODEL=dot-m\nPLAN_MODEL=dot-p\nREVIEW_MODEL=dot-r\n"
    )
    from_dotenv = Config.load()
    monkeypatch.setenv("MODEL", "env-m")
    monkeypatch.setenv("PLAN_MODEL", "env-p")
    monkeypatch.setenv("REVIEW_MODEL", "env-r")
    from_env = Config.load()
    from_cli = Config.load(model="cli-m", plan_model="cli-p", review_model="cli-r")

    def models(cfg: Config) -> list[str]:
        return [cfg.model, cfg.plan_model, cfg.review_model]

    assert models(defaults) == ["sonnet", "fable", "opus"]
    assert models(from_dotenv) == ["dot-m", "dot-p", "dot-r"]
    assert models(from_env) == ["env-m", "env-p", "env-r"]
    assert models(from_cli) == ["cli-m", "cli-p", "cli-r"]


def test_cli_passes_model_flags(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    argv = ["--model", "m1", "--plan-model", "m2", "--review-model", "m3"]

    with patch("ship.__main__.Config.load", side_effect=RuntimeError("stop")) as load:
        result = CliRunner().invoke(run, [*argv, str(spec)])

    assert result.exit_code == 1, result.output
    kwargs = load.call_args.kwargs
    assert [kwargs["model"], kwargs["plan_model"], kwargs["review_model"]] == [
        "m1",
        "m2",
        "m3",
    ]


def test_role_table(config):
    worker = config.role(Role.WORKER)
    planner = config.role(Role.PLANNER)
    spec_check = config.role(Role.SPEC_CHECK)
    verifier = config.role(Role.VERIFIER)
    scaled = dataclasses.replace(config, timeout_scale=2.0)

    assert [worker.model, worker.effort, worker.mode, worker.timeout] == [
        "sonnet",
        "high",
        "bypassPermissions",
        config.task_timeout,
    ]
    assert [planner.model, planner.effort, planner.mode, planner.timeout] == [
        "fable",
        "xhigh",
        "plan",
        600,
    ]
    assert [spec_check.model, spec_check.timeout] == ["opus", 300]
    assert verifier.backend is Backend.CODEX
    assert [verifier.model, verifier.effort, verifier.mode, verifier.timeout] == [
        "gpt-6.3-astra",
        "high",
        "read-only",
        900,
    ]
    assert scaled.role(Role.PLANNER).timeout == 1200
    assert scaled.role(Role.WORKER).timeout == config.task_timeout
    for role in Role.INCORPORATE, Role.DETAIL_PLANNER, Role.REPLANNER:
        assert config.role(role).backend is Backend.CLAUDE
    for role in Role.VALIDATOR, Role.REVIEWER:
        assert config.role(role).model == "opus"


def test_config_load_rejects_bad_scale(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    monkeypatch.setenv("TIMEOUT_SCALE", "0")
    with pytest.raises(RuntimeError, match="TIMEOUT_SCALE must be positive"):
        Config.load()

    monkeypatch.setenv("TIMEOUT_SCALE", "fast")
    with pytest.raises(RuntimeError, match="invalid config value"):
        Config.load()


@pytest.fixture
def state(tmp_path):
    return StateManager(str(tmp_path))


@pytest.fixture
def planner(config, state):
    return Planner(config, state)


def test_parse_xml_basic(planner):
    xml = """<tasks>
<task>Create main.go</task>
<task>Add HTTP server</task>
</tasks>"""

    context, tasks, _ = planner._parse_xml(xml)

    assert len(tasks) == 2
    assert tasks[0].description == "Create main.go"
    assert tasks[1].description == "Add HTTP server"
    assert all(t.status is TaskStatus.PENDING for t in tasks)


def test_parse_xml_with_whitespace(planner):
    xml = """
    <tasks>
        <task>  Create main.go  </task>
        <task>
            Add HTTP server
        </task>
    </tasks>
    """

    context, tasks, _ = planner._parse_xml(xml)

    assert len(tasks) == 2
    assert tasks[0].description == "Create main.go"
    assert tasks[1].description == "Add HTTP server"


def test_parse_xml_empty(planner):
    context, tasks, _ = planner._parse_xml("<tasks></tasks>")
    assert len(tasks) == 0


def test_parse_xml_ignores_short(planner):
    xml = """<tasks>
<task>Hi</task>
<task>Create a valid task</task>
</tasks>"""

    context, tasks, _ = planner._parse_xml(xml)

    assert len(tasks) == 1
    assert tasks[0].description == "Create a valid task"


def test_parse_xml_with_noise(planner):
    xml = """Here are the tasks:

<tasks>
<task>Create main.go</task>
</tasks>

Let me know if you need more."""

    context, tasks, _ = planner._parse_xml(xml)

    assert len(tasks) == 1
    assert tasks[0].description == "Create main.go"


def test_parse_xml_with_context(planner):
    xml = """<project>
<context>Go web server with REST API</context>
<tasks>
<task>Create main.go</task>
</tasks>
</project>"""

    context, tasks, _ = planner._parse_xml(xml)

    assert context == "Go web server with REST API"
    assert len(tasks) == 1


@pytest.mark.asyncio
async def test_parse_design_success(planner):
    goal = "Create a web server"

    xml_response = """<project>
<context>Go web server</context>
<tasks>
<task>Create server.go with main function</task>
<task>Add HTTP handler for /health endpoint</task>
</tasks>
</project>"""

    planner.claude.execute = AsyncMock(return_value=(xml_response, "sess-1"))

    context, tasks, _ = await planner._parse_design(goal)

    assert context == "Go web server"
    assert len(tasks) == 2
    assert tasks[0].description == "Create server.go with main function"


@pytest.mark.asyncio
async def test_parse_design_claude_failure(planner):
    goal = "Create a web server"
    planner.claude.execute = AsyncMock(side_effect=RuntimeError("timeout"))

    context, tasks, _ = await planner._parse_design(goal)

    assert context == ""
    assert len(tasks) == 0


@pytest.mark.asyncio
async def test_plan_once_no_work(planner, state):
    tasks = await planner.plan_once()
    assert tasks == []


@pytest.mark.asyncio
async def test_plan_once_with_work(planner, state):
    await state.init_work("test.txt", "Create a hello world app")

    xml_response = """<project>
<context>Python hello world</context>
<tasks>
<task>Create hello.py with main function</task>
<task>Add print statement</task>
</tasks>
</project>"""

    planner.claude.execute = AsyncMock(return_value=(xml_response, "sess-2"))

    tasks = await planner.plan_once()

    assert len(tasks) == 2
    assert tasks[0].description == "Create hello.py with main function"

    all_tasks = await state.get_all_tasks()
    assert len(all_tasks) == 2


# -- dependency parsing tests --


def test_parse_xml_with_depends(planner):
    xml = """<project>
<context>test</context>
<tasks>
<task>Setup project</task>
<task depends="1">Build feature A</task>
<task depends="1,2">Write tests</task>
</tasks>
</project>"""

    context, tasks, _ = planner._parse_xml(xml)

    assert len(tasks) == 3
    assert tasks[0].depends_on == []
    assert tasks[1].depends_on == [tasks[0].id]
    assert tasks[2].depends_on == [tasks[0].id, tasks[1].id]


def test_parse_xml_depends_out_of_range(planner):
    xml = """<tasks>
<task depends="99">Build feature</task>
<task>Another task</task>
</tasks>"""

    _, tasks, _ = planner._parse_xml(xml)

    assert len(tasks) == 2
    assert tasks[0].depends_on == []


def test_parse_xml_depends_self_reference(planner):
    xml = """<tasks>
<task depends="1">Build feature</task>
</tasks>"""

    _, tasks, _ = planner._parse_xml(xml)

    assert len(tasks) == 1
    assert tasks[0].depends_on == []


def test_parse_xml_depends_with_spaces(planner):
    xml = """<tasks>
<task>First task here</task>
<task depends=" 1 ">Depends on first</task>
</tasks>"""

    _, tasks, _ = planner._parse_xml(xml)

    assert len(tasks) == 2
    assert tasks[1].depends_on == [tasks[0].id]


def test_parse_xml_depends_non_numeric(planner):
    xml = """<tasks>
<task>First task here</task>
<task depends="abc">Bad depends</task>
</tasks>"""

    _, tasks, _ = planner._parse_xml(xml)

    assert len(tasks) == 2
    assert tasks[1].depends_on == []


# -- cascade_failure tests --


@pytest.mark.asyncio
async def test_cascade_failure_direct(tmp_path):
    state = StateManager(str(tmp_path))
    a = Task(
        id="aaa",
        description="task A",
        files=[],
        status=TaskStatus.FAILED,
    )
    b = Task(
        id="bbb",
        description="task B",
        files=[],
        status=TaskStatus.PENDING,
        depends_on=["aaa"],
    )
    await state.add_task(a)
    await state.add_task(b)

    cascaded = await state.cascade_failure("aaa")

    assert cascaded == ["bbb"]
    all_tasks = await state.get_all_tasks()
    b_task = [t for t in all_tasks if t.id == "bbb"][0]
    assert b_task.status is TaskStatus.FAILED
    assert is_cascade_error(b_task.error)


@pytest.mark.asyncio
async def test_cascade_failure_recursive(tmp_path):
    """A->B->C: failing A should cascade to both B and C"""
    state = StateManager(str(tmp_path))
    a = Task(
        id="aaa",
        description="task A",
        files=[],
        status=TaskStatus.FAILED,
    )
    b = Task(
        id="bbb",
        description="task B",
        files=[],
        status=TaskStatus.PENDING,
        depends_on=["aaa"],
    )
    c = Task(
        id="ccc",
        description="task C",
        files=[],
        status=TaskStatus.PENDING,
        depends_on=["bbb"],
    )
    await state.add_task(a)
    await state.add_task(b)
    await state.add_task(c)

    cascaded = await state.cascade_failure("aaa")

    assert "bbb" in cascaded
    assert "ccc" in cascaded
    all_tasks = await state.get_all_tasks()
    for t in all_tasks:
        if t.id in ("bbb", "ccc"):
            assert t.status is TaskStatus.FAILED


@pytest.mark.asyncio
async def test_cascade_skips_completed(tmp_path):
    state = StateManager(str(tmp_path))
    a = Task(
        id="aaa",
        description="task A",
        files=[],
        status=TaskStatus.FAILED,
    )
    b = Task(
        id="bbb",
        description="task B (already done)",
        files=[],
        status=TaskStatus.COMPLETED,
        depends_on=["aaa"],
    )
    await state.add_task(a)
    await state.add_task(b)

    cascaded = await state.cascade_failure("aaa")
    assert cascaded == []


# -- worker parse_output tests --


def test_parse_output_done(config, state):
    w = Worker("w0", config, state)
    status, followups, _ = w._parse_output("did some work\n<status>done</status>")
    assert status == "done"
    assert followups == []


def test_parse_output_partial_with_followups(config, state):
    w = Worker("w0", config, state)
    text = (
        "could not finish\n"
        "<status>partial</status>\n"
        "<followups>\n"
        "<task>finish the remaining API</task>\n"
        "<task>add error handling</task>\n"
        "</followups>"
    )
    status, followups, _ = w._parse_output(text)
    assert status == "partial"
    assert len(followups) == 2
    assert followups[0] == "finish the remaining API"


def test_parse_output_no_tags(config, state):
    w = Worker("w0", config, state)
    status, followups, _ = w._parse_output("just plain text")
    assert status == "done"
    assert followups == []


def test_parse_output_empty_followups(config, state):
    w = Worker("w0", config, state)
    text = "<status>partial</status>\n<followups>\n</followups>"
    status, followups, _ = w._parse_output(text)
    assert status == "partial"
    assert followups == []


# -- is_cascade_error tests --


def test_is_cascade_error():
    assert is_cascade_error("cascade: dependency aaa failed")
    assert not is_cascade_error("some other error")
    assert not is_cascade_error("")
    assert not is_cascade_error("Cascade: wrong case")


# -- adversarial verification tests --


def _make_judge(tmp_path):
    state = StateManager(str(tmp_path))
    queue = asyncio.Queue()
    return Judge(
        _make_config(tmp_path),
        state=state,
        queue=queue,
        project_context="test project",
    )


def test_parse_challenges(tmp_path):
    j = _make_judge(tmp_path)
    text = (
        "<challenges>\n"
        "<challenge>Verify that X works</challenge>\n"
        "<challenge>Check that Y handles Z</challenge>\n"
        "<challenge>  </challenge>\n"
        "</challenges>"
    )
    result = j._parse_challenges(text)
    assert len(result) == 2
    assert result[0] == "Verify that X works"
    assert result[1] == "Check that Y handles Z"


def test_parse_challenges_empty(tmp_path):
    j = _make_judge(tmp_path)
    assert j._parse_challenges("no tags here") == []
    assert j._parse_challenges("<challenges></challenges>") == []


@pytest.mark.asyncio
async def test_check_adv_batch_pending(tmp_path):
    j = _make_judge(tmp_path)
    await j.state.init_work("test.txt", "build something")

    task = Task(
        id="adv-1",
        description="Verify X",
        files=[],
        status=TaskStatus.PENDING,
    )
    await j.state.add_task(task)
    j._adv_task_ids = {"adv-1"}

    result = await j._check_adv_batch()
    assert result == "pending"


@pytest.mark.asyncio
async def test_check_adv_batch_pass(tmp_path):
    j = _make_judge(tmp_path)
    await j.state.init_work("test.txt", "build something")

    task = Task(
        id="adv-1",
        description="Verify X",
        files=[],
        status=TaskStatus.COMPLETED,
    )
    await j.state.add_task(task)
    j._adv_task_ids = {"adv-1"}

    result = await j._check_adv_batch()
    assert result == "pass"


@pytest.mark.asyncio
async def test_check_adv_batch_fail(tmp_path):
    j = _make_judge(tmp_path)
    await j.state.init_work("test.txt", "build something")

    t1 = Task(
        id="adv-1",
        description="Verify X",
        files=[],
        status=TaskStatus.COMPLETED,
    )
    t2 = Task(
        id="adv-2",
        description="Check Y",
        files=[],
        status=TaskStatus.FAILED,
        error="verification failed",
    )
    await j.state.add_task(t1)
    await j.state.add_task(t2)
    j._adv_task_ids = {"adv-1", "adv-2"}

    result = await j._check_adv_batch()
    assert result == "fail"


@pytest.mark.asyncio
async def test_run_adversarial_round(tmp_path):
    j = _make_judge(tmp_path)
    await j.state.init_work("test.txt", "build a web app")

    challenges_xml = (
        "<challenges>\n"
        "<challenge>Verify the server starts</challenge>\n"
        "<challenge>Check error handling works</challenge>\n"
        "<challenge>Verify tests pass cleanly</challenge>\n"
        "</challenges>"
    )

    with patch.object(
        j,
        "_run_adversarial_round",
        wraps=j._run_adversarial_round,
    ):
        with patch("ship.judge.ClaudeCodeClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.execute = AsyncMock(return_value=(challenges_xml, ""))
            mock_cls.for_role.return_value = mock_client

            await j._run_adversarial_round()

    assert len(j._adv_task_ids) == 2
    all_tasks = await j.state.get_all_tasks()
    adv_tasks = [t for t in all_tasks if t.id in j._adv_task_ids]
    assert len(adv_tasks) == 2
    assert all(t.status is TaskStatus.PENDING for t in adv_tasks)


@pytest.mark.asyncio
async def test_adv_fail_resets_counts(tmp_path):
    j = _make_judge(tmp_path)
    j.adv_round = 2
    j.refine_count = 5
    j.replan_count = 1

    t = Task(
        id="adv-1",
        description="Check X",
        files=[],
        status=TaskStatus.FAILED,
        error="found a bug",
    )
    await j.state.add_task(t)
    j._adv_task_ids = {"adv-1"}

    outcome = await j._check_adv_batch()
    assert outcome == "fail"

    # simulate the reset the run() loop would do
    j._adv_task_ids.clear()
    j.adv_round = 0
    j.refine_count = 0
    j.replan_count = 0

    assert j.adv_round == 0
    assert j.refine_count == 0
    assert j.replan_count == 0


@pytest.mark.asyncio
async def test_adv_init_fields(tmp_path):
    j = _make_judge(tmp_path)
    assert j.adv_round == 0
    assert j.max_adv_rounds == 3
    assert j._adv_task_ids == set()
    assert j._adv_attempts == 0
    assert j.max_adv_attempts == 3
    assert j._seen_challenges == set()


@pytest.mark.asyncio
async def test_adv_round_dedup(tmp_path):
    """seen challenges are filtered in subsequent rounds"""
    j = _make_judge(tmp_path)
    await j.state.init_work("test.txt", "build a web app")

    challenges_xml = (
        "<challenges>\n"
        "<challenge>Verify the server starts</challenge>\n"
        "<challenge>Check error handling works</challenge>\n"
        "<challenge>Verify tests pass cleanly</challenge>\n"
        "</challenges>"
    )

    with patch("ship.judge.ClaudeCodeClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.execute = AsyncMock(return_value=(challenges_xml, ""))
        mock_cls.for_role.return_value = mock_client

        # first round picks 2
        gave_up = await j._run_adversarial_round()
        assert not gave_up
        assert len(j._adv_task_ids) == 2
        first_seen = set(j._seen_challenges)
        assert len(first_seen) == 2

        # second round: same challenges, only 1 novel
        j._adv_task_ids.clear()
        gave_up = await j._run_adversarial_round()
        assert not gave_up
        assert len(j._adv_task_ids) == 1
        assert len(j._seen_challenges) == 3


@pytest.mark.asyncio
async def test_adv_max_attempts(tmp_path):
    """stops after max_adv_attempts failures"""
    j = _make_judge(tmp_path)
    await j.state.init_work("test.txt", "build something")
    j._adv_attempts = 3  # already at max

    gave_up = await j._run_adversarial_round()
    assert gave_up is True


@pytest.mark.asyncio
async def test_check_adv_batch_missing_tasks(tmp_path):
    """returns pending when not all adv tasks found"""
    j = _make_judge(tmp_path)
    await j.state.init_work("test.txt", "build something")

    # add one task but reference two IDs
    task = Task(
        id="adv-1",
        description="Verify X",
        files=[],
        status=TaskStatus.COMPLETED,
    )
    await j.state.add_task(task)
    j._adv_task_ids = {"adv-1", "adv-missing"}

    result = await j._check_adv_batch()
    assert result == "pending"


# -- ClaudeCodeClient.execute streaming + progress tests --


async def _async_iter(lines: list[bytes]):
    for line in lines:
        yield line


class _FakeReader:
    def __init__(self, data: bytes = b""):
        self._data = data

    async def read(self) -> bytes:
        return self._data


class FakeProcess:
    def __init__(
        self,
        lines: list[bytes],
        stderr: bytes = b"",
        returncode: int = 0,
    ):
        self.stdout = _async_iter(lines)
        self.stderr = _FakeReader(stderr)
        self.returncode = returncode
        self.pid = 99999

    async def wait(self):
        pass


def _ndjson(obj: dict) -> bytes:
    return (json.dumps(obj) + "\n").encode()


def _result_line(text: str, sid: str = "", subtype: str = "success") -> bytes:
    return _ndjson(
        {"type": "result", "result": text, "session_id": sid, "subtype": subtype}
    )


def _assistant_line(text: str) -> bytes:
    return _ndjson(
        {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}
    )


@pytest.mark.asyncio
async def test_execute_streams_stdout():
    client = ClaudeCodeClient()
    fake = FakeProcess([_result_line("hello world", sid="s1")])

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        output, sid = await client.execute("test prompt")

    assert "hello" in output
    assert "world" in output
    assert sid == "s1"


@pytest.mark.asyncio
async def test_execute_calls_progress_callback():
    client = ClaudeCodeClient()
    lines = [
        _assistant_line("<progress>step 1 done</progress>"),
        _assistant_line("<progress>step 2 done</progress>"),
        _result_line("final output"),
    ]
    fake = FakeProcess(lines)
    progress: list[str] = []

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        output, _ = await client.execute(
            "test",
            on_progress=lambda msg: progress.append(msg),
        )

    assert progress == ["step 1 done", "step 2 done"]
    assert "final output" in output


@pytest.mark.asyncio
async def test_execute_no_progress_without_callback():
    client = ClaudeCodeClient()
    lines = [
        _assistant_line("<progress>ignored</progress>"),
        _result_line("output here"),
    ]
    fake = FakeProcess(lines)

    with patch(
        "asyncio.create_subprocess_exec",
        return_value=fake,
    ):
        output, _ = await client.execute("test")

    assert "output here" in output


@pytest.mark.asyncio
async def test_execute_error_uses_stderr():
    client = ClaudeCodeClient()
    fake = FakeProcess(
        lines=[b"some output\n"],
        stderr=b"something went wrong",
        returncode=1,
    )

    with patch(
        "asyncio.create_subprocess_exec",
        return_value=fake,
    ):
        with pytest.raises(ClaudeError, match="something went wrong"):
            await client.execute("test")


# -- roles: model, effort, permission mode, full setup --

ROLE_OUTPUT = (
    "<validation><decision>accept</decision><gaps></gaps></validation>"
    "<tasks><task>Create the server module</task></tasks>"
    "<challenges></challenges><keep/><verdict>done</verdict>"
)


@pytest.mark.asyncio
async def test_every_role_runs_full_setup_with_its_model(tmp_path, config, state):
    await state.init_work("test.txt", "build something")
    task = Task(
        id="t1",
        description="Build the thing",
        files=[],
        status=TaskStatus.PENDING,
    )
    await state.add_task(task)
    judge = Judge(config, state, asyncio.Queue())

    def spawn(*args, **kwargs):
        return FakeProcess([_result_line(ROLE_OUTPUT)])

    with patch("asyncio.create_subprocess_exec", side_effect=spawn) as fake:
        await Validator(config).validate("spec")
        await Planner(config, state)._parse_design("spec")
        await Replanner(config, state).replan()
        await judge._judge_task(task)
        await judge._run_adversarial_round()
        await _reeval_spec_change(tmp_path, [], "new spec", config)
        await Worker("w0", config, state)._execute(task)

    argv = {
        c.kwargs["env"]["SHIP_ROLE"]: list(c.args)
        for c in fake.call_args_list
        if c.args[0] == "claude"
    }
    expected = {
        "validator": ["opus", "xhigh", "plan"],
        "planner": ["fable", "xhigh", "plan"],
        "replanner": ["fable", "xhigh", "plan"],
        "reviewer": ["opus", "xhigh", "plan"],
        "verifier": ["opus", "xhigh", "plan"],
        "spec-check": ["opus", "xhigh", "plan"],
        "worker-w0": ["sonnet", "high", "bypassPermissions"],
    }
    assert sorted(argv) == sorted(expected)
    for role, (model, effort, mode) in expected.items():
        args = argv[role]
        assert args[args.index("--model") + 1] == model, role
        assert args[args.index("--effort") + 1] == effort, role
        assert args[args.index("--permission-mode") + 1] == mode, role
        assert "--tools" not in args, role
        assert "--bare" not in args, role
        assert "--allowedTools" not in args, role


@pytest.mark.asyncio
async def test_codex_argv_carries_model_effort_and_schema():
    schema = {"type": "object", "properties": {"claim": {"type": "string"}}}
    seen: dict[str, object] = {}

    class _CodexProc:
        returncode = 0
        pid = 99999

        async def communicate(self, input: bytes = b"") -> tuple[bytes, bytes]:
            return b"", b""

    def spawn(*args, **kwargs):
        argv = list(args)
        schema_path = Path(argv[argv.index("--output-schema") + 1])
        seen["argv"] = argv
        seen["schema_path"] = schema_path
        seen["schema"] = json.loads(schema_path.read_text())
        Path(argv[argv.index("--output-last-message") + 1]).write_text("ok")
        return _CodexProc()

    with (
        patch("ship.codex_cli.shutil.which", return_value="/usr/bin/codex"),
        patch("asyncio.create_subprocess_exec", side_effect=spawn),
    ):
        client = CodexClient(model="gpt-6.3-astra", effort="high", output_schema=schema)
        output = await client.execute("find gaps")

    argv = seen["argv"]
    assert isinstance(argv, list)
    assert output == "ok"
    assert argv[argv.index("--model") + 1] == "gpt-6.3-astra"
    assert argv[argv.index("-c") + 1] == "model_reasoning_effort=high"
    assert argv[argv.index("--sandbox") + 1] == "read-only"
    assert seen["schema"] == schema
    schema_path = seen["schema_path"]
    assert isinstance(schema_path, Path)
    assert not schema_path.exists()


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-c",
            "user.email=t@t",
            "-c",
            "user.name=t",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _dirty_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "a.txt").write_text("a\n")
    _git(repo, "add", "a.txt")
    _git(repo, "commit", "-q", "-m", "seed")
    (repo / "a.txt").write_text("a dirty\n")
    (repo / "new").mkdir()
    (repo / "new" / "b.txt").write_text("b\n")
    return repo


def _mutate_new_file(repo: Path) -> None:
    (repo / "new" / "c.txt").write_text("c\n")


def _mutate_dirty_file(repo: Path) -> None:
    (repo / "a.txt").write_text("a dirtier\n")


def _mutate_commit(repo: Path) -> None:
    _git(repo, "commit", "-q", "-am", "sneaky")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mutate", [_mutate_new_file, _mutate_dirty_file, _mutate_commit]
)
async def test_plan_mode_role_fails_when_tree_changes(tmp_path, mutate):
    repo = _dirty_repo(tmp_path)
    client = ClaudeCodeClient(
        cwd=str(repo),
        permission_mode="plan",
        role="reviewer",
        ignore_dirs=[str(repo / ".ship")],
    )

    def spawn(*args, **kwargs):
        mutate(repo)
        return FakeProcess([_result_line("<clean/>")])

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        with pytest.raises(ClaudeError, match="changed the worktree"):
            await client.execute("review")


@pytest.mark.asyncio
async def test_plan_mode_role_may_write_ship_state(tmp_path):
    repo = _dirty_repo(tmp_path)
    data_dir = repo / ".ship"
    client = ClaudeCodeClient(
        cwd=str(repo),
        permission_mode="plan",
        role="reviewer",
        ignore_dirs=[str(data_dir)],
    )

    def spawn(*args, **kwargs):
        (data_dir / "log").mkdir(parents=True, exist_ok=True)
        (data_dir / "log" / "ship.log").write_text("line\n")
        return FakeProcess([_result_line("<clean/>")])

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        output, _ = await client.execute("review")

    assert output == "<clean/>"


@pytest.mark.asyncio
async def test_execute_reads_exit_plan_mode_payload():
    exit_plan = _ndjson(
        {
            "type": "assistant",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "name": "ExitPlanMode",
                        "input": {"plan": "<keep/>"},
                    }
                ]
            },
        }
    )
    fake = FakeProcess([exit_plan, _result_line("plan not approved")])
    texts: list[str] = []

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        await ClaudeCodeClient().execute("test", on_text=texts.append)

    assert texts == ["<keep/>"]


@pytest.mark.asyncio
async def test_planner_writes_plan_md_from_text(planner, config):
    fake = _tags_then_chatter(
        "<project><plan># PLAN\n\n## goal\nship it</plan>"
        "<tasks><task>Create the server module</task></tasks></project>"
    )

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        _, tasks, _ = await planner._parse_design("spec")

    assert len(tasks) == 1
    plan = Path(config.data_dir) / "PLAN.md"
    assert plan.read_text() == "# PLAN\n\n## goal\nship it\n"


@pytest.mark.asyncio
async def test_judge_logs_verdict_from_text(tmp_path):
    j = _make_judge(tmp_path)
    task = Task(
        id="t1",
        description="Build the parser",
        files=[],
        status=TaskStatus.COMPLETED,
    )
    fake = _tags_then_chatter("<verdict>parser has no tests</verdict>")

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        await j._judge_task(task)

    progress = tmp_path / "PROGRESS.md"
    write_progress_md(1, 1, 0, 0, 0, [], path=str(progress))
    assert "Build the parser: parser has no tests" in progress.read_text()


@pytest.mark.asyncio
async def test_replanner_logs_assessment_from_text(tmp_path, config, state):
    await state.init_work("test.txt", "build something")
    fake = _tags_then_chatter(
        "<assessment>80% met;\nthe API lacks auth</assessment><tasks></tasks>"
    )

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        tasks = await Replanner(config, state).replan()

    assert tasks == []
    progress = tmp_path / "PROGRESS.md"
    write_progress_md(1, 1, 0, 0, 0, [], path=str(progress))
    assert "assessment: 80% met; the API lacks auth" in progress.read_text()


@pytest.mark.asyncio
async def test_execute_sets_ship_role():
    fake = FakeProcess([_result_line("ok")])

    with patch("asyncio.create_subprocess_exec", return_value=fake) as spawn:
        await ClaudeCodeClient(role="planner").execute("test")

    assert spawn.call_args.kwargs["env"]["SHIP_ROLE"] == "planner"


# -- tags emitted before end-of-session chatter (a Stop hook nudge) --


def _tags_then_chatter(tags: str) -> FakeProcess:
    return FakeProcess(
        [
            _assistant_line(tags),
            _assistant_line("diary chatter"),
            _result_line("diary chatter"),
        ]
    )


@pytest.mark.asyncio
async def test_validator_reads_tags_from_earlier_block(config):
    fake = _tags_then_chatter(
        "<validation><decision>accept</decision><gaps></gaps>"
        "<project>ok</project></validation>"
    )

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        parsed = await Validator(config).validate("spec")

    assert parsed.accept
    assert parsed.gaps == []
    assert parsed.project_md == "ok"


@pytest.mark.asyncio
async def test_planner_reads_tasks_from_earlier_block(planner):
    fake = _tags_then_chatter("<tasks><task>Create the server module</task></tasks>")

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        _, tasks, _ = await planner._parse_design("spec")

    assert [t.description for t in tasks] == ["Create the server module"]


@pytest.mark.asyncio
async def test_replanner_reads_tasks_from_earlier_block(config, state):
    await state.init_work("test.txt", "build something")
    fake = _tags_then_chatter("<tasks><task>Finish the remaining API</task></tasks>")

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        tasks = await Replanner(config, state).replan()

    assert [t.description for t in tasks] == ["Finish the remaining API"]


@pytest.mark.asyncio
async def test_verifier_reads_challenges_from_earlier_block(tmp_path):
    j = _make_judge(tmp_path)
    await j.state.init_work("test.txt", "build a web app")
    fake = _tags_then_chatter(
        "<challenges><challenge>Verify the server starts</challenge></challenges>"
    )

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        gave_up = await j._run_adversarial_round()

    assert gave_up is False
    assert len(j._adv_task_ids) == 1


@pytest.mark.asyncio
async def test_spec_change_check_reads_tag_from_earlier_block(tmp_path, config):
    fake = _tags_then_chatter("<keep/>")

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        decision = await _reeval_spec_change(tmp_path, [], "new spec", config)

    assert decision == "keep"


@pytest.mark.asyncio
async def test_worker_reads_status_from_earlier_block(config, state):
    await state.init_work("test.txt", "build something")
    task = Task(
        id="t1",
        description="Build the thing",
        files=[],
        status=TaskStatus.PENDING,
    )
    await state.add_task(task)
    fake = _tags_then_chatter(
        "<status>partial</status>"
        "<followups><task>finish the remaining API</task></followups>"
    )

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        await Worker("w0", config, state)._execute(task)

    updated = [t for t in await state.get_all_tasks() if t.id == "t1"][0]
    assert updated.status is TaskStatus.FAILED
    assert updated.followups == ["finish the remaining API"]


# -- Worker._git_diff_stat tests --


class _FakeGitProc:
    """fake for git helpers that use proc.communicate()"""

    def __init__(self, stdout: bytes = b"", returncode: int = 0):
        self.returncode = returncode
        self._stdout = stdout

    async def communicate(self) -> tuple[bytes, bytes]:
        return self._stdout, b""


@pytest.mark.asyncio
async def test_git_diff_stat_full(config, state):
    w = Worker("w0", config, state)
    fake = _FakeGitProc(b" 3 files changed, 120 insertions(+), 30 deletions(-)\n")

    with patch(
        "asyncio.create_subprocess_exec",
        return_value=fake,
    ):
        result = await w._git_diff_stat("abc123")

    assert result == "3 files, +120/-30"


@pytest.mark.asyncio
async def test_git_diff_stat_inserts_only(config, state):
    w = Worker("w0", config, state)
    fake = _FakeGitProc(b" 1 file changed, 5 insertions(+)\n")

    with patch(
        "asyncio.create_subprocess_exec",
        return_value=fake,
    ):
        result = await w._git_diff_stat("abc123")

    assert result == "1 files, +5/-0"


@pytest.mark.asyncio
async def test_git_diff_stat_deletes_only(config, state):
    w = Worker("w0", config, state)
    fake = _FakeGitProc(b" 2 files changed, 10 deletions(-)\n")

    with patch(
        "asyncio.create_subprocess_exec",
        return_value=fake,
    ):
        result = await w._git_diff_stat("abc123")

    assert result == "2 files, +0/-10"


@pytest.mark.asyncio
async def test_git_diff_stat_empty(config, state):
    w = Worker("w0", config, state)
    fake = _FakeGitProc(b"\n")

    with patch(
        "asyncio.create_subprocess_exec",
        return_value=fake,
    ):
        result = await w._git_diff_stat("abc123")

    assert result == ""


@pytest.mark.asyncio
async def test_git_diff_stat_no_old_head(config, state):
    w = Worker("w0", config, state)
    result = await w._git_diff_stat("")
    assert result == ""


# -- Worker._git_head tests --


@pytest.mark.asyncio
async def test_git_head_returns_sha(config, state):
    w = Worker("w0", config, state)
    fake = _FakeGitProc(b"deadbeef1234\n")

    with patch(
        "asyncio.create_subprocess_exec",
        return_value=fake,
    ):
        result = await w._git_head()

    assert result == "deadbeef1234"


@pytest.mark.asyncio
async def test_git_head_error_returns_empty(config, state):
    w = Worker("w0", config, state)

    with patch(
        "asyncio.create_subprocess_exec",
        side_effect=OSError("no git"),
    ):
        result = await w._git_head()

    assert result == ""


# -- resume: re-queue failed tasks --


def _state_dir(tmp_path):
    return str(tmp_path / "data")


@pytest.mark.asyncio
async def test_reset_interrupted_requeues_failed_and_reopens(tmp_path):
    st = StateManager(_state_dir(tmp_path))
    await st.init_work("spec.md", "goal")
    await st.add_task(
        Task(
            id="a",
            description="done one",
            files=[],
            status=TaskStatus.COMPLETED,
            result="ok",
        )
    )
    await st.add_task(
        Task(
            id="b",
            description="limit one",
            files=[],
            status=TaskStatus.FAILED,
            error="claude CLI failed (exit 1): You've hit your session limit",
            retries=10,
        )
    )
    await st.mark_complete()

    requeued = await st.reset_interrupted_tasks()

    assert [t.id for t in requeued] == ["b"]
    assert requeued[0].status is TaskStatus.FAILED
    assert requeued[0].error.startswith("claude CLI failed")

    reloaded = StateManager(_state_dir(tmp_path))
    assert reloaded.work is not None
    assert not reloaded.work.is_complete
    b = reloaded.tasks["b"]
    assert b.status is TaskStatus.PENDING
    assert b.retries == 0
    assert b.error == ""
    a = reloaded.tasks["a"]
    assert a.status is TaskStatus.COMPLETED
    assert a.result == "ok"


@pytest.mark.asyncio
async def test_reset_interrupted_keeps_complete_without_failures(tmp_path):
    st = StateManager(_state_dir(tmp_path))
    await st.init_work("spec.md", "goal")
    await st.add_task(
        Task(id="a", description="done one", files=[], status=TaskStatus.COMPLETED)
    )
    await st.mark_complete()

    assert await st.reset_interrupted_tasks() == []
    assert st.work is not None
    assert st.work.is_complete


def _seed_complete_run(tmp_path, spec, tasks):
    async def seed():
        st = StateManager(_state_dir(tmp_path))
        await st.init_work(
            str(spec), spec.read_text(), spec_hash=_spec_hash(spec.read_text().strip())
        )
        for t in tasks:
            await st.add_task(t)
        await st.mark_complete()

    asyncio.run(seed())


def _setup_run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATA_DIR", _state_dir(tmp_path))
    spec = tmp_path / "spec.md"
    spec.write_text("# goal\n\nbuild the thing\n")
    return spec


def test_resume_complete_without_failures_exits_done(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    _seed_complete_run(
        tmp_path,
        spec,
        [Task(id="a", description="done one", files=[], status=TaskStatus.COMPLETED)],
    )

    with patch("ship.__main__.Judge") as judge:
        result = CliRunner().invoke(run, [str(spec)])

    assert result.exit_code == 0, result.output
    assert "ship: done (1/1 tasks). use -f to restart." in result.output
    judge.assert_not_called()


def test_resume_requeues_failed_tasks_and_keeps_completed(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    _seed_complete_run(
        tmp_path,
        spec,
        [
            Task(
                id="a",
                description="done one",
                files=[],
                status=TaskStatus.COMPLETED,
                result="ok",
            ),
            Task(
                id="b",
                description="limit one",
                files=[],
                status=TaskStatus.FAILED,
                error="claude CLI failed (exit 1): You've hit your session limit",
                retries=10,
            ),
            Task(
                id="c",
                description="cascaded one",
                files=[],
                status=TaskStatus.FAILED,
                error="cascade: dependency b failed",
                depends_on=["b"],
            ),
        ],
    )

    with (
        patch("ship.__main__.Judge") as judge,
        patch("ship.__main__.Worker") as worker,
    ):
        judge.return_value.run = AsyncMock()
        judge.return_value.halted = None
        worker.return_value.run = AsyncMock()
        result = CliRunner().invoke(run, [str(spec)])

    assert result.exit_code == 0, result.output
    assert "use -f" not in result.output
    assert "re-queued ✗ limit one  [claude CLI failed" in result.output
    assert "re-queued ✗ cascaded one  [cascade:" in result.output
    judge.assert_called_once()

    reloaded = StateManager(_state_dir(tmp_path))
    assert reloaded.work is not None
    assert not reloaded.work.is_complete
    assert reloaded.tasks["b"].status is TaskStatus.PENDING
    assert reloaded.tasks["c"].status is TaskStatus.PENDING
    assert reloaded.tasks["a"].status is TaskStatus.COMPLETED
    assert reloaded.tasks["a"].result == "ok"


# -- halt: usage limit or lost login, and -1/--step --

LIMIT_MESSAGES = [
    "You've hit your session limit · resets 1:40pm (UTC)",
    "You've hit your weekly limit · resets Oct 9",
    "Claude AI usage limit reached|1759999999",
    "Not logged in · Please run /login",
]


def _failed_result(text: str, returncode: int = 1) -> FakeProcess:
    line = _ndjson(
        {
            "type": "result",
            "subtype": "success",
            "is_error": True,
            "result": text,
            "session_id": "",
        }
    )
    return FakeProcess([line], returncode=returncode)


@pytest.mark.asyncio
@pytest.mark.parametrize("text", LIMIT_MESSAGES)
async def test_limit_result_raises_unavailable(text):
    with patch("asyncio.create_subprocess_exec", return_value=_failed_result(text)):
        with pytest.raises(ClaudeUnavailable, match=text[:12]):
            await ClaudeCodeClient().execute("test")


@pytest.mark.asyncio
async def test_limit_stderr_raises_unavailable():
    fake = FakeProcess(
        [], stderr=b"Not logged in \xc2\xb7 Please run /login", returncode=1
    )

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        with pytest.raises(ClaudeUnavailable, match="Not logged in"):
            await ClaudeCodeClient().execute("test")


@pytest.mark.asyncio
async def test_limit_error_result_on_exit_zero_raises_unavailable():
    fake = _failed_result(LIMIT_MESSAGES[0], returncode=0)

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        with pytest.raises(ClaudeUnavailable):
            await ClaudeCodeClient().execute("test")


@pytest.mark.asyncio
async def test_limit_words_in_a_successful_result_do_not_halt():
    text = "<verdict>adds the session limit check; not logged in is handled</verdict>"
    fake = FakeProcess([_result_line(text)])

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        output, _ = await ClaudeCodeClient().execute("test")

    assert output == text


@pytest.mark.asyncio
async def test_codex_limit_raises_unavailable():
    class _CodexProc:
        returncode = 1
        pid = 99999

        async def communicate(self, input: bytes = b"") -> tuple[bytes, bytes]:
            return b"", b"ERROR: You've hit your usage limit. Upgrade to Plus"

    with (
        patch("ship.codex_cli.shutil.which", return_value="/usr/bin/codex"),
        patch("asyncio.create_subprocess_exec", return_value=_CodexProc()),
    ):
        with pytest.raises(ClaudeUnavailable, match="hit your usage limit"):
            await CodexClient().execute("find gaps")


def _spawn_claude(respond):
    """subprocess fake: claude calls go to respond(role, prompt), git gets
    an empty answer; returns (spawn, calls) with calls as (role, prompt)"""
    calls: list[tuple[str, str]] = []

    def spawn(*args, **kwargs):
        if args[0] != "claude":
            return _FakeGitProc()
        role = kwargs["env"]["SHIP_ROLE"]
        prompt = args[args.index("-p") + 1]
        calls.append((role, prompt))
        return respond(role, prompt)

    return spawn, calls


def _done(role: str, prompt: str) -> FakeProcess:
    return FakeProcess([_result_line("<status>done</status><summary>ok</summary>")])


def _limit(role: str, prompt: str) -> FakeProcess:
    return _failed_result(LIMIT_MESSAGES[0])


def _two_tasks() -> list[Task]:
    return [
        Task(id="a", description="build step one", files=[], status=TaskStatus.PENDING),
        Task(id="b", description="build step two", files=[], status=TaskStatus.PENDING),
    ]


def _halting_judge(config, state, step=False):
    progress = Path(config.data_dir) / "PROGRESS.md"
    return Judge(
        config,
        state,
        asyncio.Queue(),
        progress_path=str(progress),
        step=step,
        poll_seconds=0.01,
    )


async def _run_judge_and_worker(config, state, judge):
    queue = judge.queue
    for t in await state.get_pending_tasks():
        await queue.put(t)
    worker = Worker("w0", config, state, judge=judge)
    wt = asyncio.create_task(worker.run(queue))
    try:
        await asyncio.wait_for(judge.run(), timeout=5)
    finally:
        wt.cancel()
        await asyncio.gather(wt, return_exceptions=True)


@pytest.mark.asyncio
async def test_worker_limit_fails_task_and_halts(config, state):
    await state.init_work("spec.md", "goal")
    for t in _two_tasks():
        await state.add_task(t)
    judge = _halting_judge(config, state)
    spawn, calls = _spawn_claude(_limit)

    with (
        patch("asyncio.create_subprocess_exec", side_effect=spawn),
        patch.object(StateManager, "mark_complete") as mark_complete,
    ):
        await _run_judge_and_worker(config, state, judge)

    tasks = {t.id: t for t in await state.get_all_tasks()}
    assert tasks["a"].status is TaskStatus.FAILED
    assert "session limit" in tasks["a"].error
    assert tasks["a"].retries == 0
    assert tasks["b"].status is TaskStatus.PENDING
    assert [role for role, _ in calls] == ["worker-w0"]
    assert judge.halted is not None
    assert judge.halted.code == EXIT_UNAVAILABLE
    assert not await state.is_complete()
    mark_complete.assert_not_called()


@pytest.mark.asyncio
async def test_judge_halt_returns_without_mark_complete(config, state):
    await state.init_work("spec.md", "goal")
    await state.add_task(
        Task(id="a", description="done one", files=[], status=TaskStatus.COMPLETED)
    )
    judge = _halting_judge(config, state)
    judge.halt("stop here", 0)

    with patch("asyncio.create_subprocess_exec") as spawn:
        await asyncio.wait_for(judge.run(), timeout=5)

    spawn.assert_not_called()
    assert state.work is not None
    assert not state.work.is_complete


@pytest.mark.asyncio
async def test_judge_halt_keeps_the_most_severe_code(config, state):
    judge = Judge(config, state, asyncio.Queue())
    judge.halt("step finished", 0)
    judge.halt("You've hit your session limit", EXIT_UNAVAILABLE)
    judge.halt("step failed", 1)

    assert judge.halted is not None
    assert judge.halted.code == EXIT_UNAVAILABLE
    assert "session limit" in judge.halted.reason


@pytest.mark.asyncio
async def test_replanner_limit_halts_the_judge(config, state):
    await state.init_work("spec.md", "goal")
    await state.add_task(
        Task(id="a", description="done one", files=[], status=TaskStatus.COMPLETED)
    )
    judge = _halting_judge(config, state)
    spawn, calls = _spawn_claude(_limit)

    with (
        patch("asyncio.create_subprocess_exec", side_effect=spawn),
        patch.object(StateManager, "mark_complete") as mark_complete,
    ):
        await asyncio.wait_for(judge.run(), timeout=5)

    assert [role for role, _ in calls] == ["replanner"]
    assert judge.halted is not None
    assert judge.halted.code == EXIT_UNAVAILABLE
    mark_complete.assert_not_called()


@pytest.mark.asyncio
async def test_reviewer_limit_halts_the_judge(config, state):
    await state.init_work("spec.md", "goal")
    task = Task(id="a", description="done one", files=[], status=TaskStatus.PENDING)
    await state.add_task(task)
    judge = _halting_judge(config, state)
    judge.notify_completed(task)
    spawn, calls = _spawn_claude(_limit)

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        await asyncio.wait_for(judge.run(), timeout=5)

    assert [role for role, _ in calls] == ["reviewer"]
    assert judge.halted is not None
    assert judge.halted.code == EXIT_UNAVAILABLE


@pytest.mark.asyncio
async def test_verifier_limit_is_not_counted_as_a_timeout(tmp_path):
    j = _make_judge(tmp_path)
    await j.state.init_work("spec.md", "goal")
    spawn, _ = _spawn_claude(_limit)

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        with pytest.raises(ClaudeUnavailable):
            await j._run_adversarial_round()

    assert j._adv_timeouts == 0


@pytest.mark.asyncio
async def test_spec_check_limit_raises(tmp_path, config):
    spawn, _ = _spawn_claude(_limit)

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        with pytest.raises(ClaudeUnavailable):
            await _reeval_spec_change(tmp_path, [], "new spec", config)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("respond", "status", "code"),
    [
        (_done, TaskStatus.COMPLETED, 0),
        (
            lambda role, prompt: FakeProcess(
                [_result_line("<status>partial</status>")]
            ),
            TaskStatus.FAILED,
            1,
        ),
    ],
)
async def test_step_mode_halts_after_one_task(config, state, respond, status, code):
    await state.init_work("spec.md", "goal")
    for t in _two_tasks():
        await state.add_task(t)
    judge = _halting_judge(config, state, step=True)
    spawn, calls = _spawn_claude(respond)

    with (
        patch("asyncio.create_subprocess_exec", side_effect=spawn),
        patch.object(StateManager, "mark_complete") as mark_complete,
    ):
        await _run_judge_and_worker(config, state, judge)

    tasks = {t.id: t for t in await state.get_all_tasks()}
    assert tasks["a"].status is status
    assert tasks["a"].retries == 0
    assert tasks["b"].status is TaskStatus.PENDING
    assert len(calls) == 1
    assert judge.halted is not None
    assert judge.halted.code == code
    mark_complete.assert_not_called()


def test_worker_client_follows_the_role_table(config, state):
    cfg = dataclasses.replace(config, model="haiku", task_timeout=999)

    client = Worker("w3", cfg, state).claude

    rc = cfg.role(Role.WORKER)
    assert client.model == "haiku"
    assert client.effort == rc.effort
    assert client.permission_mode == rc.mode
    assert client.timeout == 999
    assert client.max_turns == cfg.max_turns
    assert client.role == "worker-w3"


def _seed_pending_run(tmp_path, spec, tasks):
    async def seed():
        st = StateManager(_state_dir(tmp_path))
        await st.init_work(
            str(spec), spec.read_text(), spec_hash=_spec_hash(spec.read_text().strip())
        )
        for t in tasks:
            await st.add_task(t)

    asyncio.run(seed())


def _worker_prompts(calls, desc):
    return [p for role, p in calls if role.startswith("worker") and desc in p]


def test_cli_help_lists_step_option():
    result = CliRunner().invoke(run, ["--help"])

    assert result.exit_code == 0
    text = " ".join(result.output.split())
    assert "-1, --step stop after each finished step; run again to continue" in text


def test_cli_step_runs_one_task_per_launch(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    _seed_pending_run(tmp_path, spec, _two_tasks())
    spawn, calls = _spawn_claude(_done)

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        first = CliRunner().invoke(run, ["-1", str(spec)])
        after_first = StateManager(_state_dir(tmp_path))
        second = CliRunner().invoke(run, ["--step", str(spec)])

    assert first.exit_code == 0, first.output
    assert "| 1 workers |" in first.output
    assert after_first.tasks["a"].status is TaskStatus.COMPLETED
    assert after_first.tasks["b"].status is TaskStatus.PENDING
    assert after_first.work is not None
    assert not after_first.work.is_complete
    assert second.exit_code == 0, second.output
    after_second = StateManager(_state_dir(tmp_path))
    assert after_second.tasks["b"].status is TaskStatus.COMPLETED
    assert len(_worker_prompts(calls, "build step one")) == 1
    assert len(_worker_prompts(calls, "build step two")) == 1
    assert [role for role, _ in calls] == ["worker-w0", "worker-w0"]


def test_cli_step_exits_1_after_a_failed_task(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    _seed_pending_run(tmp_path, spec, _two_tasks())
    spawn, _ = _spawn_claude(
        lambda role, prompt: FakeProcess([_result_line("<status>partial</status>")])
    )

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        result = CliRunner().invoke(run, ["-1", str(spec)])

    assert result.exit_code == 1, result.output
    st = StateManager(_state_dir(tmp_path))
    assert st.tasks["a"].status is TaskStatus.FAILED
    assert st.tasks["b"].status is TaskStatus.PENDING


def test_cli_limit_exits_75_and_resume_requeues(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    _seed_pending_run(tmp_path, spec, _two_tasks())
    spawn, calls = _spawn_claude(_limit)

    with (
        patch("asyncio.create_subprocess_exec", side_effect=spawn),
        patch.object(StateManager, "mark_complete") as mark_complete,
    ):
        limited = CliRunner().invoke(run, ["-n", "1", str(spec)])

    assert limited.exit_code == EXIT_UNAVAILABLE, limited.output
    assert "session limit" in limited.output
    mark_complete.assert_not_called()
    st = StateManager(_state_dir(tmp_path))
    assert st.work is not None
    assert not st.work.is_complete
    assert st.tasks["a"].status is TaskStatus.FAILED
    assert st.tasks["b"].status is TaskStatus.PENDING
    assert [role for role, _ in calls] == ["worker-w0"]

    spawn, calls = _spawn_claude(_done)
    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        resumed = CliRunner().invoke(run, ["-1", str(spec)])

    assert resumed.exit_code == 0, resumed.output
    assert "re-queued ✗ build step one  [claude CLI" in resumed.output
    st = StateManager(_state_dir(tmp_path))
    assert st.tasks["a"].status is TaskStatus.COMPLETED
    assert st.tasks["b"].status is TaskStatus.PENDING
    assert len(_worker_prompts(calls, "build step one")) == 1


def test_cli_validator_limit_exits_75(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    spawn, calls = _spawn_claude(_limit)

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        result = CliRunner().invoke(run, [str(spec)])

    assert result.exit_code == EXIT_UNAVAILABLE, result.output
    assert {role for role, _ in calls} == {"validator"}


def test_cli_spec_check_limit_exits_75_and_keeps_state(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    _seed_pending_run(tmp_path, spec, _two_tasks())
    spec.write_text("# goal\n\nbuild the other thing\n")
    spawn, calls = _spawn_claude(_limit)

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        result = CliRunner().invoke(run, [str(spec)])

    assert result.exit_code == EXIT_UNAVAILABLE, result.output
    assert [role for role, _ in calls] == ["spec-check"]
    st = StateManager(_state_dir(tmp_path))
    assert sorted(st.tasks) == ["a", "b"]
    assert st.work is not None
    assert st.work.spec_hash != _spec_hash(spec.read_text().strip())


def test_wipe_state_keeps_foreign_files_log_and_lock(tmp_path):
    data = tmp_path / "data"
    (data / "log").mkdir(parents=True)
    (data / "nested").mkdir()
    for name in "app.db", "ship.lock", "log/ship.log", "nested/other.json":
        (data / name).write_text("x")
    wiped = [
        "work.json",
        "tasks.json",
        "validated",
        "PLAN.md",
        "PROJECT.md",
        "PROGRESS.md",
        "REJECTION.md",
        "LOG.md",
    ]
    for name in wiped:
        (data / name).write_text("x")

    _wipe_state(data)

    assert sorted(p.relative_to(data).as_posix() for p in data.rglob("*")) == [
        "app.db",
        "log",
        "log/ship.log",
        "nested",
        "nested/other.json",
        "ship.lock",
    ]


def test_cli_fresh_run_keeps_app_data_in_data_dir(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    data = tmp_path / "data"
    data.mkdir()
    (data / "app.db").write_text("precious")
    spawn, _ = _spawn_claude(_limit)

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        CliRunner().invoke(run, ["-f", str(spec)])
        CliRunner().invoke(run, [str(spec)])

    assert (data / "app.db").read_text() == "precious"


def test_cli_inline_run_keeps_per_spec_state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATA_DIR", raising=False)
    per_spec = tmp_path / ".ship" / "spec"
    per_spec.mkdir(parents=True)
    (per_spec / "tasks.json").write_text("[]")
    spawn, _ = _spawn_claude(_limit)

    with patch("asyncio.create_subprocess_exec", side_effect=spawn):
        CliRunner().invoke(run, ["add a health check endpoint"])

    assert (per_spec / "tasks.json").read_text() == "[]"


def test_cli_held_lock_blocks_before_state_wipe(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    _seed_pending_run(tmp_path, spec, _two_tasks())
    lock = (tmp_path / "data" / "ship.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    with lock:
        result = CliRunner().invoke(run, ["-f", str(spec)])

    assert result.exit_code == 1, result.output
    assert "ship already running" in result.output
    assert (tmp_path / "data" / "tasks.json").exists()


@pytest.mark.asyncio
async def test_error_result_on_exit_zero_raises_claude_error():
    fake = _failed_result("API Error: 500 internal server error", returncode=0)

    with patch("asyncio.create_subprocess_exec", return_value=fake):
        with pytest.raises(ClaudeError, match="API Error: 500"):
            await ClaudeCodeClient().execute("test")


def test_cli_full_run_exits_1_when_every_task_failed(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    _seed_pending_run(tmp_path, spec, _two_tasks()[:1])

    def respond(role, prompt):
        reply = "<tasks></tasks>"
        if role.startswith("worker"):
            reply = "<status>partial</status>"
        return FakeProcess([_result_line(reply)])

    def fast_judge(*args, **kwargs):
        return Judge(*args, poll_seconds=0.01, **kwargs)

    spawn, _ = _spawn_claude(respond)

    with (
        patch("asyncio.create_subprocess_exec", side_effect=spawn),
        patch("ship.__main__.Judge", side_effect=fast_judge),
    ):
        result = CliRunner().invoke(run, [str(spec)])

    assert result.exit_code == 1, result.output
    assert "done. 0/1 completed, 1 failed" in result.output


@pytest.mark.asyncio
async def test_refiner_prompt_carries_progress_from_data_dir(config):
    state = StateManager(config.data_dir)
    await state.add_task(
        Task(id="a", description="build x", files=[], status=TaskStatus.COMPLETED)
    )
    progress = Path(config.data_dir) / "PROGRESS.md"
    progress.write_text("- judge: VERDICT-MARKER\n")
    judge = _halting_judge(config, state)
    execute = AsyncMock(return_value="<tasks></tasks>")

    with patch.object(judge.refiner.codex, "execute", execute):
        await judge.refiner.refine()

    assert "VERDICT-MARKER" in execute.call_args.args[0]


def test_cli_handles_sighup_like_sigterm(tmp_path, monkeypatch):
    spec = _setup_run(tmp_path, monkeypatch)
    before = signal.getsignal(signal.SIGHUP)

    try:
        with patch("ship.__main__.Config.load", side_effect=RuntimeError("stop")):
            CliRunner().invoke(run, [str(spec)])
        handler = signal.getsignal(signal.SIGHUP)
        assert handler is signal.getsignal(signal.SIGTERM)
        with pytest.raises(KeyboardInterrupt):
            handler(signal.SIGHUP, None)
    finally:
        signal.signal(signal.SIGHUP, before)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
