from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import agy_hook
import pytest
from agy_hook import agy_skips_prompts
from agy_hook import main
from agy_hook import normalize
from memory_nudge import NUDGE_TEXT
from prompt_nudge import SOLVE_NUDGE
from prompt_nudge import SUBAGENT_NUDGE

ROOT = 'c1'


@pytest.fixture(autouse=True)
def sandbox(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, pytestconfig) -> None:
    hooks = pytestconfig.rootpath
    home = tmp_path / 'home'
    (home / '.claude').mkdir(parents=True)
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(tmp_path / 'state'))
    monkeypatch.setattr(agy_hook, 'PROC', str(tmp_path / 'noproc'))
    monkeypatch.setattr(agy_hook, 'AGY_SETTINGS', str(home / 'agy.json'))
    targets = {
        'local': ['python3', str(hooks / 'local.py')],
        'prompt_nudge': ['python3', str(hooks / 'prompt_nudge.py')],
        'memory_nudge': ['python3', str(hooks / 'memory_nudge.py')],
        'pretool_nudge': ['python3', str(hooks / 'pretool_nudge.py')],
        'post_tool_nudge': ['bash', str(hooks / 'post_tool_nudge.sh')],
        'stop': ['python3', str(hooks / 'stop.py')],
    }
    monkeypatch.setattr(agy_hook, 'TARGETS', targets)


def fire(monkeypatch, capsys, tmp_path: Path, event: str, **fields) -> dict | None:
    payload = {
        'hookEventName': event,
        'conversationId': ROOT,
        'rootConversationId': ROOT,
        'cwd': str(tmp_path),
        'lastUserInput': 'hello there',
        **fields,
    }
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(payload)))
    main()
    out = capsys.readouterr().out
    return json.loads(out) if out.strip() else None


def tool(name: str, **args) -> dict:
    return {'toolCall': {'id': 't', 'name': name, 'args': args}}


def injected(out: dict | None) -> str:
    assert out is not None
    return out['injectSteps'][0]['systemMessage']['systemMessage']


def test_first_invocation_injects_solve_nudge(monkeypatch, capsys, tmp_path) -> None:
    out = fire(monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=0)
    assert SOLVE_NUDGE in injected(out)


def test_later_invocation_without_pending_is_silent(monkeypatch, capsys, tmp_path) -> None:
    assert fire(monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=1) is None


def test_subagent_invocation_gets_subagent_nudge(monkeypatch, capsys, tmp_path) -> None:
    out = fire(
        monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=0, conversationId='sub'
    )
    text = injected(out)
    assert SUBAGENT_NUDGE in text
    assert SOLVE_NUDGE not in text


def test_fourth_top_level_invocation_zero_injects_the_memory_nudge(
    monkeypatch, capsys, tmp_path
) -> None:
    for i in range(3):
        out = fire(
            monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=0, lastUserInput=f'p{i}'
        )
        assert NUDGE_TEXT not in json.dumps(out)
    out = fire(monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=0, lastUserInput='p3')
    assert NUDGE_TEXT in injected(out)


def test_repeated_invocation_zero_for_one_prompt_nudges_and_counts_once(
    monkeypatch, capsys, tmp_path
) -> None:
    first = fire(monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=0)
    assert SOLVE_NUDGE in injected(first)
    for _ in range(5):
        assert fire(monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=0) is None
    for i in range(2):
        out = fire(
            monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=0, lastUserInput=f'p{i}'
        )
        assert NUDGE_TEXT not in json.dumps(out)
    out = fire(monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=0, lastUserInput='p2')
    assert NUDGE_TEXT in injected(out)


def test_subagent_invocation_zero_never_injects_the_memory_nudge(
    monkeypatch, capsys, tmp_path
) -> None:
    for i in range(5):
        out = fire(
            monkeypatch,
            capsys,
            tmp_path,
            'PreInvocation',
            invocationNum=0,
            conversationId='sub',
            lastUserInput=f'p{i}',
        )
        assert NUDGE_TEXT not in json.dumps(out)


def test_unsafe_command_is_denied(monkeypatch, capsys, tmp_path) -> None:
    out = fire(
        monkeypatch, capsys, tmp_path, 'PreToolUse', **tool('run_command', CommandLine='rm -rf /x')
    )
    assert out is not None
    assert out['decision'] == 'deny'


def test_merge_is_force_ask_then_deny_when_skipping(monkeypatch, capsys, tmp_path) -> None:
    call = tool('run_command', CommandLine='gh pr merge 1')
    monkeypatch.setattr(agy_hook, 'agy_skips_prompts', lambda: False)
    out = fire(monkeypatch, capsys, tmp_path, 'PreToolUse', **call)
    assert out is not None
    assert out['decision'] == 'force_ask'
    monkeypatch.setattr(agy_hook, 'agy_skips_prompts', lambda: True)
    out = fire(monkeypatch, capsys, tmp_path, 'PreToolUse', **call)
    assert out is not None
    assert out['decision'] == 'deny'
    assert 'skipping permission prompts' in out['reason']


