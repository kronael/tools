import io
import json
import re

import pytest
from local import main


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(tmp_path / 'state'))
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    (tmp_path / 'home' / '.claude').mkdir(parents=True)
    (tmp_path / 'home' / '.claude' / 'LOCAL.md').write_text('# LOCAL.md\n\nsync paths\n')


def run(monkeypatch, capsys, stdin):
    monkeypatch.setattr('sys.stdin', io.StringIO(stdin))
    with pytest.raises(SystemExit) as exit_info:
        main()
    return exit_info.value.code, capsys.readouterr().out.strip()


def payload(event, prompt, tmp_path, **extra):
    return json.dumps(
        {
            'hook_event_name': event,
            'prompt': prompt,
            'session_id': 'sess',
            'cwd': str(tmp_path),
            **extra,
        }
    )


def test_first_prompt_gives_the_model_local_md_only(monkeypatch, capsys, tmp_path) -> None:
    code, out = run(monkeypatch, capsys, payload('UserPromptSubmit', 'continue', tmp_path))
    assert code == 0
    emitted = json.loads(out)
    assert set(emitted) == {'hookSpecificOutput'}
    assert emitted['hookSpecificOutput']['hookEventName'] == 'UserPromptSubmit'
    assert emitted['hookSpecificOutput']['additionalContext'] == '# LOCAL.md\n\nsync paths'


def test_later_prompts_are_silent(monkeypatch, capsys, tmp_path) -> None:
    run(monkeypatch, capsys, payload('UserPromptSubmit', 'start', tmp_path))
    for prompt in ('continue', 'recap', 'where were we'):
        assert run(monkeypatch, capsys, payload('UserPromptSubmit', prompt, tmp_path)) == (0, '')


def test_every_compaction_gives_the_model_local_md_again(monkeypatch, capsys, tmp_path) -> None:
    run(monkeypatch, capsys, payload('UserPromptSubmit', 'start', tmp_path))
    for _ in range(2):
        stdin = payload('SessionStart', '', tmp_path, source='compact')
        code, out = run(monkeypatch, capsys, stdin)
        assert code == 0
        assert json.loads(out) == {
            'hookSpecificOutput': {
                'hookEventName': 'SessionStart',
                'additionalContext': '# LOCAL.md\n\nsync paths',
            }
        }


@pytest.mark.parametrize(
    ('event', 'extra'),
    [
        ('SessionStart', {'source': 'startup'}),
        ('SessionStart', {'source': 'resume'}),
        ('PreCompact', {'trigger': 'auto'}),
    ],
)
def test_other_events_are_silent_after_the_first_prompt(
    monkeypatch, capsys, tmp_path, event, extra
) -> None:
    run(monkeypatch, capsys, payload('UserPromptSubmit', 'start', tmp_path))
    assert run(monkeypatch, capsys, payload(event, '', tmp_path, **extra)) == (0, '')


def test_settings_wire_local_md_and_only_scripts_that_exist(pytestconfig) -> None:
    hooks_dir = pytestconfig.rootpath
    text = (hooks_dir / '..' / 'settings-recommended.json').read_text()
    hooks = json.loads(text)['hooks']
    (group,) = hooks['SessionStart']
    assert group['matcher'] == 'compact'
    assert group['hooks'][0]['command'] == 'python3 ~/.claude/hooks/local.py'
    # A PreCompact hook that exits 2, as `python3 <missing file>` does, blocks compaction.
    assert 'PreCompact' not in hooks
    scripts = re.findall(r'~/\.claude/hooks/([\w./-]+)', text)
    assert [name for name in scripts if not (hooks_dir / name).is_file()] == []


@pytest.mark.parametrize('stdin', ['[]', '"continue"', '42', 'null', '{bad', ''])
def test_payload_that_is_not_a_dict_exits_quietly(monkeypatch, capsys, stdin) -> None:
    assert run(monkeypatch, capsys, stdin) == (0, '')
