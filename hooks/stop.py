#!/usr/bin/env python3
"""Stop hook: nudge the diary when it is due, and keep an unattended session
on its open tasks.

SHIP_ROLE names the role of a ship child. A worker also gets the commit nudge,
which is what makes it commit; every other role judges, and the hook is silent.
Silent inside a subagent, whose commits and diary belong to its parent, and
about the tree while a background agent of the worker still writes to it.
"""

import glob
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from datetime import timedelta
from datetime import timezone

from lib import kvs
from lib.state import hook_event
from lib.state import locked_away_stamp
from lib.state import read_start
from lib.state import write_start

NUDGE_INTERVAL = 600
RECORD_TTL = 86400
AGENT_TASKS = ('subagent', 'workflow', 'teammate')
AWAY_AFTER = 900
AWAY_BLOCKS = 1

KVS_UNUSABLE = (
    'kvs is missing or failing, so nothing remembers this nudge and it repeats at every stop. '
    'Install or repair it: kvs/README.md in the kronael tools repo.'
)
AWAY_NUDGE = (
    'The user is away {minutes} min. Open tasks:\n{tasks}\n'
    'Continue them per /fin. When only the user can unblock one, say once what '
    'you need and end the turn.'
)


def ship_role():
    return os.environ.get('SHIP_ROLE', '')


def git_run(cwd, *args, timeout=5):
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        errors='replace',
        timeout=timeout,
        cwd=cwd,
        check=False,
    )


def main_tree(cwd):
    """The main worktree: first entry of `git worktree list`, or None outside a repo."""
    r = git_run(cwd, 'git', 'worktree', 'list', '--porcelain', '-z')
    if r.returncode != 0:
        return None
    return r.stdout.split('\0', 1)[0].removeprefix('worktree ')


def project_slug(path):
    """Claude Code's project directory name: every non-alphanumeric becomes '-'."""
    return re.sub(r'[^A-Za-z0-9]', '-', path)


def diary_dir(main):
    """~/.claude/projects/<slug>/diary, keyed on the main tree."""
    return os.path.join(os.path.expanduser('~/.claude/projects'), project_slug(main), 'diary')


def diary_file(main, now):
    return os.path.join(diary_dir(main), now.strftime('%Y%m%d') + '.md')


def rollups_due(diary, now):
    """(level, period) of each last completed period with a source file and no rollup."""
    try:
        names = set(os.listdir(diary))
    except OSError:
        return []
    due = []
    monday = (now - timedelta(days=now.weekday() + 7)).date()
    week = monday.strftime('%G-W%V')
    days = {(monday + timedelta(days=i)).strftime('%Y%m%d') + '.md' for i in range(7)}
    if f'{week}.md' not in names and days & names:
        due.append(('week', week))
    last = now.date().replace(day=1) - timedelta(days=1)
    month = last.strftime('%Y-%m')
    if f'{month}.md' not in names:
        first = last.replace(day=1)
        current = first + timedelta(days=(-first.weekday()) % 7)
        missing = False
        sources = False
        while current <= last:
            period = current.strftime('%G-W%V')
            week_file = f'{period}.md'
            days = {(current + timedelta(days=i)).strftime('%Y%m%d') + '.md' for i in range(7)}
            sources |= week_file in names
            if days & names and week_file not in names:
                missing = True
                item = ('week', period)
                if current + timedelta(days=7) <= now.date() and item not in due:
                    due.append(item)
            current += timedelta(days=7)
        due.sort(key=lambda item: item[1])
        if current <= now.date() and sources and not missing:
            due.append(('month', month))
    return due


class Nudge:
    """A nudge's kvs key, its text and the state it reports; an unchanged state is not
    reported again."""

    def __init__(self, key, text, state):
        self.key = key
        self.text = text
        self.state = state

    def digest(self):
        return hashlib.sha256(self.state.encode()).hexdigest()


def is_seen(store, nudge):
    """True when a Stop of the store's session has reported the nudge's state."""
    return store.get(f'{nudge.key}-seen') == nudge.digest()


def claim(store, nudge):
    """True when no Stop of the store's session has reported the nudge's state, for one
    caller per NUDGE_INTERVAL. The state is remembered for RECORD_TTL. A failed kvs
    remembers nothing and every caller gets True."""
    if is_seen(store, nudge):
        return False
    written = store.set(nudge.key, 1, NUDGE_INTERVAL, if_old='')
    if written:
        store.set(f'{nudge.key}-seen', nudge.digest(), RECORD_TTL)
    return written is not False


def emit(parts, data):
    reason = '\n'.join(parts)
    if hook_event(data) == 'PostToolUse':
        print(
            json.dumps(
                {
                    'hookSpecificOutput': {
                        'hookEventName': 'PostToolUse',
                        'additionalContext': reason,
                    },
                }
            )
        )
        return
    print(json.dumps({'decision': 'block', 'reason': reason}))