def test_plain_command_prints_nothing(monkeypatch, capsys, tmp_path) -> None:
    call = tool('run_command', CommandLine='true')
    assert fire(monkeypatch, capsys, tmp_path, 'PreToolUse', **call) is None


def test_file_nudge_waits_for_next_invocation(monkeypatch, capsys, tmp_path) -> None:
    call = tool('write_file', Path=str(tmp_path / 'a.py'), Content='x')
    assert fire(monkeypatch, capsys, tmp_path, 'PreToolUse', **call) is None
    assert fire(monkeypatch, capsys, tmp_path, 'PostToolUse', result='ok', **call) == {}
    out = fire(monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=1)
    assert '/py' in injected(out)
    assert fire(monkeypatch, capsys, tmp_path, 'PreInvocation', invocationNum=2) is None


def test_unmapped_tool_prints_nothing(monkeypatch, capsys, tmp_path) -> None:
    assert fire(monkeypatch, capsys, tmp_path, 'PreToolUse', **tool('update_steps')) is None


@pytest.mark.parametrize('extra', [{'terminationReason': 'ERROR'}, {'executionNum': 1}])
def test_stop_without_nudge_is_empty(monkeypatch, capsys, tmp_path, extra) -> None:
    fields = {'terminationReason': 'NO_TOOL_CALL', **extra}
    assert fire(monkeypatch, capsys, tmp_path, 'Stop', **fields) == {}


@pytest.mark.parametrize(
    'argv',
    [
        ['sh', '-c', 'exit 3'],
        ['sh', '-c', 'echo nope'],
        ['sh', '-c', 'echo "[1]"'],
        ['sh', '-c', 'sleep 5'],
        ['/nonexistent/kronael-hook'],
    ],
    ids=['non-zero', 'not-json', 'not-object', 'timeout', 'launch-error'],
)
def test_failed_pretool_check_denies(monkeypatch, capsys, tmp_path, argv) -> None:
    monkeypatch.setitem(agy_hook.TARGETS, 'pretool_nudge', argv)
    monkeypatch.setattr(agy_hook, 'TIMEOUT', 0.3)
    call = tool('run_command', CommandLine='true')
    out = fire(monkeypatch, capsys, tmp_path, 'PreToolUse', **call)
    assert out is not None
    assert out['decision'] == 'deny'
    assert 'Kronael pre-tool check failed' in out['reason']


def test_internal_checker_error_denies(monkeypatch, capsys, tmp_path) -> None:
    code = 'import sys; print("pretool_nudge: internal error", file=sys.stderr); sys.exit(1)'
    monkeypatch.setitem(agy_hook.TARGETS, 'pretool_nudge', ['python3', '-c', code])
    out = fire(monkeypatch, capsys, tmp_path, 'PreToolUse', **tool('run_command', CommandLine='x'))
    assert out is not None
    assert out['decision'] == 'deny'


def test_silent_pretool_check_stays_silent(monkeypatch, capsys, tmp_path) -> None:
    monkeypatch.setitem(agy_hook.TARGETS, 'pretool_nudge', ['true'])
    call = tool('run_command', CommandLine='true')
    assert fire(monkeypatch, capsys, tmp_path, 'PreToolUse', **call) is None


def test_failed_posttool_check_fails_open(monkeypatch, capsys, tmp_path) -> None:
    monkeypatch.setitem(agy_hook.TARGETS, 'post_tool_nudge', ['sh', '-c', 'exit 3'])
    call = tool('run_command', CommandLine='true')
    assert fire(monkeypatch, capsys, tmp_path, 'PostToolUse', result='ok', **call) == {}


def test_stop_continues_once_then_not_again(monkeypatch, capsys, tmp_path) -> None:
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / 'dirty.txt').write_text('x')
    subprocess.run(['git', '-C', str(tmp_path), 'add', 'dirty.txt'], check=True)
    fields = {'terminationReason': 'NO_TOOL_CALL'}
    first = fire(monkeypatch, capsys, tmp_path, 'Stop', executionNum=0, **fields)
    assert first is not None
    assert first['decision'] == 'continue'
    assert 'Run /diary' in first['reason']
    assert fire(monkeypatch, capsys, tmp_path, 'Stop', executionNum=1, **fields) == {}


