import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
from codex_hook import TARGETS
from codex_hook import main
from codex_hook import normalize
from codex_hook import translate_output
from pretool_nudge import process


def install_skills(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *names: str) -> None:
    for name in names:
        (tmp_path / name).mkdir()
        (tmp_path / name / 'SKILL.md').touch()
    monkeypatch.setattr('codex_hook.SKILLS_DIR', tmp_path)


def test_normalize_keeps_claude_shape() -> None:
    payload = normalize(
        {
            'cwd': '/repo',
            'session_id': 's1',
            'prompt': 'commit this',
            'tool_name': 'Read',
            'tool_input': {'file_path': 'x.py'},
        },
        'UserPromptSubmit',
    )
    assert payload['cwd'] == '/repo'
    assert payload['session_id'] == 's1'
    assert payload['prompt'] == 'commit this'
    assert payload['tool_name'] == 'Read'
    # The adapter is the only process that knows this is Codex, so it is the
    # only one that says so — in band, per message, never inherited.
    assert payload['harness'] == 'codex'
    assert payload['tool_input'] == {'file_path': 'x.py'}
    assert payload['hook_event'] == 'UserPromptSubmit'


def test_normalize_accepts_codex_camel_case() -> None:
    payload = normalize(
        {
            'sessionId': 'abc',
            'userPrompt': 'continue',
            'tool': {'name': 'apply_patch', 'input': {'patch': '*** Begin Patch'}},
        },
        'PreToolUse',
    )
    assert payload['session_id'] == 'abc'
    assert payload['prompt'] == 'continue'
    assert payload['tool_name'] == 'apply_patch'
    assert payload['tool_input'] == {'patch': '*** Begin Patch'}
    assert payload['hook_event'] == 'PreToolUse'


def test_translate_output_promotes_system_message_for_codex_prompt() -> None:
    output = translate_output(
        json.dumps({'ok': True, 'systemMessage': 'Use the project rules.'}),
        'UserPromptSubmit',
    )
    parsed = json.loads(output)
    assert 'ok' not in parsed
    assert parsed['systemMessage'] == 'Use the project rules.'
    assert parsed['hookSpecificOutput'] == {
        'hookEventName': 'UserPromptSubmit',
        'additionalContext': 'Use the project rules.',
    }


