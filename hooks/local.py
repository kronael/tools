#!/usr/bin/env python3
import contextlib
import json
import os
import sys

from lib.state import hook_event
from lib.state import session_state


def output(event, text):
    return {
        'hookSpecificOutput': {
            'hookEventName': event,
            'additionalContext': text,
        },
    }


def main():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError):
        sys.exit(0)

    if not isinstance(data, dict):
        sys.exit(0)

    prompt = data.get('prompt') or ''
    if not isinstance(prompt, str):
        sys.exit(0)

    event = hook_event(data)
    session_id = data.get('session_id') or 'default'
    cwd = data.get('cwd') or '.'

    state_file = session_state('local', session_id)

    parts = []
    first_prompt = state_file is None or not os.path.isfile(state_file)
    after_compaction = event == 'SessionStart' and data.get('source') == 'compact'

    if first_prompt or after_compaction:
        for path in [
            os.path.expanduser('~/.claude/LOCAL.md'),
            os.path.join(cwd, 'LOCAL.md'),
        ]:
            if os.path.isfile(path):
                try:
                    with open(path) as f:
                        content = f.read().strip()
                    if content:
                        parts.append(content)
                except OSError:
                    pass

        if first_prompt and state_file is not None:
            with contextlib.suppress(OSError):
                open(state_file, 'w').close()

    if parts:
        event = 'SessionStart' if after_compaction else 'UserPromptSubmit'
        print(json.dumps(output(event, '\n\n'.join(parts))))

    sys.exit(0)


if __name__ == '__main__':
    main()