@pytest.mark.parametrize('extra', [{'executionNum': 1}, {'continuationActive': True}])
def test_stop_in_a_continuation_stays_silent_while_a_nudge_is_due(
    monkeypatch, capsys, tmp_path, extra
) -> None:
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / 'dirty.txt').write_text('x')
    subprocess.run(['git', '-C', str(tmp_path), 'add', 'dirty.txt'], check=True)
    fields = {'terminationReason': 'NO_TOOL_CALL'}
    assert fire(monkeypatch, capsys, tmp_path, 'Stop', **fields, **extra) == {}
    due = fire(monkeypatch, capsys, tmp_path, 'Stop', executionNum=0, **fields)
    assert due is not None
    assert due['decision'] == 'continue'


def test_stop_nudge_is_kept_per_conversation(monkeypatch, capsys, tmp_path) -> None:
    """Two agy conversations stop in one dirty repo -> each continues once on the commit nudge."""
    monkeypatch.setenv('SHIP_ROLE', 'worker-w0')
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / 'dirty.txt').write_text('x')
    subprocess.run(['git', '-C', str(tmp_path), 'add', 'dirty.txt'], check=True)

    def stop(conversation):
        fields = {'conversationId': conversation, 'rootConversationId': conversation}
        return fire(
            monkeypatch, capsys, tmp_path, 'Stop', terminationReason='NO_TOOL_CALL', **fields
        )

    assert 'Uncommitted changes' in stop('c1')['reason']
    assert stop('c1') == {}
    assert 'Uncommitted changes' in stop('c2')['reason']


def test_a_hook_runs_under_the_conversations_id(monkeypatch, tmp_path) -> None:
    """The adapter runs a hook for an agy conversation -> the hook's environment names that
    conversation in CLAUDE_CODE_SESSION_ID, where kvs looks for it."""
    echo = ['sh', '-c', 'printf \'{"reason": "%s"}\' "$CLAUDE_CODE_SESSION_ID"']
    monkeypatch.setitem(agy_hook.TARGETS, 'stop', echo)
    payload = normalize({'cwd': str(tmp_path), 'conversationId': 'c7'}, 'Stop')

    assert agy_hook.run('stop', payload) == {'reason': 'c7'}


def test_stop_of_a_subagent_conversation_is_silent(monkeypatch, capsys, tmp_path) -> None:
    """A subagent conversation stops in a dirty repo -> no nudge; its root conversation's
    stop carries it."""
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / 'dirty.txt').write_text('x')
    subprocess.run(['git', '-C', str(tmp_path), 'add', 'dirty.txt'], check=True)
    fields = {'terminationReason': 'NO_TOOL_CALL'}

    assert fire(monkeypatch, capsys, tmp_path, 'Stop', conversationId='sub', **fields) == {}
    assert fire(monkeypatch, capsys, tmp_path, 'Stop', **fields)['decision'] == 'continue'


def test_unknown_event_and_bad_stdin_are_silent(monkeypatch, capsys, tmp_path) -> None:
    assert fire(monkeypatch, capsys, tmp_path, 'SessionStart') is None
    monkeypatch.setattr('sys.stdin', io.StringIO('not json'))
    main()
    assert capsys.readouterr().out == ''


def test_normalize_maps_tools() -> None:
    bash = normalize(tool('run_command', CommandLine='ls') | {'cwd': '/w'}, 'PreToolUse')
    assert bash['tool_name'] == 'Bash'
    assert bash['tool_input'] == {'command': 'ls'}
    edit = normalize(tool('replace_file_content', TargetFile='/w/a.py'), 'PreToolUse')
    assert edit['tool_name'] == 'Edit'
    assert edit['tool_input'] == {'file_path': '/w/a.py'}
    assert edit['harness'] == 'agy'


def fake_proc(tmp_path: Path, monkeypatch, argv: list[str]) -> None:
    proc = tmp_path / 'proc'
    for pid, ppid, args in ((20, 10, ['sh', '-c', 'hook']), (10, 1, argv)):
        (proc / str(pid)).mkdir(parents=True)
        (proc / str(pid) / 'stat').write_text(f'{pid} (x y) S {ppid} 0')
        (proc / str(pid) / 'cmdline').write_bytes('\0'.join(args).encode())
    monkeypatch.setattr(agy_hook, 'PROC', str(proc))
    monkeypatch.setattr(agy_hook.os, 'getppid', lambda: 20)


def test_skips_prompts_true_when_the_agy_parent_is_unknown() -> None:
    assert agy_skips_prompts() is True


@pytest.mark.parametrize(
    ('argv', 'expected'),
    [
        (['/x/agy', '-p', 'q'], False),
        (['/x/agy', '-p', 'q', '--dangerously-skip-permissions'], True),
        (['/x/agy', '--settings', '{"toolPermission":"always-proceed"}'], True),
        (['/x/agy', '--settings={"toolPermission":"proceed-in-sandbox"}'], True),
        (['/x/agy', '--settings', '{"toolPermission":"ask"}'], False),
        (['/x/other', '--dangerously-skip-permissions'], True),
    ],
)
def test_skips_prompts_reads_agy_argv(tmp_path, monkeypatch, argv, expected) -> None:
    fake_proc(tmp_path, monkeypatch, argv)
    assert agy_skips_prompts() is expected