def commit_nudge(cwd):
    r = git_run(cwd, 'git', 'status', '--porcelain', '-uno')
    if r.returncode != 0:
        failure = 'git status failed — cannot tell whether the tree is dirty:\n' + (
            r.stderr.strip() or f'exit {r.returncode}'
        )
        return Nudge('stop-commit', failure, failure)
    if not r.stdout.strip():
        return None
    diff = ['git', 'diff', '--no-color', '--no-relative', '--no-ext-diff', '--no-textconv']
    stat = git_run(cwd, *diff, '--stat', 'HEAD').stdout.strip()
    staged = git_run(cwd, *diff, '--cached')
    unstaged = git_run(cwd, *diff)
    for patch in staged, unstaged:
        if patch.returncode != 0:
            failure = 'git diff failed — cannot tell what changed:\n' + (
                patch.stderr.strip() or f'exit {patch.returncode}'
            )
            return Nudge('stop-commit', failure, failure + r.stdout)
    top = git_run(cwd, 'git', 'rev-parse', '--show-toplevel')
    msg = 'Uncommitted changes detected.'
    if stat:
        msg += '\n' + stat
    msg += (
        '\nCommit your work — but split it into coherent chunks: one '
        'commit per logical change, related files together, '
        'unrelated work in separate commits. Not one mega-commit, not '
        'premature fragments. Run /commit.\n'
        'Rules: "type(scope): Message" (scope optional), subject <= 72 chars '
        '(overflow -> second '
        '-m body); NEVER add -A, -a, --amend, Co-Authored-By, '
        '--no-verify; rework history (squash, rebase) only via /squash.'
    )
    return Nudge('stop-commit', msg, top.stdout + r.stdout + staged.stdout + unstaged.stdout)


def diary_nudge(path, now):
    hhmm = now.strftime('%H:%M %Y-%m-%d')
    if not os.path.exists(path):
        return Nudge(
            'stop-diary', f'No diary entry for today (now {hhmm}). Run /diary.', f'missing {path}'
        )
    written = os.path.getmtime(path)
    if now.timestamp() - written <= 3600:
        return None
    return Nudge(
        'stop-diary',
        f'Diary not updated in over an hour (now {hhmm}). '
        'Run /diary deliberately if there is work to record.',
        f'stale {written}',
    )


def rollup_nudge(diary, now):
    lines = [
        f'Diary {level} {period} has no rollup. Run /compact-memories diary {level} {period}.'
        for level, period in rollups_due(diary, now)
    ]
    if not lines:
        return None
    return Nudge('stop-rollup', '\n'.join(lines), '\n'.join(lines))


def has_agents_in_flight(data):
    """True when the Stop payload lists a background task of the session that edits files."""
    tasks = data.get('background_tasks') or []
    return any(task.get('type') in AGENT_TASKS for task in tasks)


def nudges(cwd, now, agents_in_flight):
    main = main_tree(cwd)
    if main is None:
        return []
    path = diary_file(main, now)
    commit = None
    if ship_role().startswith('worker') and not agents_in_flight:
        commit = commit_nudge(cwd)
    found = [commit, diary_nudge(path, now), rollup_nudge(os.path.dirname(path), now)]
    return [nudge for nudge in found if nudge is not None]


def open_tasks(session_id):
    root = os.path.expanduser('~/.claude/tasks')
    task_list = os.environ.get('CLAUDE_CODE_TASK_LIST_ID') or str(session_id)
    paths = glob.glob(os.path.join(root, glob.escape(task_list), '*.json'))
    subjects = []
    for path in sorted(paths, key=lambda p: (len(p), p)):
        try:
            with open(path) as f:
                task = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(task, dict) and task.get('status') in ('pending', 'in_progress'):
            subjects.append(task.get('subject', ''))
    return subjects


def add_away_block(session_id, now):
    """The reason for one more block of an away user's session, or None.

    None too when the count cannot be stored, so the cap always holds.
    """
    with locked_away_stamp(session_id) as path:
        if path is None:
            return None
        prompted, blocks = read_start(path)
        if prompted is None or now.timestamp() - prompted < AWAY_AFTER or blocks >= AWAY_BLOCKS:
            return None
        tasks = open_tasks(session_id)
        if not tasks or not write_start(path, prompted, blocks + 1):
            return None
    minutes = int((now.timestamp() - prompted) // 60)
    return AWAY_NUDGE.format(minutes=minutes, tasks='\n'.join(f'- {t}' for t in tasks))


def is_claude_code(data):
    """False for a session of another harness, whose bridge marks its payload or environment."""
    return not data.get('harness') and 'PI_CLAUDE_HOOKS' not in os.environ


def main():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError):  # fmt: skip
        sys.exit(0)

    if not isinstance(data, dict) or os.environ.get('CLAUDE_EVAL'):
        sys.exit(0)
    if ship_role() and not ship_role().startswith('worker'):
        sys.exit(0)

    if data.get('agent_id'):
        sys.exit(0)
    cwd = data.get('cwd', '.')
    store = kvs.Store(cwd, data.get('session_id'))
    now = datetime.now(tz=timezone.utc)
    parts = []
    if not data.get('stop_hook_active'):
        found = nudges(cwd, now, has_agents_in_flight(data))
        if hook_event(data) == 'PostToolUse':
            parts = [nudge.text for nudge in found if not is_seen(store, nudge)]
        else:
            parts = [nudge.text for nudge in found if claim(store, nudge)]
        if parts and store.failed:
            parts.append(KVS_UNUSABLE)
    if hook_event(data) == 'Stop' and is_claude_code(data):
        away = add_away_block(data.get('session_id'), now)
        if away:
            parts.append(away)
    if parts:
        emit(parts, data)


if __name__ == '__main__':
    main()
