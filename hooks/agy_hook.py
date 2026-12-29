#!/usr/bin/env python3
"""Antigravity CLI hook adapter for the Kronael Claude hook scripts."""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from codex_hook import TARGETS
from lib.state import session_state

PROC = '/proc'
AGY_SETTINGS = '~/.gemini/antigravity-cli/settings.json'
SKIPPING_MODES = {'always-proceed', 'proceed-in-sandbox'}
TOOL_MAP = {
    **dict.fromkeys(('write_file', 'write_to_file'), 'Write'),
    **dict.fromkeys(('edit_file', 'replace_file_content', 'multi_replace_file_content'), 'Edit'),
    **dict.fromkeys(('sed_file', 'notebook_edit'), 'Edit'),
    **dict.fromkeys(('read_file', 'view_file'), 'Read'),
    'run_command': 'Bash',
}
TIMEOUT = 10
CHECK_FAILED = 'The Kronael pre-tool check failed ({}); the call is denied until it runs.'
SKIP_NOTE = 'agy is skipping permission prompts in this session; run the command yourself.'


def normalize(data: dict[str, Any], event: str) -> dict[str, Any]:
    payload: dict[str, Any] = {
        'cwd': data.get('cwd') or os.getcwd(),
        'session_id': data.get('conversationId') or 'agy',
        'hook_event_name': event,
        'harness': 'agy',
        'prompt': data.get('lastUserInput') or '',
        'transcript_path': data.get('transcriptPath') or '',
    }
    if data.get('rootConversationId') not in (None, payload['session_id']):
        payload['agent_id'] = payload['session_id']
    call = data.get('toolCall') or {}
    args = call.get('args') or {}
    tool = TOOL_MAP.get(call.get('name'))
    if tool:
        payload['tool_name'] = tool
        paths = [args[k] for k in ('Path', 'TargetFile', 'AbsolutePath') if args.get(k)]
        payload['tool_input'] = (
            {'command': args.get('CommandLine') or ''}
            if tool == 'Bash'
            else {'file_path': paths[0] if paths else ''}
        )
    return payload


def parse(result: subprocess.CompletedProcess[str]) -> dict | None:
    """The JSON object a finished hook printed; None for empty stdout; raises on a failure."""
    if result.returncode != 0:
        raise ValueError(f'exit {result.returncode}')
    if not result.stdout.strip():
        return None
    out = json.loads(result.stdout)
    if not isinstance(out, dict):
        raise TypeError('output is not a JSON object')
    return out


def run(target: str, payload: dict[str, Any], strict: bool = False) -> dict | None:
    """The hook's JSON object, None when it has nothing to say; strict turns a failed
    run (launch error, timeout, non-zero exit, stdout that is not an object) into a block."""
    try:
        result = subprocess.run(
            TARGETS[target],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            cwd=payload['cwd'],
            env={**os.environ, 'CLAUDE_CODE_SESSION_ID': payload['session_id']},
            timeout=TIMEOUT,
            check=False,
        )
        return parse(result)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError) as err:
        if strict:
            return {'decision': 'block', 'reason': CHECK_FAILED.format(err)}
        return None


def context(output: dict | None) -> str:
    output = output or {}
    hook = output.get('hookSpecificOutput') or {}
    return hook.get('additionalContext') or output.get('systemMessage') or ''


def stash(session: str, text: str) -> None:
    path = session_state('agy-pending', session)
    if path and text:
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(text + '\n\n')


def flush(session: str) -> str:
    path = session_state('agy-pending', session)
    try:
        text = Path(path).read_text(encoding='utf-8').strip()
        os.unlink(path)
    except (OSError, TypeError):
        return ''
    return text


