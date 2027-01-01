#!/usr/bin/env python3
import json
import os
import re
import secrets
import sys

from lib.state import session_state

TOOL = 'SendUserMessage'
SCREENS = {'mobile': (50, 6), 'terminal': (120, 16)}
DEFAULT_SCREEN = 'terminal'
SLACK = 1.2
COLUMNS = 80
LIFT = 3
OVERRIDE = 'override with'
FENCE = re.compile(r'^[ \t]*((`|~)\2{2,})(?!\2)[\s\S]*?^[ \t]*\1\2*[ \t]*$', re.MULTILINE)
LINK = re.compile(r'\[([^\]]*)\]\([^)]*\)')
CELL_SPLIT = re.compile(r'(?<!\\)\|')
TABLE_RULE = re.compile(r'^[\s|:-]+$')
MARKUP = re.compile(r'\*\*|`')
KEY_LINES = re.compile(rf'(?:{OVERRIDE} [0-9a-f]{{8}}(?:\n+|$))*')


def screen():
    name = os.environ.get('CAVEMAN_SCREEN', DEFAULT_SCREEN)
    return name if name in SCREENS else DEFAULT_SCREEN


def caveman_selected(home):
    try:
        with open(os.path.join(home, '.claude', 'settings.json')) as f:
            return json.load(f).get('outputStyle') == 'caveman'
    except (OSError, ValueError, AttributeError):
        return False


def prose(message):
    return LINK.sub(r'\1', FENCE.sub('', message))


def measure(message):
    return len(prose(message).split())


def count_lines(message):
    return sum(1 for line in prose(message).split('\n') if line.strip())


def table_widths(message):
    tables, rows = [], []
    text = prose(message).strip()
    for line in [*text.split('\n'), '']:
        row = line.strip()
        if row.startswith('|'):
            if not TABLE_RULE.match(row):
                cells = CELL_SPLIT.split(row.strip('|'))
                rows.append([len(MARKUP.sub('', cell).strip()) for cell in cells])
            continue
        if rows:
            columns = max(len(r) for r in rows)
            widest = [max((r[i] for r in rows if i < len(r)), default=0) for i in range(columns)]
            tables.append(sum(widest) + 3 * columns + 1)
            rows = []
    return tables


def fault(message, lift=1, cap=SCREENS[DEFAULT_SCREEN]):
    cap_words, cap_lines = cap
    words = measure(message)
    word_cap = round(cap_words * SLACK * lift)
    if words > word_cap:
        return f'{words} words, limit {word_cap}'
    lines = count_lines(message)
    if lines > cap_lines * lift:
        return f'{lines} lines, limit {cap_lines * lift}'
    wide = max(table_widths(message), default=0) if lift == 1 else 0
    if wide > COLUMNS:
        return f'table {wide} columns wide, limit {COLUMNS}'
    return None


def take_key(stamp):
    try:
        with open(stamp) as f:
            lift, _, key = f.read().partition(' ')
        os.remove(stamp)
        return key, int(lift)
    except (OSError, ValueError):
        return None, 1


def issue_key(stamp, lift):
    key = secrets.token_hex(4)
    try:
        with open(stamp, 'w') as f:
            f.write(f'{lift} {key}')
    except OSError:
        return None
    return key


def check(data, home):
    if data.get('tool_name') != TOOL or not caveman_selected(home):
        return None
    tool_input = data.get('tool_input')
    message = tool_input.get('message') if isinstance(tool_input, dict) else None
    if not isinstance(message, str):
        return None
    stamp = session_state('caveman-key', data.get('session_id'))
    if stamp is None:
        return None
    pending, lift = take_key(stamp)
    head, _, body = message.partition('\n')
    lifted = bool(pending) and head == f'{OVERRIDE} {pending}'
    passed = None
    if head.startswith(f'{OVERRIDE} ') and body.strip():
        message = body.lstrip('\n')
        message = message[KEY_LINES.match(message).end() :]
        passed = {
            'hookSpecificOutput': {
                'hookEventName': 'PreToolUse',
                'updatedInput': {**tool_input, 'message': message},
            }
        }
    if not lifted:
        lift = 1
    if not lift:
        return passed
    found = fault(message, lift, SCREENS[screen()])
    if not found:
        return passed
    key = issue_key(stamp, 0 if lifted else LIFT)
    if not key:
        return passed
    return {
        'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'permissionDecision': 'deny',
            'permissionDecisionReason': f'{found}. Cut it, or {OVERRIDE} {key}',
        }
    }


def main():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError):
        return
    if not isinstance(data, dict):
        return
    out = check(data, os.path.expanduser('~'))
    if out:
        print(json.dumps(out))


if __name__ == '__main__':
    main()
