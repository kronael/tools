import fcntl
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from pathlib import Path
from threading import Barrier
from threading import BrokenBarrierError

import pytest
import stop
from stop import AWAY_AFTER
from stop import emit
from stop import project_slug
from stop import rollups_due

HOOK = Path.cwd() / 'stop.py'
UNSET = (
    'CLAUDE_EVAL',
    'SHIP_ROLE',
    'KRONAEL_HOOK_STATE',
    'CLAUDE_CODE_SESSION_ID',
    'CLAUDE_CODE_TASK_LIST_ID',
    'PI_CLAUDE_HOOKS',
)
ENV = {k: v for k, v in os.environ.items() if k not in UNSET}
WORKER = {'SHIP_ROLE': 'worker-w0'}
ENV.update(
    GIT_CONFIG_GLOBAL='/dev/null',
    GIT_AUTHOR_NAME='t',
    GIT_AUTHOR_EMAIL='t@t',
    GIT_COMMITTER_NAME='t',
    GIT_COMMITTER_EMAIL='t@t',
)


@pytest.fixture(autouse=True)
def home(tmp_path_factory, monkeypatch, kvs_env) -> Path:
    """HOME for the hook and for the tests, so ~/.claude never reaches the real one."""
    path = tmp_path_factory.mktemp('home')
    monkeypatch.setitem(ENV, 'HOME', str(path))
    for name, value in kvs_env.items():
        monkeypatch.setitem(ENV, name, value)
    return path


@pytest.fixture
def worker(monkeypatch) -> None:
    """The ship role that gets the commit nudge."""
    monkeypatch.setitem(ENV, 'SHIP_ROLE', WORKER['SHIP_ROLE'])


def kvs_cli(repo, *args):
    subprocess.run(['kvs', '-p', str(repo), *args], env=ENV, check=True, capture_output=True)


def let_interval_pass(repo, key, session='s1'):
    """An expired throttle key is an absent one: delete it."""
    kvs_cli(repo, '-s', session, 'del', key)


def tool_call(repo, session='s1', **extra):
    """post_tool_nudge.sh's argv, stdin and environment for one tool call of the session."""
    hooks = Path(ENV['HOME']) / '.claude' / 'hooks'
    if not hooks.is_symlink():
        hooks.parent.mkdir(exist_ok=True)
        hooks.symlink_to(Path.cwd())
    payload = {'cwd': str(repo), 'hook_event_name': 'PostToolUse', 'session_id': session, **extra}
    argv = [shutil.which('bash'), str(HOOK.with_name('post_tool_nudge.sh'))]
    return argv, json.dumps(payload), {**ENV, 'CLAUDE_CODE_SESSION_ID': session}


def post_tool(repo, session='s1', path=None, **extra):
    argv, payload, env = tool_call(repo, session, **extra)
    if path is not None:
        env = {**env, 'PATH': path}
    r = subprocess.run(
        argv, input=payload, capture_output=True, text=True, cwd=repo, env=env, check=True
    )
    if not r.stdout:
        return None
    return json.loads(r.stdout)


def run_at_once(argv, payload, repo, env, count=8):
    """The stdout of each of `count` processes that all hold their input before any ends."""
    running = [
        subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=repo, env=env
        )
        for _ in range(count)
    ]
    for process in running:
        process.stdin.write(payload)
        process.stdin.close()
    outputs = [process.stdout.read() for process in running]
    for process in running:
        process.wait()
    return outputs


def diary_path(home, tree):
    """~/.claude/projects/<slug of the main tree>/diary/YYYYMMDD.md."""
    slug = re.sub(r'[^A-Za-z0-9]', '-', str(Path(tree).resolve()))
    day = datetime.now(tz=timezone.utc).strftime('%Y%m%d')
    return home / '.claude' / 'projects' / slug / 'diary' / f'{day}.md'


def write_today_diary(home, tree):
    path = diary_path(home, tree)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('# today\n')
    return path


def listed_main(tree):
    """First entry of `git worktree list`: the tree the diary is keyed on.

    Git lists the git dir, not the checkout, for a submodule or a
    --separate-git-dir repo.
    """
    r = subprocess.run(
        ['git', 'worktree', 'list', '--porcelain'],
        cwd=tree,
        env=ENV,
        check=True,
        capture_output=True,
        text=True,
    )
    return r.stdout.split('\n', 1)[0].removeprefix('worktree ')


def git(repo, *args):
    subprocess.run(['git', *args], cwd=repo, env=ENV, check=True, capture_output=True)


def commit(repo, name, text, subject, age_hours=0):
    (repo / name).write_text(text)
    git(repo, 'add', name)
    when = (datetime.now(tz=timezone.utc) - timedelta(hours=age_hours)).isoformat()
    env = {**ENV, 'GIT_AUTHOR_DATE': when, 'GIT_COMMITTER_DATE': when}
    subprocess.run(
        ['git', 'commit', '-q', '-m', subject], cwd=repo, env=env, check=True, capture_output=True
    )


def make_repo(tmp_path, home):
    git(tmp_path, 'init', '-q')
    commit(tmp_path, 'a.txt', 'one\n', 'feat: first', age_hours=2)
    write_today_diary(home, tmp_path)
    return tmp_path


def run_hook(repo, env=None, **payload):
    payload = {'cwd': str(repo), 'hook_event_name': 'Stop', 'session_id': 's1', **payload}
    r = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=repo,
        env={**ENV, **(env or {})},
        check=False,
    )
    assert r.returncode == 0, r.stderr
    assert r.stderr == ''
    if not r.stdout:
        return None
    return json.loads(r.stdout)


