import json
import re
import subprocess
import sys

import pytest
from caveman import LIFT
from caveman import OVERRIDE
from caveman import SCREENS
from caveman import check
from caveman import count_lines
from caveman import measure
from caveman import over
from caveman import table_widths


def words(count):
    return ' '.join('word' for _ in range(count))


OVER = words(61)
AT_CAP = words(60)
SHORT = 'Done. Run `make test`.'
KEY = re.compile(r'override with ([0-9a-f]{8})$')


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(tmp_path / 'state'))
    monkeypatch.setenv('CAVEMAN_SCREEN', 'mobile')
    settings = tmp_path / '.claude' / 'settings.json'
    settings.parent.mkdir()
    settings.write_text(json.dumps({'outputStyle': 'caveman'}))
    return tmp_path


def reason_text(out):
    return out['hookSpecificOutput']['permissionDecisionReason']


def payload(message, **extra):
    return {
        'hook_event_name': 'PreToolUse',
        'session_id': 's1',
        'tool_name': 'SendUserMessage',
        'tool_input': {'message': message, 'status': 'normal'},
        **extra,
    }


def decision(out):
    return out['hookSpecificOutput']['permissionDecision']


def denied_key(out):
    return KEY.search(out['hookSpecificOutput']['permissionDecisionReason']).group(1)


def test_cap_matches_the_skill(pytestconfig) -> None:
    skill = (pytestconfig.rootpath / '..' / 'skills' / 'caveman' / 'SKILL.md').read_text()

    for name, (cap_words, cap_lines) in SCREENS.items():
        assert f'≤{cap_words} words and ≤{cap_lines} lines on `{name}`' in skill
    assert '`CAVEMAN_SCREEN` picks the screen, `terminal` when unset' in skill
    assert 'is somewhat over the word or line ceiling' in skill
    assert f'gives that reply {LIFT}\u00d7 its tier' in skill
    assert 'A second ask in the same thread removes the budget' in skill
    assert f'`{OVERRIDE} <key>`' in skill


def test_measure_counts_words() -> None:
    assert measure('a bc\n\nd') == 3
    assert measure('  padded  ') == 1


def test_measure_skips_code_fences() -> None:
    fenced = 'x ' * 500
    assert measure(f'Run it.\n```sh\n{fenced}\n```\nDone.') == 3
    assert measure(f'Run it.\n```sh\n{fenced}\n```') == 2
    assert measure(f'Run it.\n~~~\n{fenced}\n~~~') == 2
    assert measure(f'Run it.\n  ```\n{fenced}\n  ```') == 2
    assert measure('a\n```\nx\n```\nb\n```\ny\n```\nc') == 3


@pytest.mark.parametrize('marker', ['`', '~'])
def test_long_fences_require_a_matching_closer(marker) -> None:
    opening = marker * 4
    other = '~' if marker == '`' else '`'
    for closing in opening, marker * 5:
        assert measure(f'{opening}\n{OVER}\n{closing}') == 0
    for closing in marker * 3, other * 4:
        assert measure(f'{opening}\n{OVER}\n{closing}') == 63
        assert measure(f'{opening}\n{closing}\n{OVER}\n{opening}\nDone.') == 1


def test_count_lines_skips_blank_lines_and_code_fences() -> None:
    assert count_lines('a\n\n  \nb\n- c') == 3
    assert count_lines('Run it.\n```\nx\ny\nz\n```\nDone.') == 2


def test_measure_counts_a_link_by_its_text() -> None:
    assert measure('[see this](https://example.com/' + 'x' * 200 + ')') == 2
    assert measure('[x]()') == 1


def test_a_message_within_the_ceiling_passes(home) -> None:
    assert check(payload(SHORT), home) is None
    assert check(payload(AT_CAP), home) is None


def test_a_message_over_the_word_ceiling_is_denied_with_the_count(home) -> None:
    out = check(payload(OVER), home)

    assert decision(out) == 'deny'
    assert out['hookSpecificOutput']['hookEventName'] == 'PreToolUse'
    assert reason_text(out).startswith(
        '61 words, limit 60. Cut 20 %, keep every fact; or add first line: override with '
    )


@pytest.mark.parametrize(('size', 'cut'), [(145, 20), (163, 20), (178, 25), (288, 55), (1000, 95)])
def test_the_cut_lands_under_the_ceiling(size, cut) -> None:
    assert over(size, 'words', 144) == f'{size} words, limit 144. Cut {cut} %'
    assert size * (100 - cut) / 100 <= 144


def test_a_message_over_the_line_ceiling_is_denied_with_the_count(home) -> None:
    assert check(payload('\n\n'.join(['line'] * 6)), home) is None

    out = check(payload('\n'.join(['line'] * 7)), home)

    assert reason_text(out).startswith('7 lines, limit 6. Cut ')