def test_skips_prompts_reads_settings_file(tmp_path, monkeypatch) -> None:
    fake_proc(tmp_path, monkeypatch, ['/x/agy', '-p', 'q'])
    settings = tmp_path / 'home' / 'agy.json'
    settings.write_text('{"toolPermission": "always-proceed"}')
    assert agy_skips_prompts() is True
    settings.write_text('not json')
    assert agy_skips_prompts() is False


def test_normalize_defaults_without_a_tool_call(monkeypatch) -> None:
    monkeypatch.setattr(agy_hook.os, 'getcwd', lambda: '/here')
    assert normalize({}, 'Stop') == {
        'cwd': '/here',
        'session_id': 'agy',
        'hook_event_name': 'Stop',
        'harness': 'agy',
        'prompt': '',
        'transcript_path': '',
    }


def test_normalize_carries_the_event_fields() -> None:
    data = {
        'cwd': '/w',
        'conversationId': 'c9',
        'lastUserInput': 'do it',
        'transcriptPath': '/t.jsonl',
    }
    assert normalize(data, 'PreToolUse') == {
        'cwd': '/w',
        'session_id': 'c9',
        'hook_event_name': 'PreToolUse',
        'harness': 'agy',
        'prompt': 'do it',
        'transcript_path': '/t.jsonl',
    }


@pytest.mark.parametrize(
    ('name', 'args', 'tool_name', 'tool_input'),
    [
        ('write_file', {'Path': '/a'}, 'Write', {'file_path': '/a'}),
        ('write_to_file', {'TargetFile': '/a'}, 'Write', {'file_path': '/a'}),
        ('edit_file', {'AbsolutePath': '/a'}, 'Edit', {'file_path': '/a'}),
        ('replace_file_content', {'TargetFile': '/a'}, 'Edit', {'file_path': '/a'}),
        ('multi_replace_file_content', {'TargetFile': '/a'}, 'Edit', {'file_path': '/a'}),
        ('sed_file', {'Path': '/a'}, 'Edit', {'file_path': '/a'}),
        ('notebook_edit', {'Path': '/a'}, 'Edit', {'file_path': '/a'}),
        ('read_file', {'Path': '/a'}, 'Read', {'file_path': '/a'}),
        ('view_file', {'AbsolutePath': '/a'}, 'Read', {'file_path': '/a'}),
        ('run_command', {'CommandLine': 'ls'}, 'Bash', {'command': 'ls'}),
        ('run_command', {}, 'Bash', {'command': ''}),
        ('write_file', {}, 'Write', {'file_path': ''}),
        ('write_file', {'Path': '', 'TargetFile': '/b'}, 'Write', {'file_path': '/b'}),
        ('write_file', {'TargetFile': '/b', 'AbsolutePath': '/c'}, 'Write', {'file_path': '/b'}),
        ('write_file', {'Path': '/a', 'TargetFile': '/b'}, 'Write', {'file_path': '/a'}),
        ('write_file', {'CommandLine': 'ls', 'Path': '/a'}, 'Write', {'file_path': '/a'}),
    ],
)
def test_normalize_maps_every_tool(name, args, tool_name, tool_input) -> None:
    payload = normalize({'toolCall': {'name': name, 'args': args}}, 'PreToolUse')
    assert (payload['tool_name'], payload['tool_input']) == (tool_name, tool_input)


@pytest.mark.parametrize('call', [None, {}, {'name': 'update_steps', 'args': {'Path': '/a'}}])
def test_normalize_leaves_an_unmapped_call_without_a_tool(call) -> None:
    payload = normalize({'toolCall': call}, 'PreToolUse')
    assert 'tool_name' not in payload
    assert 'tool_input' not in payload


def finished(code: int, out: str) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(['x'], code, stdout=out, stderr='')


def test_parse_returns_the_object_and_none_for_blank_stdout() -> None:
    assert agy_hook.parse(finished(0, '{"a": 1}\n')) == {'a': 1}
    assert agy_hook.parse(finished(0, '')) is None
    assert agy_hook.parse(finished(0, ' \n ')) is None


def test_parse_raises_on_a_failed_or_malformed_run() -> None:
    with pytest.raises(ValueError, match=r'^exit 3$'):
        agy_hook.parse(finished(3, '{}'))
    with pytest.raises(TypeError, match=r'^output is not a JSON object$'):
        agy_hook.parse(finished(0, '[1]'))
    with pytest.raises(ValueError, match='Expecting value'):
        agy_hook.parse(finished(0, 'nope'))