def test_translate_output_rewrites_prompt_nudge_refs_for_codex(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_skills(monkeypatch, tmp_path, 'refine')
    output = translate_output(
        json.dumps({'ok': True, 'systemMessage': 'Invoke /refine, not /nope.'}),
        'UserPromptSubmit',
        'prompt_nudge',
    )
    parsed = json.loads(output)
    assert parsed['systemMessage'] == 'Invoke @refine, not /nope.'
    assert parsed['hookSpecificOutput']['additionalContext'] == 'Invoke @refine, not /nope.'


@pytest.mark.parametrize('skill', ['dispatch', 'codex', 'claude'])
def test_translate_output_preserves_selected_workflow(monkeypatch, tmp_path, skill) -> None:
    install_skills(monkeypatch, tmp_path, skill)
    output = translate_output(
        json.dumps({'ok': True, 'systemMessage': f'Invoke /{skill}.'}),
        'UserPromptSubmit',
        'prompt_nudge',
    )
    parsed = json.loads(output)
    assert parsed['systemMessage'] == f'Invoke @{skill}.'
    assert parsed['hookSpecificOutput']['additionalContext'] == f'Invoke @{skill}.'


@pytest.mark.parametrize('name', ['astra', 'sol', 'terra'])
def test_unknown_model_reference_is_not_replaced_with_current_session(monkeypatch, tmp_path, name):
    install_skills(monkeypatch, tmp_path, 'dispatch')
    output = translate_output(
        json.dumps({'systemMessage': f'Unregistered reference /{name}.'}),
        'UserPromptSubmit',
        'prompt_nudge',
    )
    assert json.loads(output)['systemMessage'] == f'Unregistered reference /{name}.'


def test_subagent_start_is_wired_to_prompt_nudge_and_keeps_its_event(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, pytestconfig: pytest.Config
) -> None:
    wiring = json.loads((pytestconfig.rootpath / '..' / 'codex-hooks.json').read_text())
    command = wiring['hooks']['SubagentStart'][0]['hooks'][0]['command']
    assert command.endswith('codex_hook.py SubagentStart prompt_nudge')
    install_skills(monkeypatch, tmp_path, 'solve')
    output = translate_output(
        json.dumps(
            {
                'hookSpecificOutput': {
                    'hookEventName': 'SubagentStart',
                    'additionalContext': 'run /solve on the brief.',
                },
            }
        ),
        'SubagentStart',
        'prompt_nudge',
    )
    assert json.loads(output)['hookSpecificOutput'] == {
        'hookEventName': 'SubagentStart',
        'additionalContext': 'run @solve on the brief.',
    }


def test_translate_output_rewrites_pretool_refs_for_codex(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_skills(monkeypatch, tmp_path, 'py')
    output = translate_output(
        json.dumps(
            {
                'hookSpecificOutput': {
                    'hookEventName': 'PreToolUse',
                    'additionalContext': 'follow /py conventions.',
                },
            }
        ),
        'PreToolUse',
        'pretool_nudge',
    )
    parsed = json.loads(output)
    context = parsed['hookSpecificOutput']['additionalContext']
    assert context == 'follow @py conventions.'


def test_translate_output_keeps_loaded_rules_unchanged_for_codex(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_skills(monkeypatch, tmp_path, 'go', 'py')
    context = (
        'follow /py.\n\nThis session works in /r; its AGENTS.md applies there:\n\ngo test ./go/...'
    )
    output = translate_output(
        json.dumps(
            {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': context}}
        ),
        'PreToolUse',
        'pretool_nudge',
    )
    assert json.loads(output)['hookSpecificOutput']['additionalContext'] == context.replace(
        'follow /py', 'follow @py'
    )


def test_translate_output_leaves_stop_block_unchanged() -> None:
    original = json.dumps({'decision': 'block', 'reason': 'commit first'})
    assert translate_output(original, 'Stop') == original


def test_translate_output_rewrites_stop_refs_for_codex(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_skills(monkeypatch, tmp_path, 'commit', 'diary')
    output = translate_output(
        json.dumps({'decision': 'block', 'reason': 'Run /commit. Run /diary.'}),
        'Stop',
        'stop',
    )
    assert json.loads(output)['reason'] == 'Run @commit. Run @diary.'


def test_targeted_action_denial_survives_codex_translation():
    command = 'gh pr merge 1'
    payload = normalize({'tool_name': 'Bash', 'tool_input': {'command': command}}, 'PreToolUse')
    output = process(payload)
    translated = json.loads(translate_output(json.dumps(output), 'PreToolUse'))
    decision = translated['hookSpecificOutput']
    assert decision['permissionDecision'] == 'deny'
    assert command in decision['permissionDecisionReason']


@pytest.mark.parametrize(('tool', 'key'), [('Bash', 'command'), ('exec_command', 'cmd')])
@pytest.mark.parametrize(
    ('command', 'decision'),
    [
        (
            (
                'gh -R example/demo pr merge 1 --squash '
                '--match-head-commit 0123456789abcdef0123456789abcdef01234567'
            ),
            'deny',
        ),
        ('gh pr review 1 --approve --body "🤖 Checked the diff."', 'deny'),
        (
            (
                'gh -R example/demo api repos/example/demo/pulls/1/reviews '
                '-f event=APPROVE -f body="🤖 Checked the diff."'
            ),
            'deny',
        ),
        ('gh pr review 1 --approve --body "invalid body"', 'block'),
        ('gh pr merge --help', None),
        ('git push origin HEAD:refs/heads/20261027_demo', None),
    ],
)
def test_command_path_runs_hook_and_preserves_decision(
    monkeypatch, capsys, tmp_path, pytestconfig, tool, key, command, decision
):
    hook = pytestconfig.rootpath / 'pretool_nudge.py'
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setitem(TARGETS, 'pretool_nudge', [sys.executable, str(hook)])
    monkeypatch.setattr(sys, 'argv', ['codex_hook.py', 'PreToolUse', 'pretool_nudge'])
    payload = {
        'cwd': str(tmp_path),
        'tool_name': tool,
        'tool_input': {key: command},
        'permission_mode': 'dontAsk',
    }
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))
    main()
    captured = capsys.readouterr()
    assert not captured.err
    if decision is None:
        assert not captured.out
        return
    output = json.loads(captured.out)
    if decision == 'block':
        assert output['decision'] == 'block'
        assert 'text refused' in output['reason']
        return
    result = output['hookSpecificOutput']
    assert result['hookEventName'] == 'PreToolUse'
    assert result['permissionDecision'] == 'deny'
    assert (
        'Codex PreToolUse hooks cannot request command approval'
        in result['permissionDecisionReason']
    )
    assert command in result['permissionDecisionReason']
    assert 'Run directly' not in result['permissionDecisionReason']


def run_memory_nudge(monkeypatch, capsys, tmp_path, pytestconfig, event, **fields):
    hook = pytestconfig.rootpath / 'memory_nudge.py'
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(tmp_path / 'state'))
    monkeypatch.setitem(TARGETS, 'memory_nudge', [sys.executable, str(hook)])
    monkeypatch.setattr(sys, 'argv', ['codex_hook.py', event, 'memory_nudge'])
    payload = {'cwd': str(tmp_path), 'session_id': 'cx', **fields}
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))
    main()
    out = capsys.readouterr().out
    return json.loads(out) if out.strip() else None