@pytest.mark.parametrize('name', ['terminal', 'tablet', None])
def test_the_terminal_screen_and_the_default_lift_the_ceiling(home, monkeypatch, name) -> None:
    if name:
        monkeypatch.setenv('CAVEMAN_SCREEN', name)
    else:
        monkeypatch.delenv('CAVEMAN_SCREEN')
    assert check(payload(words(144)), home) is None
    assert check(payload('\n'.join(['line'] * 16)), home) is None

    out = check(payload(words(145)), home)

    assert reason_text(out).startswith('145 words, limit 144. Cut ')
    assert reason_text(check(payload('\n'.join(['line'] * 17)), home)).startswith(
        '17 lines, limit 16. Cut '
    )


def test_the_first_key_lifts_the_terminal_ceiling_three_times(home, monkeypatch) -> None:
    monkeypatch.setenv('CAVEMAN_SCREEN', 'terminal')
    key = denied_key(check(payload(words(145)), home))
    out = check(payload(f'override with {key}\n' + words(433)), home)
    assert reason_text(out).startswith('433 words, limit 432.')


def test_the_first_key_lifts_the_line_ceiling_three_times(home) -> None:
    key = denied_key(check(payload('\n'.join(['line'] * 7)), home))
    out = check(payload(f'override with {key}\n' + '\n'.join(['line'] * 18)), home)
    assert 'updatedInput' in out['hookSpecificOutput']

    key = denied_key(check(payload('\n'.join(['line'] * 7)), home))
    out = check(payload(f'override with {key}\n' + '\n'.join(['line'] * 19)), home)
    assert reason_text(out).startswith('19 lines, limit 18.')


def test_characters_do_not_count(home) -> None:
    assert check(payload(f'{words(59)} {"x" * 5000}'), home) is None


def test_a_table_is_measured_by_its_widest_cells_not_its_source_lines() -> None:
    narrow = '| Name | Value |\n|---|---|\n| **retries** | 3 |'
    assert table_widths(narrow) == [19]
    wide = f'| a | b |\n|---|---|\n| {"x" * 40} | y |\n| z | {"w" * 34} |'
    assert max(len(line) for line in wide.split('\n')) < 80
    assert table_widths(wide) == [81]
    assert table_widths(f'```\n{wide}\n```') == []


def test_a_table_wider_than_the_terminal_is_denied(home) -> None:
    narrow = '| Name | Value |\n|---|---|\n| **retries** | 3 |'
    wide = f'| a | b |\n|---|---|\n| {"x" * 40} | y |\n| z | {"w" * 34} |'
    assert check(payload(narrow), home) is None

    out = check(payload(wide), home)

    assert decision(out) == 'deny'
    assert reason_text(out).startswith('81 table columns, limit 80.')


def test_the_denial_names_the_word_count_before_the_table(home) -> None:
    wide = f'| a | b |\n|---|---|\n| {"x" * 400} | y |'

    out = check(payload(f'{words(70)}\n\n{wide}'), home)

    assert reason_text(out).startswith('81 words, limit 60. Cut ')


def test_the_denial_names_a_key_that_passes_the_next_message_once(home) -> None:
    key = denied_key(check(payload(OVER), home))

    out = check(payload(f'override with {key}\n\n{OVER}'), home)

    assert out == {
        'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'updatedInput': {'message': OVER, 'status': 'normal'},
        }
    }
    assert decision(check(payload(f'override with {key}\n\n{OVER}'), home)) == 'deny'


def test_the_first_key_lifts_the_ceiling_to_three_times_and_no_further(home) -> None:
    out = check(
        payload(f'override with {denied_key(check(payload(OVER), home))}\n{words(180)}'), home
    )
    assert out['hookSpecificOutput']['updatedInput']['message'] == words(180)

    key = denied_key(check(payload(OVER), home))
    out = check(payload(f'override with {key}\n{words(181)}'), home)
    assert decision(out) == 'deny'
    assert reason_text(out).startswith('181 words, limit 180.')


def test_the_second_key_passes_any_length_once(home) -> None:
    long = words(1000)
    first = denied_key(check(payload(long), home))
    second = denied_key(check(payload(f'override with {first}\n{long}'), home))

    out = check(payload(f'override with {second}\n\n{long}'), home)

    assert out['hookSpecificOutput']['updatedInput'] == {'message': long, 'status': 'normal'}
    assert decision(check(payload(f'override with {second}\n{long}'), home)) == 'deny'


def test_a_second_key_line_set_above_the_first_delivers_neither(home) -> None:
    long = words(181)
    first = denied_key(check(payload(long), home))
    resent = f'override with {first}\n{long}'
    second = denied_key(check(payload(resent), home))

    out = check(payload(f'override with {second}\n{resent}'), home)

    assert out['hookSpecificOutput']['updatedInput']['message'] == long


@pytest.mark.parametrize(
    'body', ['override the default in settings.', 'override with deadbeef now']
)
def test_a_line_that_is_not_a_key_line_stays_in_the_message(home, body) -> None:
    key = denied_key(check(payload(OVER), home))

    out = check(payload(f'override with {key}\n{body}'), home)

    assert out['hookSpecificOutput']['updatedInput']['message'] == body


def test_a_denial_after_the_second_key_starts_from_the_first_ceiling(home) -> None:
    long = words(1000)
    first = denied_key(check(payload(long), home))
    second = denied_key(check(payload(f'override with {first}\n{long}'), home))
    check(payload(f'override with {second}\n{long}'), home)

    denied = check(payload(long), home)

    assert reason_text(denied).startswith('1000 words, limit 60.')