def test_run_launches_the_target_with_the_payload(monkeypatch) -> None:
    seen: dict = {}

    def fake(argv, **kwargs):
        seen.update(kwargs, argv=argv)
        return finished(0, '{"ok": true}')

    monkeypatch.setitem(agy_hook.TARGETS, 'stop', ['hook', '--x'])
    monkeypatch.setattr(agy_hook.subprocess, 'run', fake)
    assert agy_hook.run('stop', {'cwd': '/w', 'session_id': 'c7'}) == {'ok': True}
    assert seen.pop('env')['CLAUDE_CODE_SESSION_ID'] == 'c7'
    assert seen == {
        'argv': ['hook', '--x'],
        'input': '{"cwd": "/w", "session_id": "c7"}',
        'text': True,
        'capture_output': True,
        'cwd': '/w',
        'timeout': 10,
        'check': False,
    }


def test_run_failure_is_silent_unless_strict(tmp_path) -> None:
    agy_hook.TARGETS['stop'] = ['sh', '-c', 'exit 3']
    payload = {'cwd': str(tmp_path), 'session_id': 'c7'}
    assert agy_hook.run('stop', payload) is None
    assert agy_hook.run('stop', payload, strict=False) is None
    assert agy_hook.run('stop', payload, strict=True) == {
        'decision': 'block',
        'reason': 'The Kronael pre-tool check failed (exit 3); the call is denied until it runs.',
    }


def test_run_passes_a_clean_result_through_when_strict(tmp_path) -> None:
    agy_hook.TARGETS['stop'] = ['sh', '-c', 'echo "{\\"decision\\": \\"x\\"}"']
    payload = {'cwd': str(tmp_path), 'session_id': 'c7'}
    assert agy_hook.run('stop', payload, strict=True) == {'decision': 'x'}


@pytest.mark.parametrize(
    ('output', 'text'),
    [
        (None, ''),
        ({}, ''),
        ({'systemMessage': 'sys'}, 'sys'),
        ({'hookSpecificOutput': {'additionalContext': 'ctx'}}, 'ctx'),
        ({'hookSpecificOutput': {'additionalContext': 'ctx'}, 'systemMessage': 'sys'}, 'ctx'),
        ({'hookSpecificOutput': {}, 'systemMessage': 'sys'}, 'sys'),
        ({'hookSpecificOutput': None}, ''),
    ],
)
def test_context_prefers_additional_context(output, text) -> None:
    assert agy_hook.context(output) == text


def pending_file(session: str) -> Path:
    return Path(agy_hook.session_state('agy-pending', session))


def test_stash_appends_and_flush_returns_then_clears() -> None:
    agy_hook.stash('s1', 'one')
    agy_hook.stash('s1', 'two')
    agy_hook.stash('s1', '')
    assert pending_file('s1').read_text() == 'one\n\ntwo\n\n'
    assert agy_hook.flush('s2') == ''
    assert agy_hook.flush('s1') == 'one\n\ntwo'
    assert not pending_file('s1').exists()
    assert agy_hook.flush('s1') == ''


def test_stash_without_text_creates_nothing() -> None:
    agy_hook.stash('s3', '')
    assert not pending_file('s3').exists()


def test_stash_and_flush_survive_an_unusable_state_root(tmp_path, monkeypatch) -> None:
    blocker = tmp_path / 'file'
    blocker.write_text('x')
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(blocker / 'sub'))
    agy_hook.stash('s4', 'text')
    assert agy_hook.flush('s4') == ''


def test_agy_argv_finds_the_agy_ancestor(tmp_path, monkeypatch) -> None:
    fake_proc(tmp_path, monkeypatch, ['/x/agy', '-p', 'q'])
    assert agy_hook.agy_argv() == ['/x/agy', '-p', 'q']


@pytest.mark.parametrize('name', ['/x/agyx', '/x/xagy', '/x/other'])
def test_agy_argv_ignores_other_programs(tmp_path, monkeypatch, name) -> None:
    fake_proc(tmp_path, monkeypatch, [name, '-p'])
    assert agy_hook.agy_argv() == []


def test_agy_argv_gives_up_after_eight_ancestors(tmp_path, monkeypatch) -> None:
    proc = tmp_path / 'chain'
    for pid in range(1, 12):
        (proc / str(pid)).mkdir(parents=True)
        name = 'agy' if pid == 1 else 'sh'
        (proc / str(pid) / 'cmdline').write_bytes(f'{name}\0'.encode())
        (proc / str(pid) / 'stat').write_text(f'{pid} (sh) S {pid - 1} 0')
    monkeypatch.setattr(agy_hook, 'PROC', str(proc))
    monkeypatch.setattr(agy_hook.os, 'getppid', lambda: 8)
    assert agy_hook.agy_argv() == ['agy', '']
    monkeypatch.setattr(agy_hook.os, 'getppid', lambda: 9)
    assert agy_hook.agy_argv() == []


