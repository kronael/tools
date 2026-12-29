#!/usr/bin/env python3
import json
import os
import re
import sys
import time

from caveman import DEFAULT_SCREEN
from caveman import SCREENS
from caveman import caveman_selected
from caveman import screen
from lib.state import hook_event
from lib.state import locked_away_stamp
from lib.state import session_state
from lib.state import write_start

SOLVE_NUDGE = (
    'New task (first prompt this session): run /solve before acting — it '
    'reads the diary and routes to the right skill. Skip only '
    'if this prompt is a direct continuation of work already in context.'
)

IDLE_MINUTES = 30

IDLE_NUDGE = (
    'New task? This prompt follows an idle gap: run /solve before acting '
    'unless it continues the work already in context.'
)

SUBAGENT_NUDGE = (
    'New task (subagent brief): run /solve before acting — it routes the '
    'brief to the skill that owns it.'
)

CAVEMAN_NUDGE = 'caveman skill: follow it; load it if absent.'


def caveman_nudge():
    name = screen()
    if name == DEFAULT_SCREEN:
        return CAVEMAN_NUDGE
    words, lines = SCREENS[name]
    return f'{CAVEMAN_NUDGE} Screen: {name}, ≤{words} words and ≤{lines} lines.'


UNTYPED_PREFIXES = (
    '<task-notification>',
    '<agent-message',
    '<cross-session-message',
    'Another Claude session sent a message',
)

HARNESS_AGENTS = frozenset({'Explore', 'Plan', 'claude-code-guide', 'statusline-setup'})

RESUMED_SESSION = re.compile(r'\s*This session is being continued from a previous conversation')

SKILL_KEYWORDS = {
    'browse': '/browse',
    'bugs': '/bugs',
    'ceo': '/eval',
    'commit': '/commit',
    'cont': '/continue',
    'continue': '/continue',
    'cto': '/eval',
    'diagram': '/diagrams',
    'diary': '/diary',
    'dispatch': '/dispatch',
    'eval': '/eval',
    'fin': '/fin',
    'flowchart': '/diagrams',
    'grill': '/grill-me',
    'humanize': '/humanize',
    'improve': '/improve',
    'learn': '/learn',
    'merge': '/merge',
    'microcopy': '/writing',
    'novice': '/eval',
    'pentest': '/eval',
    'readme': '/readme',
    'recall': '/recall-memories',
    'refine': '/refine',
    'release': '/release',
    'review': '/review',
    'roi': '/eval',
    'scavenge': '/wisdom',
    'ship': '/ship',
    'spec': '/specs',
    'specs': '/specs',
    'tooltip': '/writing',
    'tweet': '/tweet',
    'usability': '/eval',
    'ui': '/ui',
    'ux': '/ui',
    'visual': '/visual',
    'walkthrough': '/eval',
    'wisdom': '/wisdom',
    'writing': '/writing',
}

MODEL_COMMAND_PATTERN = (
    r'^\s*[/@](?:astra|sol|helium|neon|carbon|luna|terra|haiku|sonnet|opus|fable)(?![\w/.-])'
)

MODEL_PATTERNS = [
    (MODEL_COMMAND_PATTERN, '/dispatch'),
    # A bare model name routes, but not inside a path. Sol needs its /command
    # because "SOL" is a coin.
    (r'(?<![\w/.-])(?:astra|luna|terra|haiku|sonnet|opus|fable)(?![\w/.-])', '/dispatch'),
]

CODE_REVIEW = re.compile(
    r'\b(?:code|pr|diff|commit|branch)\s+review\b'
    r'|\breview\s+(?:\w+\s+){0,3}(?:code|pr|diff|commit|branch)\b'
)

# `eval` owns a judgement of an interface, `ui` its design.
JUDGED_INTERFACE = re.compile(
    r'\bu[ix]\s+(?:\w+\s+)?'
    r'(?:audit|eval|evaluation|pentest|review|usability|walkthrough)\b'
    r'|\b(?:audit|eval|evaluate|evaluation|pentest|review|usability|walkthrough)'
    r'\s+(?:\w+\s+){0,2}u[ix]\b'
)


def exact_match(word, keywords):
    word = word.lower()
    if word in keywords:
        return keywords[word]
    if word.endswith('s') and word[:-1] in keywords:
        return keywords[word[:-1]]
    if word + 's' in keywords:
        return keywords[word + 's']
    return None


META_PATTERNS = [
    r'\bhook\b',
    r'\bagent\b.*\b(check|fix|issue)',
    r'\b(check|fix|debug)\b.*(hook|agent|nudge|settings)',
    r'invoke.*agent',
]