def test_a_stamp_that_holds_no_ceiling_is_no_key(home) -> None:
    stamp = home / 'state' / 'caveman-key-s1'
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text('deadbeef')

    assert decision(check(payload(f'override with deadbeef\n{OVER}'), home)) == 'deny'


def test_a_wrong_key_is_denied_and_spends_the_issued_key(home) -> None:
    key = denied_key(check(payload(OVER), home))

    assert decision(check(payload(f'override with not-the-key\n{OVER}'), home)) == 'deny'
    assert decision(check(payload(f'override with {key}\n{OVER}'), home)) == 'deny'


@pytest.mark.parametrize('body', [SHORT, '  Indented.', 'X marks it.'])
def test_a_valid_key_line_is_removed_and_the_message_kept_as_written(home, body) -> None:
    key = denied_key(check(payload(OVER), home))

    out = check(payload(f'override with {key}\n\n{body}'), home)

    assert out['hookSpecificOutput']['updatedInput']['message'] == body


def test_each_denial_issues_another_key(home) -> None:
    first = denied_key(check(payload(OVER), home))
    second = denied_key(check(payload(OVER), home))

    assert first != second
    assert decision(check(payload(f'override with {first}\n{OVER}'), home)) == 'deny'


def test_a_delivered_message_spends_the_issued_key(home) -> None:
    key = denied_key(check(payload(OVER), home))
    assert check(payload(SHORT), home) is None

    assert decision(check(payload(f'override with {key}\n{OVER}'), home)) == 'deny'


def test_an_override_line_with_no_key_issued_is_denied(home) -> None:
    assert check(payload(f'override with None\n{SHORT}'), home) is None
    assert decision(check(payload(f'override with None\n{OVER}'), home)) == 'deny'


def test_the_key_must_be_the_whole_first_line(home) -> None:
    key = denied_key(check(payload(OVER), home))
    assert decision(check(payload(f'{OVER}\noverride with {key}'), home)) == 'deny'

    key = denied_key(check(payload(OVER), home))
    assert decision(check(payload(f'override with {key} now\n{OVER}'), home)) == 'deny'


def test_sessions_hold_their_keys_apart(home) -> None:
    key = denied_key(check(payload(OVER), home))

    assert decision(check(payload(f'override with {key}\n{OVER}', session_id='s2'), home)) == 'deny'
    out = check(payload(f'override with {key}\n{OVER}'), home)
    assert out['hookSpecificOutput']['updatedInput']['message'] == OVER


@pytest.mark.parametrize(
    'data',
    [
        payload(OVER, tool_name='SendMessage'),
        payload(OVER, tool_name='Bash'),
        payload(OVER, tool_input={'message': None}),
        payload(OVER, tool_input='text'),
        {'hook_event_name': 'PreToolUse', 'tool_name': 'SendUserMessage'},
    ],
)
def test_other_tools_and_malformed_input_pass(home, data) -> None:
    assert check(data, home) is None


def test_the_hook_is_silent_under_another_output_style(home) -> None:
    settings = home / '.claude' / 'settings.json'
    for text in json.dumps({'outputStyle': 'default'}), 'not json', '[]':
        settings.write_text(text)
        assert check(payload(OVER), home) is None

    settings.unlink()
    assert check(payload(OVER), home) is None


def test_no_state_directory_means_no_denial(home, monkeypatch) -> None:
    blocker = home / 'file'
    blocker.write_text('')
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(blocker / 'state'))

    assert check(payload(OVER), home) is None


def test_a_key_that_cannot_be_stored_means_no_denial(home) -> None:
    (home / 'state' / 'caveman-key-s1').mkdir(parents=True)

    assert check(payload(OVER), home) is None


def run_hook(hook, home, stdin):
    r = subprocess.run(
        [sys.executable, str(hook)],
        input=stdin,
        capture_output=True,
        text=True,
        env={
            'HOME': str(home),
            'PATH': '/usr/bin:/bin',
            'KRONAEL_HOOK_STATE': str(home / 'state'),
            'CAVEMAN_SCREEN': 'mobile',
        },
        check=False,
    )
    assert r.returncode == 0, r.stderr
    assert r.stderr == ''
    return r.stdout


def test_the_script_denies_on_stdin_and_stays_silent_on_bad_input(home, pytestconfig) -> None:
    hook = pytestconfig.rootpath / 'caveman.py'

    denied = json.loads(run_hook(hook, home, json.dumps(payload(OVER))))
    assert decision(denied) == 'deny'
    resent = json.dumps(payload(f'override with {denied_key(denied)}\n{OVER}'))
    passed = json.loads(run_hook(hook, home, resent))
    assert passed['hookSpecificOutput']['updatedInput']['message'] == OVER
    assert run_hook(hook, home, json.dumps(payload(SHORT))) == ''
    assert run_hook(hook, home, 'not json') == ''
    assert run_hook(hook, home, '[]') == ''
    assert run_hook(hook, home, '') == ''