def test_project_slug_replaces_every_non_alphanumeric() -> None:
    assert project_slug('/home/u/app/x') == '-home-u-app-x'
    assert project_slug('/home/u/my.app_2/.linked') == '-home-u-my-app-2--linked'
    assert project_slug('/home/U/App.x_1') == '-home-U-App-x-1'


def test_emit_keeps_stop_block(capsys) -> None:
    emit(['commit first'], {'hook_event': 'Stop'})

    output = json.loads(capsys.readouterr().out)
    assert output == {'decision': 'block', 'reason': 'commit first'}


def test_emit_post_tool_nudge_is_context(capsys) -> None:
    emit(['commit soon'], {'hook_event_name': 'PostToolUse'})

    output = json.loads(capsys.readouterr().out)
    assert 'decision' not in output
    assert output == {
        'hookSpecificOutput': {
            'hookEventName': 'PostToolUse',
            'additionalContext': 'commit soon',
        },
    }


@pytest.mark.usefixtures('worker')
def test_periodic_post_tool_nudge_is_context(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    output = post_tool(repo)

    assert 'decision' not in output
    assert output['hookSpecificOutput']['hookEventName'] == 'PostToolUse'
    assert 'Uncommitted changes' in output['hookSpecificOutput']['additionalContext']


def test_dirty_tree_is_silent_outside_a_ship_worker(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    assert run_hook(repo) is None


def test_dirty_tree_blocks_a_ship_worker(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    out = run_hook(repo, env=WORKER)

    assert out['decision'] == 'block'
    assert out['reason'].startswith('Uncommitted changes detected.\na.txt | 1 +')
    assert 'Run /commit.' in out['reason']
    assert 'systemMessage' not in out


@pytest.mark.usefixtures('worker')
def test_sessions_keep_their_own_commit_nudge(tmp_path, home) -> None:
    """Two sessions stop in one dirty repo -> each is blocked once, neither silences the other."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    assert 'Run /commit.' in run_hook(repo, session_id='a')['reason']
    assert 'Run /commit.' in run_hook(repo, session_id='b')['reason']
    assert run_hook(repo, session_id='a') is None
    assert run_hook(repo, session_id='b') is None


@pytest.mark.usefixtures('worker')
def test_commit_nudge_repeats_only_when_the_tree_changed(tmp_path, home) -> None:
    """A dirty tree is reported once -> silent while it stays as it is, also after the
    interval; a further edit is reported once the interval has passed, a staged one too."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    assert 'Run /commit.' in run_hook(repo)['reason']
    let_interval_pass(repo, 'stop-commit')
    assert run_hook(repo) is None

    (repo / 'a.txt').write_text('one\ntwo\nthree\n')
    assert run_hook(repo)['reason'].startswith('Uncommitted changes detected.\na.txt | 2 ++')
    (repo / 'a.txt').write_text('one\ntwo\nthree\nfour\n')
    assert run_hook(repo) is None
    let_interval_pass(repo, 'stop-commit')
    git(repo, 'add', 'a.txt')
    assert run_hook(repo)['reason'].startswith('Uncommitted changes detected.\na.txt | 3 +++')


@pytest.mark.usefixtures('worker')
def test_a_different_edit_with_the_same_stat_is_a_new_state(tmp_path, home) -> None:
    """A line is replaced and reported, then replaced with other text: same files, same
    diff stat -> reported again once the interval has passed."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('edit\n')
    assert 'Run /commit.' in run_hook(repo)['reason']
    let_interval_pass(repo, 'stop-commit')

    (repo / 'a.txt').write_text('next\n')

    assert run_hook(repo)['reason'].startswith('Uncommitted changes detected.\na.txt | 2 +-')


@pytest.mark.usefixtures('worker')
def test_the_same_edit_after_a_commit_is_a_new_state(tmp_path, home) -> None:
    """One line added and reported, committed, then one line added again -> reported again."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    assert 'Run /commit.' in run_hook(repo)['reason']
    commit(repo, 'a.txt', 'one\ntwo\n', 'feat: second')
    let_interval_pass(repo, 'stop-commit')

    (repo / 'a.txt').write_text('one\ntwo\nthree\n')

    assert 'Run /commit.' in run_hook(repo)['reason']


@pytest.mark.usefixtures('worker')
def test_parallel_stops_of_one_session_block_once(tmp_path, home) -> None:
    """Eight stops of one session at once in a dirty repo -> exactly one carries the block."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    payload = json.dumps({'cwd': str(repo), 'hook_event_name': 'Stop', 'session_id': 's1'})

    outputs = run_at_once([sys.executable, str(HOOK)], payload, repo, ENV)

    assert [bool(out) for out in outputs].count(True) == 1


@pytest.mark.usefixtures('worker')
def test_parallel_first_tool_calls_of_one_session_get_one_context(tmp_path, home) -> None:
    """Eight tool calls of one session at once, the first of its window, in a dirty repo ->
    exactly one carries the commit context."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    argv, payload, env = tool_call(repo)

    outputs = run_at_once(argv, payload, repo, env)

    assert [bool(out) for out in outputs].count(True) == 1


@pytest.mark.usefixtures('worker')
def test_periodic_check_takes_the_first_and_every_hundredth_call(tmp_path, home) -> None:
    """One session makes 100 tool calls in a dirty repo inside ten minutes -> calls 1 and 100
    carry the commit context; so do another session's first call and the session's first
    call once its ten minutes are over."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    assert [n for n in range(1, 101) if post_tool(repo, 'a')] == [1, 100]
    assert post_tool(repo, 'b') is not None
    assert post_tool(repo, 'a') is None
    kvs_cli(repo, '-s', 'a', 'del', 'stop-calls')
    assert post_tool(repo, 'a') is not None


@pytest.mark.usefixtures('worker')
def test_tool_call_inside_a_subagent_gets_no_nudge(tmp_path, home) -> None:
    """The periodic check is due and the repo is dirty: a subagent's tool call (agent_id set)
    -> silent, the parent session's next tool call -> the nudge."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    assert run_hook(repo, hook_event_name='PostToolUse', agent_id='a1', agent_type='w') is None
    out = run_hook(repo, hook_event_name='PostToolUse')
    assert 'Uncommitted changes' in out['hookSpecificOutput']['additionalContext']


@pytest.mark.usefixtures('worker')
def test_stop_defers_the_commit_nudge_while_a_background_agent_runs(tmp_path, home) -> None:
    """The session stops with a dirty tree and a stale diary while its background subagent
    runs -> the diary nudge alone; a periodic check of the session meanwhile -> the commit
    context; the stop after the agent finished -> the commit nudge."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    stale = datetime.now(tz=timezone.utc).timestamp() - 7200
    os.utime(diary_path(home, repo), (stale, stale))
    agent = {'id': 't1', 'type': 'subagent', 'status': 'running', 'agent_type': 'w'}

    waiting = run_hook(repo, background_tasks=[agent])['reason']
    assert waiting.startswith('Diary not updated in over an hour')
    assert 'Uncommitted changes' not in waiting
    meanwhile = run_hook(repo, hook_event_name='PostToolUse')
    assert meanwhile['hookSpecificOutput']['additionalContext'].startswith('Uncommitted changes')
    assert 'Run /commit.' in run_hook(repo, background_tasks=[])['reason']


@pytest.mark.usefixtures('worker')
def test_periodic_context_leaves_the_stop_block_and_skips_what_a_stop_reported(
    tmp_path, home
) -> None:
    """A periodic check reports a dirty tree as context -> the next stop still blocks on it,
    and the periodic check after that block is silent."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    assert run_hook(repo, hook_event_name='PostToolUse') is not None
    assert run_hook(repo)['decision'] == 'block'
    assert run_hook(repo, hook_event_name='PostToolUse') is None


@pytest.mark.usefixtures('worker')
def test_a_background_shell_does_not_defer_the_commit_nudge(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    shell = {'id': 't1', 'type': 'shell', 'status': 'running', 'command': 'make test'}

    assert 'Run /commit.' in run_hook(repo, background_tasks=[shell])['reason']


@pytest.mark.usefixtures('worker')
def test_without_kvs_every_stop_nudges_and_says_why(tmp_path, home, monkeypatch) -> None:
    """kvs neither on PATH nor installed -> each stop in a dirty repo blocks and names kvs,
    and the periodic check stays silent."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    bare = tmp_path / 'bin'
    bare.mkdir()
    for tool in 'git', 'cat', 'timeout':
        (bare / tool).symlink_to(shutil.which(tool))
    monkeypatch.setitem(ENV, 'PATH', str(bare))

    for _ in range(2):
        reason = run_hook(repo)['reason']
        assert reason.startswith('Uncommitted changes detected.')
        assert 'kvs is missing or failing' in reason.splitlines()[-1]
    assert post_tool(repo) is None


@pytest.mark.usefixtures('worker')
def test_with_a_failing_kvs_every_stop_nudges_and_says_why(tmp_path, home, monkeypatch) -> None:
    """kvs cannot create its database -> each stop in a dirty repo blocks and names kvs."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    (tmp_path / 'file').write_text('')
    monkeypatch.setitem(ENV, 'KVS_DIR', str(tmp_path / 'file' / 'kvs'))

    for _ in range(2):
        reason = run_hook(repo)['reason']
        assert reason.startswith('Uncommitted changes detected.')
        assert 'kvs is missing or failing' in reason.splitlines()[-1]


@pytest.mark.usefixtures('worker')
def test_a_stuck_kvs_costs_one_timeout_and_is_named(tmp_path) -> None:
    """Another process holds kvs's database lock while a session stops in a dirty repo with
    no diary entry -> both nudges and the kvs line arrive within one kvs timeout, not one
    per kvs call."""
    git(tmp_path, 'init', '-q')
    commit(tmp_path, 'a.txt', 'one\n', 'feat: first')
    (tmp_path / 'a.txt').write_text('one\ntwo\n')
    kvs_cli(tmp_path, 'set', 'made', '1')

    with open(Path(ENV['KVS_DIR']) / 'kvs.db.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        start = time.monotonic()
        reason = run_hook(tmp_path)['reason']
        waited = time.monotonic() - start

    assert 'Run /commit.' in reason
    assert 'Run /diary.' in reason
    assert 'kvs is missing or failing' in reason.splitlines()[-1]
    assert waited < 3


@pytest.mark.usefixtures('worker')
def test_a_failed_seen_write_is_named(tmp_path, home) -> None:
    """kvs answers reads and the throttle write but fails the write of the reported state ->
    the nudge carries the kvs line."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    kvs_cli(repo, 'set', 'made', '1')
    with sqlite3.connect(Path(ENV['KVS_DIR']) / 'kvs.db') as db:
        db.execute(
            "CREATE TRIGGER fail_seen BEFORE INSERT ON kv WHEN new.key LIKE '%-seen' "
            "BEGIN SELECT raise(FAIL, 'write failed'); END"
        )

    reason = run_hook(repo)['reason']

    assert reason.startswith('Uncommitted changes detected.')
    assert 'kvs is missing or failing' in reason.splitlines()[-1]


@pytest.mark.usefixtures('worker')
def test_a_payload_without_a_session_uses_the_environments(tmp_path, home) -> None:
    """Two sessions whose payloads carry no session_id stop in one dirty repo, each with
    its CLAUDE_CODE_SESSION_ID -> each is blocked."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    for session in 'a', 'b':
        out = run_hook(repo, env={'CLAUDE_CODE_SESSION_ID': session}, session_id=None)
        assert 'Run /commit.' in out['reason']


def test_broken_git_status_blocks_instead_of_reading_clean(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    (repo / '.git' / 'index').write_text('corrupt')

    out = run_hook(repo, env=WORKER)

    assert out['decision'] == 'block'
    assert out['reason'].startswith('git status failed')
    assert 'fatal:' in out['reason']
    assert 'systemMessage' not in out


def test_ship_judging_role_is_silent(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    diary = diary_path(home, repo)
    stale = (datetime.now(tz=timezone.utc) - timedelta(hours=2)).timestamp()
    os.utime(diary, (stale, stale))

    assert run_hook(repo, env={'SHIP_ROLE': 'planner'}) is None


def test_outside_a_git_repo_is_silent(tmp_path) -> None:
    assert run_hook(tmp_path) is None


def test_clean_repo_with_a_fresh_diary_is_silent(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    assert run_hook(repo) is None
    assert run_hook(repo, hook_event_name='PostToolUse') is None


def last_week_days():
    """The seven YYYYMMDD of the last completed ISO week, and its label."""
    today = datetime.now(tz=timezone.utc).date()
    monday = today - timedelta(days=today.weekday() + 7)
    return [(monday + timedelta(days=i)).strftime('%Y%m%d') for i in range(7)], monday.strftime(
        '%G-W%V'
    )


def test_week_rollup_nudged_until_the_week_file_exists(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    days, week = last_week_days()
    diary = diary_path(home, repo).parent
    (diary / f'{days[2]}.md').write_text('---\nsummary: wed\n---\n')

    out = run_hook(repo)

    assert (
        out['reason']
        == f'Diary week {week} has no rollup. Run /compact-memories diary week {week}.'
    )
    (diary / f'{week}.md').write_text('---\nsummary: week\n---\n')
    let_interval_pass(repo, 'stop-rollup')
    out = run_hook(repo)
    assert out is None or 'diary week' not in out['reason']


def test_month_rollup_nudged_from_a_week_file_of_last_month(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    diary = diary_path(home, repo).parent
    first = datetime.now(tz=timezone.utc).date().replace(day=1)
    last_month = first - timedelta(days=1)
    mid = last_month.replace(day=15)
    week_of_mid = mid.strftime('%G-W%V')
    assert datetime.fromisocalendar(mid.isocalendar()[0], mid.isocalendar()[1], 1).strftime(
        '%Y-%m'
    ) == last_month.strftime('%Y-%m')
    (diary / f'{week_of_mid}.md').write_text('---\nsummary: week\n---\n')

    out = run_hook(repo)

    final_monday = last_month - timedelta(days=last_month.weekday())
    if datetime.now(tz=timezone.utc).date() < final_monday + timedelta(days=7):
        assert out is None
        return

    assert (
        out['reason']
        == f'Diary month {last_month:%Y-%m} has no rollup. Run /compact-memories diary month {last_month:%Y-%m}.'
    )
    (diary / f'{last_month:%Y-%m}.md').write_text('---\nsummary: month\n---\n')
    let_interval_pass(repo, 'stop-rollup')
    assert run_hook(repo) is None


def test_day_files_outside_automatic_periods_nudge_nothing(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    diary = diary_path(home, repo).parent
    days, _ = last_week_days()
    before = (
        datetime.strptime(days[0], '%Y%m%d').replace(tzinfo=timezone.utc) - timedelta(days=70)
    ).strftime('%Y%m%d')
    (diary / f'{before}.md').write_text('---\nsummary: older\n---\n')
    (diary / '20260101-report.md').write_text('companion\n')

    assert run_hook(repo) is None


@pytest.mark.parametrize(
    ('date', 'files', 'expected'),
    [
        ('2026-11-01', ['2026-W40', '2026-W41', '2026-W42', '2026-W43'], []),
        (
            '2026-11-02',
            ['2026-W40', '2026-W41', '2026-W42', '2026-W43', '20261030'],
            [('week', '2026-W44')],
        ),
        ('2026-11-02', ['2026-W44', '20261030'], [('month', '2026-10')]),
        ('2026-11-02', ['2026-W44', '20261008'], [('week', '2026-W41')]),
        ('2026-11-02', ['20261008', '20261030'], [('week', '2026-W41'), ('week', '2026-W44')]),
        ('2026-11-02', ['20261101'], [('week', '2026-W44')]),
        ('2021-01-04', ['20210101'], [('week', '2020-W53')]),
        ('2021-01-04', ['20210101', '2020-W53'], [('month', '2020-12')]),
        ('2026-11-02', ['20261030-report', '2026-W44-notes'], []),
    ],
)
def test_month_requires_complete_monday_owned_weeks(tmp_path, date, files, expected):
    for name in files:
        (tmp_path / f'{name}.md').touch()
    assert (
        rollups_due(tmp_path, datetime.fromisoformat(date).replace(tzinfo=timezone.utc)) == expected
    )


def test_missing_diary_warns_without_writing_a_file(tmp_path, home) -> None:
    git(tmp_path, 'init', '-q')
    commit(tmp_path, 'a.txt', 'one\n', 'feat: first')

    out = run_hook(tmp_path)

    assert 'Run /diary.' in out['reason']
    assert not diary_path(home, tmp_path).parent.exists()
    assert not (tmp_path / '.diary').exists()


def test_stale_diary_warns_without_touching_the_file(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    diary = diary_path(home, repo)
    stale = (datetime.now(tz=timezone.utc) - timedelta(hours=2)).timestamp()
    os.utime(diary, (stale, stale))
    before = diary.read_text()

    out = run_hook(repo)

    assert 'Diary not updated in over an hour' in out['reason']
    assert diary.read_text() == before


def test_diary_nudge_repeats_only_for_a_newer_entry_after_the_interval(tmp_path, home) -> None:
    """A stale entry is reported once -> silent at later stops, also after the interval;
    an entry written since and stale again is reported once the interval has passed."""
    repo = make_repo(tmp_path, home)
    diary = diary_path(home, repo)
    now = datetime.now(tz=timezone.utc).timestamp()
    os.utime(diary, (now - 7200, now - 7200))

    assert 'Diary not updated' in run_hook(repo)['reason']
    assert run_hook(repo) is None
    assert run_hook(repo, hook_event_name='PostToolUse') is None
    let_interval_pass(repo, 'stop-diary')
    assert run_hook(repo) is None

    os.utime(diary, (now - 5400, now - 5400))
    assert 'Diary not updated' in run_hook(repo)['reason']
    os.utime(diary, (now - 4000, now - 4000))
    assert run_hook(repo) is None
    let_interval_pass(repo, 'stop-diary')
    assert 'Diary not updated' in run_hook(repo)['reason']


def test_diary_in_the_repo_does_not_count(tmp_path) -> None:
    git(tmp_path, 'init', '-q')
    commit(tmp_path, 'a.txt', 'one\n', 'feat: first')
    (tmp_path / '.diary').mkdir()
    (tmp_path / datetime.now(tz=timezone.utc).strftime('.diary/%Y%m%d.md')).write_text('# today\n')

    out = run_hook(tmp_path)

    assert out['reason'].startswith('No diary entry for today')


def test_main_tree_diary_silences_linked_worktree(tmp_path, home) -> None:
    git(tmp_path, 'init', '-q')
    commit(tmp_path, 'a.txt', 'one\n', 'feat: first')
    linked = tmp_path / '.linked'
    git(tmp_path, 'worktree', 'add', '-q', '--detach', str(linked))
    write_today_diary(home, tmp_path)

    assert run_hook(linked) is None


def test_linked_worktree_shares_the_sessions_diary_nudge(tmp_path) -> None:
    """One session stops in the main tree, then in a linked worktree, with no diary entry ->
    one diary block: both trees are one project."""
    git(tmp_path, 'init', '-q')
    commit(tmp_path, 'a.txt', 'one\n', 'feat: first')
    linked = tmp_path / '.linked'
    git(tmp_path, 'worktree', 'add', '-q', '--detach', str(linked))

    assert 'Run /diary.' in run_hook(tmp_path)['reason']
    assert run_hook(linked) is None


def test_each_session_is_asked_for_a_missing_rollup(tmp_path, home) -> None:
    """Two sessions stop while last week has no rollup -> each is asked once to write it."""
    repo = make_repo(tmp_path, home)
    days, week = last_week_days()
    (diary_path(home, repo).parent / f'{days[2]}.md').write_text('---\nsummary: wed\n---\n')

    assert f'/compact-memories diary week {week}' in run_hook(repo, session_id='a')['reason']
    assert f'/compact-memories diary week {week}' in run_hook(repo, session_id='b')['reason']
    assert run_hook(repo, session_id='a') is None


def test_diary_keyed_on_a_linked_worktree_does_not_count(tmp_path, home) -> None:
    git(tmp_path, 'init', '-q')
    commit(tmp_path, 'a.txt', 'one\n', 'feat: first')
    linked = tmp_path / '.linked'
    git(tmp_path, 'worktree', 'add', '-q', '--detach', str(linked))
    write_today_diary(home, linked)

    out = run_hook(linked)

    assert out['decision'] == 'block'
    assert out['reason'].startswith('No diary entry for today')
    assert 'Run /diary.' in out['reason']


def make_submodule(tmp_path):
    origin = tmp_path / 'origin'
    origin.mkdir()
    git(origin, 'init', '-q')
    commit(origin, 'a.txt', 'one\n', 'feat: first')
    super_repo = tmp_path / 'super'
    super_repo.mkdir()
    git(super_repo, 'init', '-q')
    git(
        super_repo, '-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', str(origin), 'sub'
    )
    return super_repo / 'sub'


def test_diary_in_submodule_is_keyed_on_the_listed_main_tree(tmp_path, home) -> None:
    sub = make_submodule(tmp_path)
    write_today_diary(home, listed_main(sub))

    assert run_hook(sub) is None


def test_diary_in_separate_git_dir_repo_is_keyed_on_the_listed_main_tree(tmp_path, home) -> None:
    work = tmp_path / 'work'
    work.mkdir()
    git(tmp_path, 'init', '-q', '--separate-git-dir', str(tmp_path / 'gitdir'), str(work))
    commit(work, 'a.txt', 'one\n', 'feat: first')
    write_today_diary(home, listed_main(work))

    assert run_hook(work) is None


def test_diary_in_submodule_main_tree_silences_its_linked_worktree(tmp_path, home) -> None:
    sub = make_submodule(tmp_path)
    linked = tmp_path / '.linked'
    git(sub, 'worktree', 'add', '-q', '--detach', str(linked))
    write_today_diary(home, listed_main(sub))

    assert run_hook(linked) is None


def send_prompt(repo, prompt='fix the parser', session_id='s1'):
    payload = {'prompt': prompt, 'session_id': session_id, 'hook_event_name': 'UserPromptSubmit'}
    subprocess.run(
        [sys.executable, str(HOOK.with_name('prompt_nudge.py'))],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=repo,
        env=ENV,
        check=True,
    )


def write_tasks(home, *statuses, session_id='s1'):
    root = home / '.claude' / 'tasks' / session_id
    root.mkdir(parents=True, exist_ok=True)
    for n, status in enumerate(statuses, 1):
        task = {'id': str(n), 'subject': f'task {n}', 'status': status}
        (root / f'{n}.json').write_text(json.dumps(task))


def is_away_block(out):
    return out['decision'] == 'block' and out['reason'].startswith('The user is away ')


def age_prompt(home, seconds, session_id='s1'):
    stamp = home / '.claude' / 'state' / f'away-{session_id}'
    prompted, blocks = stamp.read_text().split()
    stamp.write_text(f'{float(prompted) - seconds} {blocks}')


def test_away_block_waits_for_the_idle_time(tmp_path, home) -> None:
    write_tasks(home, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER - 60)
    assert run_hook(tmp_path) is None

    age_prompt(home, 60)

    assert is_away_block(run_hook(tmp_path))


def test_away_blocks_once_per_prompt_while_the_stop_hook_is_active(tmp_path, home) -> None:
    write_tasks(home, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)

    assert is_away_block(run_hook(tmp_path, stop_hook_active=True))
    assert run_hook(tmp_path, stop_hook_active=True) is None
    assert run_hook(tmp_path) is None


def test_concurrent_stops_share_the_one_block(tmp_path, home, monkeypatch) -> None:
    write_tasks(home, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.delenv('KRONAEL_HOOK_STATE', raising=False)
    barrier = Barrier(2, timeout=1)
    open_tasks = stop.open_tasks

    def concurrent_tasks(session_id):
        with suppress(BrokenBarrierError):
            barrier.wait()
        return open_tasks(session_id)

    monkeypatch.setattr(stop, 'open_tasks', concurrent_tasks)
    now = datetime.now(timezone.utc)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(stop.add_away_block, ['s1'] * 2, [now] * 2))
    assert sum(map(bool, results)) == 1


def test_prompt_resets_the_away_blocks(tmp_path, home) -> None:
    write_tasks(home, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)
    run_hook(tmp_path)

    send_prompt(tmp_path, 'fix the stop hook')
    assert run_hook(tmp_path) is None
    age_prompt(home, AWAY_AFTER)

    assert is_away_block(run_hook(tmp_path))
    assert run_hook(tmp_path) is None


@pytest.mark.parametrize(
    'prompt',
    [
        '<task-notification>\n<task-id>x1</task-id>\n</task-notification>',
        '<agent-message from="a1">\ndone\n</agent-message>',
        '<cross-session-message from="uds:/s">\nhi\n</cross-session-message>',
        'Another Claude session sent a message:\nhi',
        'This session is being continued from a previous conversation that ran out of context.',
    ],
)
def test_a_turn_nobody_typed_does_not_reset_the_away_blocks(tmp_path, home, prompt) -> None:
    write_tasks(home, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)
    assert is_away_block(run_hook(tmp_path))

    send_prompt(tmp_path, prompt)

    assert run_hook(tmp_path) is None


def test_away_block_is_per_session_and_needs_a_prompt(tmp_path, home) -> None:
    write_tasks(home, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)

    assert run_hook(tmp_path, session_id='s2') is None


def test_away_block_never_fires_on_post_tool_use(tmp_path, home) -> None:
    write_tasks(home, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)

    assert run_hook(tmp_path, hook_event_name='PostToolUse') is None


def test_unwritable_stamp_never_blocks(tmp_path, home) -> None:
    write_tasks(home, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)
    (home / '.claude' / 'state' / 'away-s1').chmod(0o400)

    assert run_hook(tmp_path) is None


def test_away_block_joins_the_commit_nudge(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    write_tasks(home, 'pending')
    send_prompt(repo)
    age_prompt(home, AWAY_AFTER)
    (repo / 'a.txt').write_text('one\ntwo\n')

    out = run_hook(repo, env=WORKER)

    assert out['reason'].startswith('Uncommitted changes detected.')
    assert '\nThe user is away 15 min. Open tasks:\n- task 1\n' in out['reason']


def test_away_block_needs_a_task_dir(tmp_path, home) -> None:
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)

    assert run_hook(tmp_path) is None


def test_non_object_task_does_not_hide_pending_task(tmp_path, home) -> None:
    write_tasks(home, 'pending')
    (home / '.claude' / 'tasks' / 's1' / '0.json').write_text('null')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)
    assert is_away_block(run_hook(tmp_path))


def test_completed_tasks_never_block_nor_spend_the_cap(tmp_path, home) -> None:
    write_tasks(home, 'completed', 'completed')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)
    assert run_hook(tmp_path) is None
    assert run_hook(tmp_path) is None
    assert run_hook(tmp_path) is None

    write_tasks(home, 'completed', 'pending')

    assert is_away_block(run_hook(tmp_path))
    assert run_hook(tmp_path) is None


def test_away_block_names_the_open_tasks_and_the_away_time(tmp_path, home) -> None:
    write_tasks(home, 'completed', 'in_progress', *['completed'] * 7, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, 42 * 60)

    reason = run_hook(tmp_path)['reason']

    assert reason.startswith('The user is away 42 min. Open tasks:\n- task 2\n- task 10\n')
    assert 'per /fin' in reason


def kvs_shim(tmp_path, body):
    """A PATH whose kvs runs the shell body in place of the real store."""
    shim = tmp_path / 'shim'
    shim.mkdir()
    (shim / 'kvs').write_text(f'#!/bin/sh\n{body}\n')
    (shim / 'kvs').chmod(0o755)
    return f'{shim}{os.pathsep}{ENV["PATH"]}'


@pytest.mark.usefixtures('worker')
def test_a_diff_that_is_not_utf8_still_blocks(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_bytes(b'caf\xe9\n')

    assert 'Run /commit.' in run_hook(repo)['reason']


@pytest.mark.usefixtures('worker')
def test_forced_git_color_keeps_the_patch_out_of_the_nudge(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    color = {
        'GIT_CONFIG_COUNT': '1',
        'GIT_CONFIG_KEY_0': 'color.ui',
        'GIT_CONFIG_VALUE_0': 'always',
    }

    reason = run_hook(repo, env=color)['reason']

    assert 'a.txt' in reason
    assert '@@' not in reason
    assert '\x1b' not in reason


@pytest.mark.usefixtures('worker')
def test_a_restaged_file_before_the_first_commit_is_a_new_state(tmp_path, home) -> None:
    """No commit yet, new.txt staged, blocked once; new.txt restaged with other contents ->
    blocked again."""
    git(tmp_path, 'init', '-q')
    write_today_diary(home, tmp_path)
    (tmp_path / 'new.txt').write_text('v1\n')
    git(tmp_path, 'add', 'new.txt')
    assert 'Run /commit.' in run_hook(tmp_path)['reason']
    let_interval_pass(tmp_path, 'stop-commit')

    (tmp_path / 'new.txt').write_text('v2\n')
    git(tmp_path, 'add', 'new.txt')

    assert 'Run /commit.' in run_hook(tmp_path)['reason']


@pytest.mark.usefixtures('worker')
def test_a_staged_change_under_an_unchanged_file_is_a_new_state(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('v1\n')
    git(repo, 'add', 'a.txt')
    (repo / 'a.txt').write_text('v0\n')
    assert 'Run /commit.' in run_hook(repo)['reason']
    let_interval_pass(repo, 'stop-commit')

    (repo / 'a.txt').write_text('v2\n')
    git(repo, 'add', 'a.txt')
    (repo / 'a.txt').write_text('v0\n')

    assert 'Run /commit.' in run_hook(repo)['reason']


@pytest.mark.usefixtures('worker')
def test_worktrees_with_the_same_edit_each_get_the_commit_nudge(tmp_path, home) -> None:
    (tmp_path / 'main').mkdir()
    repo = make_repo(tmp_path / 'main', home)
    worktree = tmp_path / 'wt'
    git(repo, 'worktree', 'add', '-q', '--detach', str(worktree))
    for tree in repo, worktree:
        (tree / 'a.txt').write_text('one\ntwo\n')
    assert 'Run /commit.' in run_hook(repo)['reason']
    let_interval_pass(repo, 'stop-commit')

    assert 'Run /commit.' in run_hook(worktree)['reason']


def test_tool_call_names_its_session_to_kvs(tmp_path, home) -> None:
    """An older kvs does not read CLAUDE_CODE_SESSION_ID -> the hook passes -s itself."""
    (tmp_path / 'repo').mkdir()
    repo = make_repo(tmp_path / 'repo', home)
    log = tmp_path / 'kvs.log'
    path = kvs_shim(tmp_path, f'echo "$@" >> {log}; exit 2')

    post_tool(repo, 'a', path=path)

    assert log.read_text().splitlines()[0].startswith('-s a incr stop-calls')


def test_a_count_kvs_garbles_runs_no_check(tmp_path, home) -> None:
    (tmp_path / 'repo').mkdir()
    repo = make_repo(tmp_path / 'repo', home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    path = kvs_shim(tmp_path, 'echo garbage')

    assert [post_tool(repo, path=path) for _ in range(3)] == [None, None, None]


@pytest.mark.usefixtures('worker')
def test_kvs_output_that_is_not_utf8_still_blocks(tmp_path, home) -> None:
    (tmp_path / 'repo').mkdir()
    repo = make_repo(tmp_path / 'repo', home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    path = kvs_shim(tmp_path, "printf '\\377'")

    assert 'Run /commit.' in run_hook(repo, env={'PATH': path})['reason']


@pytest.mark.usefixtures('worker')
def test_a_subagent_tool_call_leaves_the_parents_first_check(tmp_path, home) -> None:
    """The subagent's call shares the parent's session -> not counted; the parent's first
    call carries the commit context."""
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    assert post_tool(repo, agent_id='a1', agent_type='w') is None
    out = post_tool(repo)
    assert 'Uncommitted changes' in out['hookSpecificOutput']['additionalContext']


def test_a_kvs_that_ignores_sigterm_holds_the_tool_call_two_seconds_at_most(tmp_path, home) -> None:
    (tmp_path / 'repo').mkdir()
    repo = make_repo(tmp_path / 'repo', home)
    path = kvs_shim(tmp_path, "trap '' TERM; exec sleep 10")
    started = time.monotonic()

    assert post_tool(repo, path=path) is None
    assert time.monotonic() - started < 4


@pytest.mark.usefixtures('worker')
def test_a_task_file_holding_null_keeps_the_commit_nudge(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    write_tasks(home, 'pending')
    (home / '.claude' / 'tasks' / 's1' / '2.json').write_text('null')
    send_prompt(repo)
    age_prompt(home, AWAY_AFTER)
    (repo / 'a.txt').write_text('one\ntwo\n')

    out = run_hook(repo)

    assert out['reason'].startswith('Uncommitted changes detected.')
    assert '- task 1\n' in out['reason']


def test_a_named_task_list_is_the_one_the_away_check_reads(tmp_path, home) -> None:
    """CLAUDE_CODE_TASK_LIST_ID names a done list; the session's own dir holds an old
    pending task -> no away block."""
    write_tasks(home, 'pending')
    write_tasks(home, 'completed', session_id='shared')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)

    assert run_hook(tmp_path, env={'CLAUDE_CODE_TASK_LIST_ID': 'shared'}) is None

    write_tasks(home, 'completed', 'pending', session_id='shared')

    out = run_hook(tmp_path, env={'CLAUDE_CODE_TASK_LIST_ID': 'shared'})
    assert is_away_block(out)
    assert '- task 2\n' in out['reason']


@pytest.mark.parametrize(
    ('payload', 'env'),
    [({'harness': 'codex'}, {}), ({'harness': 'agy'}, {}), ({}, {'PI_CLAUDE_HOOKS': '1'})],
)
def test_another_harness_never_continues_a_claude_task_list(tmp_path, home, payload, env) -> None:
    write_tasks(home, 'pending', session_id='shared')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)
    env = {'CLAUDE_CODE_TASK_LIST_ID': 'shared', **env}

    assert run_hook(tmp_path, env=env, **payload) is None

    assert is_away_block(run_hook(tmp_path, env={'CLAUDE_CODE_TASK_LIST_ID': 'shared'}))


@pytest.mark.usefixtures('worker')
def test_diff_relative_from_a_subdirectory_keeps_a_sibling_edit_a_new_state(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    git(repo, 'config', 'diff.relative', 'true')
    (repo / 'sub').mkdir()
    (repo / 'a.txt').write_text('one\ntwo\n')
    assert 'Run /commit.' in run_hook(repo, cwd=str(repo / 'sub'))['reason']
    let_interval_pass(repo, 'stop-commit')

    (repo / 'a.txt').write_text('one\nthree\n')

    assert 'Run /commit.' in run_hook(repo, cwd=str(repo / 'sub'))['reason']


@pytest.mark.usefixtures('worker')
def test_agent_id_only_inside_the_tool_input_still_counts(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    out = post_tool(repo, tool_input={'agent_id': 'x'})

    assert 'Uncommitted changes' in out['hookSpecificOutput']['additionalContext']


@pytest.mark.usefixtures('worker')
def test_a_spaced_agent_id_key_is_still_a_subagent(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    argv, _, env = tool_call(repo)
    payload = f'{{"cwd": "{repo}", "hook_event_name": "PostToolUse", "agent_id" : "c1"}}'
    child = subprocess.run(
        argv, input=payload, capture_output=True, text=True, cwd=repo, env=env, check=True
    )

    assert child.stdout == ''
    out = post_tool(repo)
    assert 'Uncommitted changes' in out['hookSpecificOutput']['additionalContext']


@pytest.mark.usefixtures('worker')
def test_an_external_diff_driver_leaves_a_second_edit_a_new_state(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    git(repo, 'config', 'diff.external', 'false')
    (repo / 'a.txt').write_text('one\ntwo\n')
    assert 'Run /commit.' in run_hook(repo)['reason']
    let_interval_pass(repo, 'stop-commit')

    (repo / 'a.txt').write_text('one\nthree\n')

    assert 'Run /commit.' in run_hook(repo)['reason']


@pytest.mark.usefixtures('worker')
@pytest.mark.parametrize('textconv', ['false', 'true'])
def test_a_textconv_driver_leaves_a_second_edit_a_new_state(tmp_path, home, textconv) -> None:
    repo = make_repo(tmp_path, home)
    (repo / '.git' / 'info' / 'attributes').write_text('a.txt diff=demo\n')
    git(repo, 'config', 'diff.demo.textconv', textconv)
    (repo / 'a.txt').write_text('one\ntwo\n')
    assert 'Run /commit.' in run_hook(repo)['reason']
    let_interval_pass(repo, 'stop-commit')

    (repo / 'a.txt').write_text('one\nthree\n')

    assert 'Run /commit.' in run_hook(repo)['reason']