def test_memory_nudge_reaches_codex_on_the_fourth_prompt_with_codex_skill_names(
    monkeypatch, capsys, tmp_path, pytestconfig
) -> None:
    (tmp_path / 'skills').mkdir()
    install_skills(monkeypatch, tmp_path / 'skills', 'learn', 'recall-memories')
    outputs = [
        run_memory_nudge(monkeypatch, capsys, tmp_path, pytestconfig, 'UserPromptSubmit')
        for _ in range(4)
    ]
    assert outputs[:3] == [None] * 3
    result = outputs[3]['hookSpecificOutput']
    assert result['hookEventName'] == 'UserPromptSubmit'
    assert '@learn' in result['additionalContext']
    assert '/learn' not in result['additionalContext']


def test_memory_nudge_reaches_codex_on_session_start_compact(
    monkeypatch, capsys, tmp_path, pytestconfig
) -> None:
    (tmp_path / 'skills').mkdir()
    install_skills(monkeypatch, tmp_path / 'skills', 'learn', 'recall-memories')
    out = run_memory_nudge(
        monkeypatch, capsys, tmp_path, pytestconfig, 'SessionStart', source='compact'
    )
    result = out['hookSpecificOutput']
    assert result['hookEventName'] == 'SessionStart'
    assert '@recall-memories' in result['additionalContext']
    assert '@learn' in result['additionalContext']
    assert '/recall-memories' not in result['additionalContext']


def test_memory_nudge_is_silent_on_session_start_startup(
    monkeypatch, capsys, tmp_path, pytestconfig
) -> None:
    out = run_memory_nudge(
        monkeypatch, capsys, tmp_path, pytestconfig, 'SessionStart', source='startup'
    )
    assert out is None


def test_memory_nudge_is_wired_for_prompt_and_compact(pytestconfig) -> None:
    hooks = json.loads((pytestconfig.rootpath / '..' / 'codex-hooks.json').read_text())['hooks']
    prompt = [h['command'] for g in hooks['UserPromptSubmit'] for h in g['hooks']]
    assert 'python3 ~/.claude/hooks/codex_hook.py UserPromptSubmit memory_nudge' in prompt
    assert 'PreCompact' not in hooks
    (group,) = hooks['SessionStart']
    assert group['matcher'] == '^compact$'
    assert [h['command'] for h in group['hooks']] == [
        'python3 ~/.claude/hooks/codex_hook.py SessionStart local',
        'python3 ~/.claude/hooks/codex_hook.py SessionStart memory_nudge',
    ]


