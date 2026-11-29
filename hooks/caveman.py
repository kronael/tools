#!/usr/bin/env python3
import json
import os
import re
import secrets
import sys

from lib.state import session_state

TOOL = 'SendUserMessage'
CAP_WORDS = 100
CAP_CHARS = 800
SLACK = 1.2
COLUMNS = 80
LIFT = 3
OVERRIDE = 'override'
FENCE = re.compile(r'^[ \t]*((`|~)\2{2,})(?!\2)[\s\S]*?^[ \t]*\1\2*[ \t]*$', re.MULTILINE)
LINK = re.compile(r'\[([^\]]*)\]\([^)]*\)')
CELL_SPLIT = re.compile(r'(?<!\\)\|')
TABLE_RULE = re.compile(r'^[\s|:-]+$')
MARKUP = re.compile(r'\*\*|`')
KEY_LINES = re.compile(rf'(?:{OVERRIDE} [0-9a-f]{{8}}(?:\n+|$))*')


def caveman_selected(home):
    try:
        with open(os.path.join(home, '.claude', 'settings.json')) as f:
            return json.load(f).get('outputStyle') == 'caveman'
    except (OSError, ValueError, AttributeError):
        return False


def measure(message):
    text = LINK.sub(r'\1', FENCE.sub('', message)).strip()
    return len(text.split()), len(text)


def table_widths(message):
    """The drawn width of each pipe table: widest cell per column plus borders."""
    tables, rows = [], []
    text = LINK.sub(r'\1', FENCE.sub('', message)).strip()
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


def caps(lift):
    return round(CAP_WORDS * SLACK * lift), round(CAP_CHARS * SLACK * lift)


def faults(message):
    """Each broken limit of a message with the cut that fixes it."""
    words, chars = measure(message)
    word_cap, char_cap = caps(1)
    wide = max(table_widths(message), default=0)
    found = []
    if words > word_cap or chars > char_cap:
        found.append(
            f'{words} words and {chars} chars, over {word_cap} words and {char_cap} chars: '
            'answer only the question asked, and name what you cut in one "Later:" line'
        )
    if wide > COLUMNS:
        found.append(
            f'a table {wide} columns wide, over {COLUMNS}: '
            'write one bullet per row, "- **term** — explanation"'
        )
    return found


def last_reply(transcript_path):
    reply = None
    try:
        with open(transcript_path, errors='replace') as f:
            for line in f:
                if '"assistant"' not in line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                is_model_reply = record.get('type') == 'assistant' and not (
                    record.get('isSidechain') or record.get('isApiErrorMessage')
                )
                if not is_model_reply:
                    continue
                for block in record.get('message', {}).get('content') or []:
                    if block.get('type') == 'text' and block.get('text', '').strip():
                        reply = block['text']
    except (OSError, TypeError):
        return None
    return reply


def feedback(transcript_path):
    reply = last_reply(transcript_path)
    found = faults(reply) if reply else []
    if not found:
        return None
    return (
        'caveman: your last reply broke the budget. In this reply, fix: ' + '; '.join(found) + '.'
    )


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


def reason(size, cap, key, lift, fix='Shorten it.'):
    allow = f'up to {caps(lift)[0]} words' if lift else 'any length'
    return (
        f'Not sent: {size}, limit {cap}. {fix} Only if the user asked for a longer '
        f'reply, resend with the first line "{OVERRIDE} {key}" to allow {allow} once. '
        'Rules: ~/.claude/skills/caveman/SKILL.md'
    )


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
    passed = None
    if pending and head == f'{OVERRIDE} {pending}':
        message = body.lstrip('\n')
        message = message[KEY_LINES.match(message).end() :]
        passed = {
            'hookSpecificOutput': {
                'hookEventName': 'PreToolUse',
                'updatedInput': {**tool_input, 'message': message},
            }
        }
    else:
        lift = 1
    if not lift:
        return passed
    words, chars = measure(message)
    word_cap, char_cap = caps(lift)
    wide = max(table_widths(message), default=0) if lift == 1 else 0
    if words <= word_cap and chars <= char_cap and wide <= COLUMNS:
        return passed
    next_lift = 0 if passed else LIFT
    key = issue_key(stamp, next_lift)
    if not key:
        return passed
    fix = 'Shorten it.'
    if words > word_cap:
        size, cap = f'{words} words', word_cap
    elif chars > char_cap:
        size, cap = f'{chars} chars', char_cap
    else:
        size, cap = f'a table {wide} columns wide', COLUMNS
        fix = 'Write one bullet per row, "- **term** — explanation".'
    return {
        'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'permissionDecision': 'deny',
            'permissionDecisionReason': reason(size, cap, key, next_lift, fix),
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