def route_with_trigger(prompt):
    """The route a prompt names and the text that named it, or (None, None)."""
    lower = prompt.lower()
    command = re.match(r'\s*[/@]([a-z0-9][a-z0-9-]*)(?![\w/.-])', lower)
    if command:
        name = command.group(1)
        said = command.group(0).strip()
        if name in {'codex', 'claude', 'agy'}:
            return f'/{name}', said
        if name in SKILL_KEYWORDS:
            return SKILL_KEYWORDS[name], said
        if not re.match(MODEL_COMMAND_PATTERN, lower):
            return None, None
    for pattern, route in [
        (r'\bdispatch\b', '/dispatch'),
        (r'\bsecond\s+opinion\b', '/dispatch'),
        *MODEL_PATTERNS,
    ]:
        found = re.search(pattern, lower)
        if found:
            return route, found.group(0).strip()
    provider = re.search(r'\b(?:ask|use|run|invoke)\s+(codex|claude|agy|antigravity)\b', lower)
    if provider:
        name = provider.group(1)
        return ('/agy' if name == 'antigravity' else f'/{name}'), provider.group(0)
    code_review = CODE_REVIEW.search(lower)
    if code_review:
        return '/review', code_review.group(0)
    judged = JUDGED_INTERFACE.search(lower)
    if judged:
        return '/eval', judged.group(0)
    words = re.findall(r'\b[a-zA-Z]{2,}\b', prompt)
    for word in words:
        matched = exact_match(word, SKILL_KEYWORDS)
        if matched:
            return matched, word
    return None, None


def first_prompt_of_session(session_id):
    """True the first time a session submits a prompt, recording a marker so
    later prompts stay silent. False when the marker exists or cannot be
    written, so an unwritable state dir never turns the nudge into per-prompt
    spam."""
    marker = session_state('solve-nudge', session_id)
    if marker is None or os.path.exists(marker):
        return False
    try:
        open(marker, 'w').close()
    except OSError:
        return False
    return True


def minutes_since_prompt(session_id):
    """Minutes since this session's previous prompt, stamping this one so the
    next call measures from it. None before the first prompt or when the
    state dir is unusable, so an unwritable dir never nudges every prompt."""
    marker = session_state('solve-nudge', session_id)
    if marker is None:
        return None
    try:
        previous = os.stat(marker).st_mtime
        os.utime(marker, None)
    except OSError:
        return None
    return (time.time() - previous) / 60


def reset_away_blocks(session_id):
    """Stamp the user's prompt time, which stop.py measures absence from."""
    with locked_away_stamp(session_id, create=True) as path:
        if path is not None:
            write_start(path, time.time(), 0)


def is_routed(prompt, matched):
    return bool(matched or prompt.lstrip().startswith('/') or RESUMED_SESSION.match(prompt))


def emit(event, text):
    print(
        json.dumps(
            {
                'hookSpecificOutput': {
                    'hookEventName': event,
                    'additionalContext': text,
                },
            }
        )
    )


def main():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError):
        sys.exit(0)

    if not isinstance(data, dict):
        sys.exit(0)

    if hook_event(data) == 'SubagentStart':
        if data.get('agent_type') not in HARNESS_AGENTS:
            emit('SubagentStart', SUBAGENT_NUDGE)
        sys.exit(0)

    prompt = data.get('prompt') or ''
    if not isinstance(prompt, str):
        sys.exit(0)

    session_id = data.get('session_id')
    if not (prompt.lstrip().startswith(UNTYPED_PREFIXES) or RESUMED_SESSION.match(prompt)):
        reset_away_blocks(session_id)

    if data.get('harness'):
        caveman = os.path.isfile(os.path.expanduser('~/.claude/output-styles/caveman.md'))
    else:
        caveman = caveman_selected(os.path.expanduser('~'))

    if any(re.search(p, prompt, re.IGNORECASE) for p in META_PATTERNS):
        if caveman:
            emit('UserPromptSubmit', caveman_nudge())
        sys.exit(0)

    parts = []
    matched, trigger = route_with_trigger(prompt)

    if prompt.strip():
        if first_prompt_of_session(session_id):
            if not re.search(r'/solve\b', prompt):
                parts.append(SOLVE_NUDGE)
        else:
            idle = minutes_since_prompt(session_id)
            if idle is not None and idle >= IDLE_MINUTES and not is_routed(prompt, matched):
                parts.append(IDLE_NUDGE)

    if matched:
        parts.append(f'info: Invoke {matched} (the prompt says "{trigger}").')

    if caveman:
        parts.append(caveman_nudge())

    if parts:
        emit('UserPromptSubmit', '\n\n'.join(parts))

    sys.exit(0)


if __name__ == '__main__':
    main()