def test_local_md_reaches_codex_unchanged_after_a_compaction(
    monkeypatch, capsys, tmp_path, pytestconfig
) -> None:
    (tmp_path / 'skills').mkdir()
    install_skills(monkeypatch, tmp_path / 'skills', 'learn')
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(tmp_path / 'state'))
    (tmp_path / 'home' / '.claude').mkdir(parents=True)
    (tmp_path / 'home' / '.claude' / 'LOCAL.md').write_text('sync to ~/learn, see /learn\n')
    monkeypatch.setitem(TARGETS, 'local', [sys.executable, str(pytestconfig.rootpath / 'local.py')])
    monkeypatch.setattr(sys, 'argv', ['codex_hook.py', 'SessionStart', 'local'])
    payload = {'cwd': str(tmp_path), 'session_id': 'cx', 'source': 'compact'}
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))
    main()
    result = json.loads(capsys.readouterr().out)['hookSpecificOutput']
    assert result['hookEventName'] == 'SessionStart'
    assert result['additionalContext'] == 'sync to ~/learn, see /learn'


def run_stop(monkeypatch, capsys, pytestconfig, repo, session, event='Stop', **extra):
    monkeypatch.setitem(TARGETS, 'stop', [sys.executable, str(pytestconfig.rootpath / 'stop.py')])
    monkeypatch.setattr(sys, 'argv', ['codex_hook.py', event, 'stop'])
    payload = {'cwd': str(repo), 'session_id': session, 'stop_hook_active': False, **extra}
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))
    main()
    out = capsys.readouterr().out
    return json.loads(out) if out.strip() else None


def test_stop_nudge_is_kept_per_codex_session(monkeypatch, capsys, tmp_path, pytestconfig) -> None:
    """Two Codex sessions stop in one dirty repo -> each gets the commit block once."""
    monkeypatch.setenv('SHIP_ROLE', 'worker-w0')
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    repo = tmp_path / 'repo'
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    (repo / 'dirty.txt').write_text('x')
    subprocess.run(['git', '-C', str(repo), 'add', 'dirty.txt'], check=True)

    first = run_stop(monkeypatch, capsys, pytestconfig, repo, 'cx-1')
    assert first['decision'] == 'block'
    assert 'Uncommitted changes' in first['reason']
    assert run_stop(monkeypatch, capsys, pytestconfig, repo, 'cx-1') is None
    assert run_stop(monkeypatch, capsys, pytestconfig, repo, 'cx-2')['decision'] == 'block'


def test_a_tool_call_of_a_codex_subagent_leaves_the_parents_stop_block(
    monkeypatch, capsys, tmp_path, pytestconfig
) -> None:
    """A Codex subagent's tool call carries its parent's session id and its own agent_id ->
    no context; the parent's Stop is still blocked on the same tree."""
    monkeypatch.setenv('SHIP_ROLE', 'worker-w0')
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    repo = tmp_path / 'repo'
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    (repo / 'dirty.txt').write_text('x')
    subprocess.run(['git', '-C', str(repo), 'add', 'dirty.txt'], check=True)

    child = run_stop(
        monkeypatch, capsys, pytestconfig, repo, 'cx-1', event='PostToolUse', agent_id='w1'
    )
    assert child is None
    parent = run_stop(monkeypatch, capsys, pytestconfig, repo, 'cx-1')
    assert parent['decision'] == 'block'
    assert 'Uncommitted changes' in parent['reason']


def test_a_hook_runs_under_the_codex_sessions_id(monkeypatch, capsys, tmp_path) -> None:
    """The adapter runs a hook for a Codex session -> the hook's environment names that
    session in CLAUDE_CODE_SESSION_ID, where kvs looks for it."""
    monkeypatch.setitem(TARGETS, 'stop', ['sh', '-c', 'printf %s "$CLAUDE_CODE_SESSION_ID"'])
    monkeypatch.setattr(sys, 'argv', ['codex_hook.py', 'Stop', 'stop'])
    payload = {'cwd': str(tmp_path), 'session_id': 'cx-9'}
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))

    main()

    assert capsys.readouterr().out == 'cx-9'
