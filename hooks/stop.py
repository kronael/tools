#!/usr/bin/env python3
"""Stop hook: nudge commit and diary when either is due.

Silent in a ship child that judges rather than builds: SHIP_ROLE set to
anything but a worker. Workers keep the nudges; the commit nudge is what
makes them commit.
"""

import json
import os
import re
import subprocess
import sys
from datetime import UTC
from datetime import datetime
from datetime import timedelta

NUDGE_INTERVAL = 600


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


def hook_event(data):
    env_event = os.environ.get('KRONAEL_HOOK_EVENT')
    if env_event:
        return env_event
    for key in 'hook_event', 'hook_event_name', 'hookEventName':
        value = data.get(key)
        if isinstance(value, str) and value:
            return value
    return ''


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


def nudges(cwd, now):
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


def is_ship_judge():
    role = os.environ.get('SHIP_ROLE', '')
    return bool(role) and not role.startswith('worker')


def main():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError):  # fmt: skip
        sys.exit(0)

    if not isinstance(data, dict) or os.environ.get('CLAUDE_EVAL'):
        sys.exit(0)
    if is_ship_judge():
        sys.exit(0)

    cwd = data.get('cwd', '.')
    now = datetime.now(tz=UTC)
    parts = [] if data.get('stop_hook_active') else nudges(cwd, now)
    if parts:
        emit(parts, data)


if __name__ == '__main__':
    main()