@pytest.mark.parametrize(
    ('source', 'expected'),
    [
        ('{"toolPermission": "always-proceed"}', 'always-proceed'),
        ('  {"toolPermission": "ask"}', 'ask'),
        ('{"other": 1}', None),
        ('{broken', None),
        ('{"toolPermission": "ask"', None),
    ],
)
def test_tool_permission_reads_inline_json(source, expected) -> None:
    assert agy_hook.tool_permission(source) == expected


def test_tool_permission_reads_a_file_and_tolerates_a_bad_one(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv('HOME', str(tmp_path))
    (tmp_path / 's.json').write_text('{"toolPermission": "ask"}')
    assert agy_hook.tool_permission(str(tmp_path / 's.json')) == 'ask'
    assert agy_hook.tool_permission('~/s.json') == 'ask'
    (tmp_path / 'list.json').write_text('[1]')
    assert agy_hook.tool_permission(str(tmp_path / 'list.json')) is None
    assert agy_hook.tool_permission(str(tmp_path / 'missing.json')) is None
    assert agy_hook.tool_permission('') is None


@pytest.mark.parametrize(
    ('argv', 'file_mode', 'expected'),
    [
        (['agy', '--settings', '{"toolPermission":"ask"}'], 'always-proceed', False),
        (['agy', '--settings', '{"toolPermission":"always-proceed"}'], 'ask', True),
        (
            [
                'agy',
                '--settings',
                '{"toolPermission":"ask"}',
                '--settings',
                '{"toolPermission":"always-proceed"}',
            ],
            'ask',
            True,
        ),
        (
            [
                'agy',
                '--settings',
                '{"toolPermission":"always-proceed"}',
                '--settings',
                '{"toolPermission":"ask"}',
            ],
            'ask',
            False,
        ),
        (['agy', '--settings', '{"x": 1}'], 'always-proceed', True),
        (['agy', '--settings'], 'ask', False),
        (['agy'], 'proceed-in-sandbox', True),
        (['agy'], 'ask', False),
        (['agy'], None, False),
        (['agy', '--dangerously-skip-permissions'], 'ask', True),
    ],
)
def test_skips_prompts_precedence(tmp_path, monkeypatch, argv, file_mode, expected) -> None:
    fake_proc(tmp_path, monkeypatch, argv)
    settings = Path(agy_hook.AGY_SETTINGS)
    if file_mode:
        settings.write_text(json.dumps({'toolPermission': file_mode}))
    assert agy_skips_prompts() is expected


@pytest.mark.parametrize(
    ('output', 'skips', 'expected'),
    [
        (None, False, None),
        ({}, True, None),
        ({'decision': 'block', 'reason': 'no'}, False, {'decision': 'deny', 'reason': 'no'}),
        ({'decision': 'approve', 'reason': 'no'}, False, None),
        (
            {'hookSpecificOutput': {'permissionDecision': 'deny', 'permissionDecisionReason': 'r'}},
            False,
            {'decision': 'deny', 'reason': 'r'},
        ),
        (
            {'hookSpecificOutput': {'permissionDecision': 'allow'}},
            False,
            None,
        ),
        (
            {'hookSpecificOutput': {'permissionDecision': 'ask', 'permissionDecisionReason': 'r'}},
            False,
            {'decision': 'force_ask', 'reason': 'r'},
        ),
        (
            {
                'reason': 'top',
                'hookSpecificOutput': {
                    'permissionDecision': 'ask',
                    'permissionDecisionReason': 'r',
                },
            },
            False,
            {'decision': 'force_ask', 'reason': 'top'},
        ),
        (
            {'hookSpecificOutput': {'permissionDecision': 'ask', 'permissionDecisionReason': 'r'}},
            True,
            {'decision': 'deny', 'reason': f'r {agy_hook.SKIP_NOTE}'},
        ),
        (
            {'hookSpecificOutput': {'permissionDecision': 'ask'}},
            False,
            {'decision': 'force_ask', 'reason': ''},
        ),
        (
            {'decision': 'block', 'hookSpecificOutput': {'permissionDecision': 'ask'}},
            True,
            {'decision': 'deny', 'reason': ''},
        ),
    ],
)
def test_translate_pretool(monkeypatch, output, skips, expected) -> None:
    monkeypatch.setattr(agy_hook, 'agy_skips_prompts', lambda: skips)
    assert agy_hook.translate_pretool(output) == expected


class FakeRun:
    """Stands in for agy_hook.run: records calls, answers per target."""

    def __init__(self, answers: dict[str, dict | None]) -> None:
        self.answers = answers
        self.calls: list[tuple[str, dict, bool]] = []

    def __call__(self, target, payload, strict=False):
        self.calls.append((target, dict(payload), strict))
        return self.answers.get(target)


def say(text: str) -> dict:
    return {'hookSpecificOutput': {'additionalContext': text}}


def step(text: str) -> dict:
    return {'injectSteps': [{'systemMessage': {'systemMessage': text}}]}


def test_pre_invocation_first_turn_runs_local_prompt_and_memory_nudge(monkeypatch) -> None:
    fake = FakeRun({'local': say('L'), 'prompt_nudge': say('P')})
    monkeypatch.setattr(agy_hook, 'run', fake)
    data = {'invocationNum': 0, 'conversationId': 'c', 'lastUserInput': 'hi'}
    agy_hook.stash('c', 'pending')
    assert agy_hook.pre_invocation(data) == step('pending\n\nL\n\nP')
    assert [(t, p['hook_event_name'], s) for t, p, s in fake.calls] == [
        ('local', 'UserPromptSubmit', False),
        ('prompt_nudge', 'UserPromptSubmit', False),
        ('memory_nudge', 'UserPromptSubmit', False),
    ]
    assert fake.calls[0][1]['prompt'] == 'hi'


@pytest.mark.parametrize('root', ['c', None])
def test_pre_invocation_root_conversation_is_not_a_subagent(monkeypatch, root) -> None:
    fake = FakeRun({})
    monkeypatch.setattr(agy_hook, 'run', fake)
    data = {'invocationNum': 0, 'conversationId': 'c'}
    if root:
        data['rootConversationId'] = root
    assert agy_hook.pre_invocation(data) is None
    assert [t for t, _, _ in fake.calls] == ['local', 'prompt_nudge', 'memory_nudge']


def test_pre_invocation_subagent_runs_only_the_prompt_nudge(monkeypatch) -> None:
    fake = FakeRun({'prompt_nudge': say('P')})
    monkeypatch.setattr(agy_hook, 'run', fake)
    data = {'invocationNum': 0, 'conversationId': 'sub', 'rootConversationId': 'root'}
    assert agy_hook.pre_invocation(data) == step('P')
    assert [(t, p['hook_event_name']) for t, p, _ in fake.calls] == [
        ('prompt_nudge', 'SubagentStart')
    ]


def test_pre_invocation_later_turn_only_flushes(monkeypatch) -> None:
    fake = FakeRun({})
    monkeypatch.setattr(agy_hook, 'run', fake)
    assert agy_hook.pre_invocation({'invocationNum': 1, 'conversationId': 'c'}) is None
    agy_hook.stash('c', 'later')
    assert agy_hook.pre_invocation({'invocationNum': 2, 'conversationId': 'c'}) == step('later')
    assert fake.calls == []


def test_pre_invocation_defaults_the_session_to_agy(monkeypatch) -> None:
    monkeypatch.setattr(agy_hook, 'run', FakeRun({}))
    agy_hook.stash('agy', 'default session')
    assert agy_hook.pre_invocation({'invocationNum': 3}) == step('default session')


@pytest.mark.parametrize(
    ('event', 'target', 'strict'),
    [('PreToolUse', 'pretool_nudge', True), ('PostToolUse', 'post_tool_nudge', False)],
)
def test_tool_event_runs_its_checker_and_stashes_the_context(
    monkeypatch, event, target, strict
) -> None:
    fake = FakeRun({target: say('note')})
    monkeypatch.setattr(agy_hook, 'run', fake)
    data = {'conversationId': 'c', 'cwd': '/w', **tool('run_command', CommandLine='ls')}
    out = agy_hook.tool_event(data, event)
    assert out in (None, {})
    assert [(t, p['hook_event_name'], s) for t, p, s in fake.calls] == [(target, event, strict)]
    assert agy_hook.flush('c') == 'note'


def test_tool_event_pre_returns_the_translation_post_an_empty_object(monkeypatch) -> None:
    block = {'decision': 'block', 'reason': 'no'}
    monkeypatch.setattr(
        agy_hook, 'run', FakeRun({'pretool_nudge': block, 'post_tool_nudge': block})
    )
    data = {'conversationId': 'c', **tool('run_command', CommandLine='ls')}
    assert agy_hook.tool_event(data, 'PreToolUse') == {'decision': 'deny', 'reason': 'no'}
    assert agy_hook.tool_event(data, 'PostToolUse') == {}


def test_tool_event_skips_unmapped_tools(monkeypatch) -> None:
    fake = FakeRun({})
    monkeypatch.setattr(agy_hook, 'run', fake)
    assert agy_hook.tool_event(tool('update_steps'), 'PreToolUse') is None
    assert fake.calls == []


@pytest.mark.parametrize(
    ('fields', 'active'),
    [
        ({}, False),
        ({'executionNum': 0}, False),
        ({'executionNum': 2}, True),
        ({'continuationActive': True}, True),
        ({'continuationActive': 'yes'}, True),
    ],
)
def test_stop_event_marks_a_continuation(monkeypatch, fields, active) -> None:
    fake = FakeRun({'stop': {'decision': 'block', 'reason': 'more'}})
    monkeypatch.setattr(agy_hook, 'run', fake)
    data = {'terminationReason': 'NO_TOOL_CALL', 'cwd': '/w', **fields}
    assert agy_hook.stop_event(data) == {'decision': 'continue', 'reason': 'more'}
    target, payload, strict = fake.calls[0]
    assert (target, strict) == ('stop', False)
    assert payload['stop_hook_active'] is active
    assert payload['hook_event_name'] == 'Stop'


@pytest.mark.parametrize(
    'answer',
    [None, {}, {'decision': 'approve', 'reason': 'x'}, {'reason': 'x'}],
)
def test_stop_event_without_a_block_is_empty(monkeypatch, answer) -> None:
    monkeypatch.setattr(agy_hook, 'run', FakeRun({'stop': answer}))
    assert agy_hook.stop_event({'terminationReason': 'NO_TOOL_CALL'}) == {}


def test_stop_event_block_without_reason_continues_with_blank(monkeypatch) -> None:
    monkeypatch.setattr(agy_hook, 'run', FakeRun({'stop': {'decision': 'block'}}))
    assert agy_hook.stop_event({'terminationReason': 'NO_TOOL_CALL'}) == {
        'decision': 'continue',
        'reason': '',
    }


def test_stop_event_ignores_other_terminations(monkeypatch) -> None:
    fake = FakeRun({'stop': {'decision': 'block', 'reason': 'x'}})
    monkeypatch.setattr(agy_hook, 'run', fake)
    assert agy_hook.stop_event({'terminationReason': 'ERROR'}) == {}
    assert agy_hook.stop_event({}) == {}
    assert fake.calls == []


@pytest.mark.parametrize('stdin', ['[1]', '"PreInvocation"', '', '{"hookEventName": null}'])
def test_main_ignores_input_that_is_not_an_event(monkeypatch, capsys, stdin) -> None:
    monkeypatch.setattr('sys.stdin', io.StringIO(stdin))
    main()
    assert capsys.readouterr().out == ''


def test_main_prints_each_event_result_as_one_json_line(monkeypatch, capsys) -> None:
    monkeypatch.setattr(agy_hook, 'pre_invocation', lambda d: {'pre': d['k']})
    monkeypatch.setattr(agy_hook, 'tool_event', lambda _d, e: {'tool': e})
    monkeypatch.setattr(agy_hook, 'stop_event', lambda _d: {})
    for event, printed in (
        ('PreInvocation', '{"pre": 1}\n'),
        ('PreToolUse', '{"tool": "PreToolUse"}\n'),
        ('PostToolUse', '{"tool": "PostToolUse"}\n'),
        ('Stop', '{}\n'),
        ('Other', ''),
    ):
        monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps({'hookEventName': event, 'k': 1})))
        main()
        assert capsys.readouterr().out == printed