def agy_argv() -> list[str]:
    pid = os.getppid()
    try:
        for _ in range(8):
            raw = Path(PROC, str(pid), 'cmdline').read_bytes()
            argv = raw.decode('utf-8', errors='replace').split('\0')
            if os.path.basename(argv[0]) == 'agy':
                return argv
            stat = Path(PROC, str(pid), 'stat').read_text()
            pid = int(stat.rsplit(')', 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return []


def tool_permission(source: str) -> object:
    """toolPermission of an inline JSON string or a settings file path, None if unreadable."""
    try:
        if source.lstrip().startswith('{'):
            return json.loads(source).get('toolPermission')
        with open(os.path.expanduser(source), encoding='utf-8') as fh:
            return json.load(fh).get('toolPermission')
    except (OSError, ValueError, AttributeError):
        return None


def agy_skips_prompts() -> bool:
    """True when prompts may be skipped; an unidentified agy parent counts as skipping."""
    argv = agy_argv()
    if '--dangerously-skip-permissions' in argv:
        return True
    flags = [a.removeprefix('--settings=') for a in argv if a.startswith('--settings=')]
    flags += [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == '--settings']
    mode = tool_permission(flags[-1]) if flags else None
    if not argv:
        return True
    return (mode or tool_permission(AGY_SETTINGS)) in SKIPPING_MODES


def translate_pretool(output: dict | None) -> dict | None:
    output = output or {}
    hook = output.get('hookSpecificOutput') or {}
    decision = 'deny' if output.get('decision') == 'block' else hook.get('permissionDecision')
    reason = output.get('reason') or hook.get('permissionDecisionReason') or ''
    if decision == 'ask':
        if not agy_skips_prompts():
            return {'decision': 'force_ask', 'reason': reason}
        reason = f'{reason} {SKIP_NOTE}'
    elif decision != 'deny':
        return None
    return {'decision': 'deny', 'reason': reason}


def repeats_prompt(session: str, prompt: str) -> bool:
    """True when invocation zero carries the prompt the conversation last saw: a subagent's
    reply waking the parent, not a typed prompt. Records the prompt either way."""
    path = session_state('agy-prompt', session)
    if not path:
        return False
    try:
        with open(path, encoding='utf-8', newline='') as f:
            last = f.read()
    except OSError:
        last = None
    with contextlib.suppress(OSError), open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(prompt)
    return last == prompt


def pre_invocation(data: dict[str, Any]) -> dict | None:
    session = data.get('conversationId') or 'agy'
    parts = [flush(session)]
    if data.get('invocationNum') == 0 and not repeats_prompt(
        session, data.get('lastUserInput') or ''
    ):
        payload = normalize(data, 'UserPromptSubmit')
        if 'agent_id' in payload:
            payload['hook_event_name'] = 'SubagentStart'
            targets = ['prompt_nudge']
        else:
            targets = ['local', 'prompt_nudge', 'memory_nudge']
        parts += [context(run(t, payload)) for t in targets]
    text = '\n\n'.join(p for p in parts if p)
    return {'injectSteps': [{'systemMessage': {'systemMessage': text}}]} if text else None


def tool_event(data: dict[str, Any], event: str) -> dict | None:
    payload = normalize(data, event)
    if 'tool_name' not in payload:
        return None
    target = 'pretool_nudge' if event == 'PreToolUse' else 'post_tool_nudge'
    output = run(target, payload, strict=event == 'PreToolUse')
    stash(payload['session_id'], context(output))
    return translate_pretool(output) if event == 'PreToolUse' else {}


def stop_event(data: dict[str, Any]) -> dict:
    if data.get('terminationReason') != 'NO_TOOL_CALL':
        return {}
    payload = normalize(data, 'Stop')
    payload['stop_hook_active'] = bool(data.get('executionNum') or data.get('continuationActive'))
    output = run('stop', payload)
    if output and output.get('decision') == 'block':
        return {'decision': 'continue', 'reason': output.get('reason') or ''}
    return {}


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (ValueError, EOFError):
        return
    event = data.get('hookEventName') if isinstance(data, dict) else None
    if event == 'PreInvocation':
        out = pre_invocation(data)
    elif event == 'PreToolUse':
        try:
            out = tool_event(data, event)
        except Exception as err:
            out = {'decision': 'deny', 'reason': CHECK_FAILED.format(err)}
    elif event == 'PostToolUse':
        out = tool_event(data, event)
    elif event == 'Stop':
        out = stop_event(data)
    else:
        return
    if out is not None:
        print(json.dumps(out))


if __name__ == '__main__':
    with contextlib.suppress(Exception):
        main()
    sys.exit(0)
