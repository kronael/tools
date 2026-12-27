#!/usr/bin/env python3
"""Stop hook: nudge the diary when it is due, and keep an unattended session
on its open tasks.

SHIP_ROLE names the role of a ship child. A worker also gets the commit nudge,
which is what makes it commit; every other role judges, and the hook is silent.
"""

import glob
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from datetime import timedelta
from datetime import timezone

from lib.state import hook_event
from lib.state import locked_away_stamp
from lib.state import read_start
from lib.state import write_start

NUDGE_INTERVAL = 600
AWAY_AFTER = 900
AWAY_BLOCKS = 1

AWAY_NUDGE = (
    'The user is away {minutes} min. Open tasks:\n{tasks}\n'
    'Continue them per /fin. When only the user can unblock one, say once what '
    'you need and end the turn.'
)


def ship_role():
    return os.environ.get('SHIP_ROLE', '')


def git_run(cwd, *args, timeout=5):
    return subprocess.run(
        args, capture_output=True, text=True, timeout=timeout, cwd=cwd, check=False
    )


def git_dir(cwd):
    """Absolute git dir, or None outside a repo or on failure."""
    r = git_run(cwd, 'git', 'rev-parse', '--git-dir')
    if r.returncode != 0:
        return None
    gd = r.stdout.strip()
    if not os.path.isabs(gd):
        gd = os.path.join(cwd, gd)
    return gd


def git_path(cwd, name):
    gd = git_dir(cwd)
    if gd is None:
        return None
    return os.path.join(gd, name)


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


def write_stamp(path, text):
    try:
        with open(path, 'w') as f:
            f.write(text)
    except OSError:
        pass


def nudge_due(stamp, now):
    if stamp is None or not os.path.exists(stamp):
        return True
    return now.timestamp() - os.path.getmtime(stamp) >= NUDGE_INTERVAL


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


def commit_nudges(cwd, now):
    parts = []
    stamp = git_path(cwd, 'claude-commit-nudge')
    r = git_run(cwd, 'git', 'status', '--porcelain', '-uno')
    if stamp is not None and r.returncode != 0:
        parts.append(
            'git status failed — cannot tell whether the tree is dirty:\n'
            + (r.stderr.strip() or f'exit {r.returncode}')
        )
    elif r.returncode == 0 and r.stdout.strip() and nudge_due(stamp, now):
        diff = git_run(cwd, 'git', 'diff', '--stat')
        msg = 'Uncommitted changes detected.'
        if diff.stdout.strip():
            msg += '\n' + diff.stdout.strip()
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
        parts.append(msg)
        if stamp is not None:
            write_stamp(stamp, now.isoformat())
    return parts


def nudges(cwd, now):
    parts = commit_nudges(cwd, now) if ship_role().startswith('worker') else []

    # Diary freshness (missing today or stale > 1h) — only inside a git repo,
    # at most once per NUDGE_INTERVAL on its own stamp. The diary lives under
    # ~/.claude, keyed on the main tree (skills/diary).
    main = main_tree(cwd)
    if main is not None:
        stamp = git_path(cwd, 'claude-diary-nudge')
        path = diary_file(main, now)
        hhmm = now.strftime('%H:%M %Y-%m-%d')
        lines = []
        if not os.path.exists(path):
            lines.append(f'No diary entry for today (now {hhmm}). Run /diary.')
        elif now.timestamp() - os.path.getmtime(path) > 3600:
            lines.append(
                f'Diary not updated in over an hour (now {hhmm}). '
                'Run /diary deliberately if there is work to record.'
            )
        for level, period in rollups_due(os.path.dirname(path), now):
            lines.append(
                f'Diary {level} {period} has no rollup. Run /compact-memories diary {level} {period}.'
            )
        if lines and nudge_due(stamp, now):
            parts.append('\n'.join(lines))
            if stamp is not None:
                write_stamp(stamp, now.isoformat())
    return parts


def open_tasks(session_id):
    root = os.path.expanduser('~/.claude/tasks')
    paths = glob.glob(os.path.join(root, glob.escape(str(session_id)), '*.json'))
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


def main():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError):  # fmt: skip
        sys.exit(0)

    if not isinstance(data, dict) or os.environ.get('CLAUDE_EVAL'):
        sys.exit(0)
    if ship_role() and not ship_role().startswith('worker'):
        sys.exit(0)

    cwd = data.get('cwd', '.')
    now = datetime.now(tz=timezone.utc)
    parts = [] if data.get('stop_hook_active') else nudges(cwd, now)
    if hook_event(data) == 'Stop':
        away = add_away_block(data.get('session_id'), now)
        if away:
            parts.append(away)
    if parts:
        emit(parts, data)


if __name__ == '__main__':
    main()