def test_main_prints_nothing_for_a_none_result(monkeypatch, capsys) -> None:
    monkeypatch.setattr(agy_hook, 'pre_invocation', lambda _d: None)
    monkeypatch.setattr('sys.stdin', io.StringIO('{"hookEventName": "PreInvocation"}'))
    main()
    assert capsys.readouterr().out == ''


def test_agy_argv_decodes_a_cmdline_with_invalid_bytes(tmp_path, monkeypatch) -> None:
    fake_proc(tmp_path, monkeypatch, ['/x/agy', '-p', 'q'])
    (tmp_path / 'proc' / '10' / 'cmdline').write_bytes(b'/x/agy\0-p\0bad\xff\0')
    assert agy_hook.agy_argv() == ['/x/agy', '-p', 'bad�', '']


@pytest.mark.parametrize('comm', ['a b', 'a)b', 'a)b)c', ') x'])
def test_agy_argv_reads_the_parent_past_a_comm_with_parentheses(
    tmp_path, monkeypatch, comm
) -> None:
    fake_proc(tmp_path, monkeypatch, ['/x/agy', '-p', 'q'])
    (tmp_path / 'proc' / '20' / 'stat').write_text(f'20 ({comm}) S 10 0 0')
    assert agy_hook.agy_argv() == ['/x/agy', '-p', 'q']


def test_main_denies_when_the_pre_tool_path_raises(monkeypatch, capsys) -> None:
    def boom(_d, _e):
        raise KeyError('cwd')

    monkeypatch.setattr(agy_hook, 'tool_event', boom)
    monkeypatch.setattr('sys.stdin', io.StringIO('{"hookEventName": "PreToolUse"}'))
    main()
    out = json.loads(capsys.readouterr().out)
    assert out['decision'] == 'deny'
    assert 'check failed' in out['reason']
