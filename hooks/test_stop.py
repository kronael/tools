import json
import os
import re
import subprocess
import sys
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
from stop import NUDGE_INTERVAL
from stop import emit
from stop import project_slug
from stop import rollups_due

HOOK = Path.cwd() / 'stop.py'
UNSET = ('CLAUDE_EVAL', 'SHIP_ROLE', 'KRONAEL_HOOK_STATE')
ENV = {k: v for k, v in os.environ.items() if k not in UNSET}
ENV.update(
    GIT_CONFIG_GLOBAL='/dev/null',
    GIT_AUTHOR_NAME='t',
    GIT_AUTHOR_EMAIL='t@t',
    GIT_COMMITTER_NAME='t',
    GIT_COMMITTER_EMAIL='t@t',
)


@pytest.fixture(autouse=True)
def home(tmp_path_factory, monkeypatch) -> Path:
    """HOME for the hook and for the tests, so ~/.claude never reaches the real one."""
    path = tmp_path_factory.mktemp('home')
    monkeypatch.setitem(ENV, 'HOME', str(path))
    return path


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


def test_periodic_post_tool_nudge_is_context(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    (repo / '.git' / 'post_tool_nudge').write_text('0 0\n')
    (home / '.claude' / 'hooks').symlink_to(Path.cwd())
    payload = {'cwd': str(repo), 'hook_event_name': 'PostToolUse', 'session_id': 's1'}

    r = subprocess.run(
        ['bash', str(HOOK.with_name('post_tool_nudge.sh'))],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=repo,
        env=ENV,
        check=True,
    )

    output = json.loads(r.stdout)
    assert 'decision' not in output
    assert output['hookSpecificOutput']['hookEventName'] == 'PostToolUse'
    assert 'Uncommitted changes' in output['hookSpecificOutput']['additionalContext']


def test_dirty_tree_blocks(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    out = run_hook(repo)

    assert out['decision'] == 'block'
    assert out['reason'].startswith('Uncommitted changes detected.\na.txt | 1 +')
    assert 'Run /commit.' in out['reason']
    assert 'systemMessage' not in out


def test_broken_git_status_blocks_instead_of_reading_clean(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')
    (repo / '.git' / 'index').write_text('corrupt')

    out = run_hook(repo)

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


def test_ship_worker_keeps_nudges(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    (repo / 'a.txt').write_text('one\ntwo\n')

    out = run_hook(repo, env={'SHIP_ROLE': 'worker-w0'})

    assert 'Run /commit.' in out['reason']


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
    os.remove(repo / '.git' / 'claude-diary-nudge')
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
    os.remove(repo / '.git' / 'claude-diary-nudge')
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


def test_diary_nudge_repeats_only_after_the_interval(tmp_path, home) -> None:
    repo = make_repo(tmp_path, home)
    diary = diary_path(home, repo)
    stale = (datetime.now(tz=timezone.utc) - timedelta(hours=2)).timestamp()
    os.utime(diary, (stale, stale))

    assert 'Diary not updated' in run_hook(repo)['reason']
    assert run_hook(repo) is None
    assert run_hook(repo, hook_event_name='PostToolUse') is None

    stamp = repo / '.git' / 'claude-diary-nudge'
    old = datetime.now(tz=timezone.utc).timestamp() - NUDGE_INTERVAL
    os.utime(stamp, (old, old))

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


def test_away_blocks_twice_per_prompt_while_the_stop_hook_is_active(tmp_path, home) -> None:
    write_tasks(home, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)

    assert is_away_block(run_hook(tmp_path))
    assert is_away_block(run_hook(tmp_path, stop_hook_active=True))
    assert run_hook(tmp_path, stop_hook_active=True) is None
    assert run_hook(tmp_path) is None


def test_concurrent_stops_share_the_last_block(tmp_path, home, monkeypatch) -> None:
    write_tasks(home, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, AWAY_AFTER)
    assert is_away_block(run_hook(tmp_path))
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
    run_hook(tmp_path)

    send_prompt(tmp_path, 'fix the stop hook')
    assert run_hook(tmp_path) is None
    age_prompt(home, AWAY_AFTER)

    assert is_away_block(run_hook(tmp_path))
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

    assert is_away_block(run_hook(tmp_path))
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

    out = run_hook(repo)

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
    assert is_away_block(run_hook(tmp_path))
    assert run_hook(tmp_path) is None


def test_away_block_names_the_open_tasks_and_the_away_time(tmp_path, home) -> None:
    write_tasks(home, 'completed', 'in_progress', *['completed'] * 7, 'pending')
    send_prompt(tmp_path)
    age_prompt(home, 42 * 60)

    reason = run_hook(tmp_path)['reason']

    assert reason.startswith('The user is away 42 min. Open tasks:\n- task 2\n- task 10\n')
    assert 'per /fin' in reason
