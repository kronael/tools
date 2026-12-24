# pyright: basic
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from datetime import timezone

import pytest
from statusline import render

RESETS = 1738857600
FULL = {
    'model': {'display_name': 'Opus 5.6'},
    'effort': {'level': 'xhigh'},
    'context_window': {'used_percentage': 23.9},
    'rate_limits': {
        'five_hour': {'used_percentage': 7.2, 'resets_at': RESETS},
        'seven_day': {'used_percentage': 41.6, 'resets_at': RESETS},
    },
}


def local(fmt: str) -> str:
    return datetime.fromtimestamp(RESETS, tz=timezone.utc).astimezone().strftime(fmt)


def test_the_line_is_model_context_and_week() -> None:
    """Model initial and version, whole percents and the weekly reset; the 5-hour window is left out."""
    assert render(FULL) == f'O5.6x c23% w41%→{local("%a %H:%M")}'


def test_low_weekly_usage_still_shows() -> None:
    """A 1% weekly use is shown, not hidden until the limit is near."""
    data = {'rate_limits': {'seven_day': {'used_percentage': 1.0}}}
    assert render(data) == 'w1%'


def test_missing_rate_limits_leave_the_rest() -> None:
    """Before the first API response, rate_limits is absent: model and context remain."""
    data = {'model': {'display_name': 'Opus'}, 'context_window': {'used_percentage': None}}
    assert render(data) == 'O'


AGY_RESET = '2026-01-10T08:00:00Z'
AGY_WEEK_RESET = '2026-01-14T18:00:00Z'
AGY = {
    'cwd': '/work',
    'model': {'id': 'Gemini Helium (Low)', 'display_name': 'Gemini Helium (Low)', 'effort': 'low'},
    'context_window': {'used_percentage': 12.5},
    'product': 'antigravity',
    'quota': {
        '3p-5h': {
            'remaining_fraction': 1,
            'reset_time': '1970-01-01T00:00:00Z',
            'reset_in_seconds': 0,
        },
        '3p-weekly': {'remaining_fraction': 0.5, 'reset_time': AGY_RESET, 'reset_in_seconds': 60},
        'gemini-5h': {
            'remaining_fraction': 0.75,
            'reset_time': AGY_RESET,
            'reset_in_seconds': 3600,
        },
        'gemini-weekly': {
            'remaining_fraction': 0.4,
            'reset_time': AGY_WEEK_RESET,
            'reset_in_seconds': 400000,
        },
    },
}


def agy_local(iso: str, fmt: str) -> str:
    return datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone().strftime(fmt)


def agy_with(display_name, effort=None, **extra):
    model = {'display_name': display_name}
    if effort:
        model['effort'] = effort
    return {**AGY, 'model': model, **extra}


def test_agy_payload_renders_like_claude() -> None:
    """Gemini model: short model code plus effort letter, quota from the gemini buckets."""
    assert render(AGY) == (f'Hel c12% w60%→{agy_local(AGY_WEEK_RESET, "%a %H:%M")}')


def test_agy_claude_model_uses_claude_label_and_3p_buckets() -> None:
    line = render(agy_with('Claude Opus 5.5 (High)', 'high'))
    assert line.startswith('O5.5h c12% w50%→')


def test_agy_label_abbreviates_single_word_models() -> None:
    assert render(agy_with('Gemini Neon (XHigh)', 'xhigh')).startswith('Nx ')
    assert render(agy_with('Gemini Carbon (High)', 'high')).startswith('Ch ')
    assert render(agy_with('Gemini Hydrogen (Low)', 'low')).startswith('Hl ')
    assert render(agy_with('Orchestrator (Neon)')).startswith('Orchestrator (Neon) ')


def test_agy_zero_reset_prints_no_time_and_missing_bucket_nothing() -> None:
    quota = {'gemini-weekly': {'remaining_fraction': 0.5, 'reset_in_seconds': 0}}
    assert render(agy_with('Gemini Neon (High)', 'high', quota=quota)) == 'Nh c12% w50%'


def test_agy_quota_used_survives_float_subtraction() -> None:
    """1 - 0.8 is 0.19999… in floats; the line shows 20%, not 19%."""
    quota = {'gemini-weekly': {'remaining_fraction': 0.8, 'reset_in_seconds': 0}}
    assert render(agy_with('Gemini Neon (High)', 'high', quota=quota)) == 'Nh c12% w20%'


def test_agy_without_model_or_quota_still_prints() -> None:
    assert render({'product': 'antigravity', 'model': None}) == ''
    assert render({'product': 'antigravity'}) == ''


def stub(tmp_path, name, body):
    path = tmp_path / name
    path.write_text(f'#!{sys.executable}\n' + body)
    path.chmod(0o700)


CODEX = """
import json, sys
assert sys.argv[1:] == ['app-server']
init, ready, read = [json.loads(input()) for _ in range(3)]
assert init['method'] == 'initialize'
assert ready['method'] == 'initialized'
assert read['method'] == 'account/rateLimits/read'
print(json.dumps({'id': init['id'], 'result': {}}))
week = {'windowDurationMins': 10080, 'usedPercent': 43, 'resetsAt': 4102444800}
limits = {'primary': {'windowDurationMins': 300, 'usedPercent': 90}, 'secondary': week}
print(json.dumps({'id': read['id'], 'result': {'rateLimits': limits}}), flush=True)
sys.stdin.read()
"""
USAGE = """
import json, sys
assert sys.argv[1:] == ['-p', '/usage', '--output-format', 'json']
bucket = {'id': 'gemini-weekly', 'remaining_fraction': 0.08, 'reset_time': '2100-01-01T00:00:00Z'}
groups = [{'buckets': []}, {'buckets': [{'id': '3p-weekly'}, bucket]}]
print(json.dumps({'command': {'data': {'groups': groups}}}))
"""


@pytest.fixture
def state(tmp_path, monkeypatch, pytestconfig):
    root = pytestconfig.rootpath
    monkeypatch.chdir(root / 'hooks' if (root / 'hooks').is_dir() else root)
    monkeypatch.setenv('PATH', str(tmp_path))
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('CODEX_HOME', str(tmp_path))
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(tmp_path / 'state'))
    return tmp_path / 'state'


def line(payload=None):
    return subprocess.check_output(
        [sys.executable, 'statusline.py'],
        input=json.dumps(payload or {}),
        text=True,
        timeout=2,
    ).strip()


def wait_for(path):
    for _ in range(150):
        if path.exists():
            return
        time.sleep(0.02)
    pytest.fail(f'missing {path.name}')


def test_two_sessions_share_one_slow_refresh(tmp_path, state) -> None:
    day = tmp_path / 'sessions' / '2026' / '01' / '09'
    day.mkdir(parents=True)
    old = {'primary': {'used_percent': 20, 'window_minutes': 10080}}
    (day / 'rollout-a.jsonl').write_text(json.dumps({'payload': {'rate_limits': old}}))
    calls = tmp_path / 'calls'
    release = tmp_path / 'release'
    stub(
        tmp_path,
        'codex',
        f"""
import time, pathlib
with open({str(calls)!r}, 'a') as f:
    f.write('x')
for _ in range(300):
    if pathlib.Path({str(release)!r}).exists():
        break
    time.sleep(0.02)
"""
        + CODEX,
    )
    stub(tmp_path, 'agy', USAGE)
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(line, [{}, {}])) == ['', '']
    wait_for(calls)
    stamp = state / 'statusline-refresh'
    os.utime(stamp, (1, 1))
    assert line() == ''
    assert stamp.stat().st_mtime == 1
    stamp.touch()
    release.touch()
    wait_for(state / 'statusline-agy.json')
    assert (
        line({'rate_limits': {'seven_day': {'used_percentage': 9}}}) == 'w9% cx w43% ag w92% used'
    )
    assert line(AGY).endswith(' cl w9% cx w43% used')
    assert line().endswith('cx w43% ag w92% used')
    assert line(AGY).endswith(' cl w9% cx w43% used')
    assert calls.read_text() == 'x'
    for tool, pct in [('agy', 92), ('codex', 43)]:
        saved = json.loads((state / f'statusline-{tool}.json').read_text())
        assert saved == {
            'rate_limits': {'seven_day': {'used_percentage': pct, 'resets_at': 4102444800}}
        }
    os.utime(stamp, (1, 1))
    (state / 'statusline-agy.json').unlink()
    assert line() == 'cx w43% used'
    wait_for(state / 'statusline-agy.json')
    assert calls.read_text() == 'xx'


def test_failure_cannot_renew_expired_usage(tmp_path, state) -> None:
    stub(tmp_path, 'codex', 'raise SystemExit(1)')
    stub(tmp_path, 'agy', USAGE)
    state.mkdir()
    path = state / 'statusline-codex.json'
    path.write_text('{"rate_limits":{"seven_day":{"used_percentage":70}}}')
    os.utime(path, (1, 1))
    assert line() == ''
    wait_for(state / 'statusline-agy.json')
    assert line() == 'ag w92% used'


def test_signed_out_and_missing_tools_drop_saved_usage(tmp_path, state) -> None:
    stub(tmp_path, 'codex', """print('{"id":2,"error":{"message":"Not signed in"}}')""")
    state.mkdir()
    for name in ['agy', 'codex']:
        (state / f'statusline-{name}.json').write_text(
            '{"rate_limits":{"seven_day":{"used_percentage":30}}}'
        )
    assert line() == 'cx w30% used'
    for _ in range(150):
        if not (state / 'statusline-codex.json').exists():
            break
        time.sleep(0.02)
    assert line() == ''


def test_past_reset_and_bad_peer_data(state, tmp_path) -> None:
    stub(tmp_path, 'codex', CODEX)
    stub(tmp_path, 'agy', USAGE)
    state.mkdir()
    (state / 'statusline-refresh').write_text('1')
    (state / 'statusline-agy.json').write_text('{"rate_limits":{"seven_day":"x"}}')
    (state / 'statusline-codex.json').write_text(
        '{"rate_limits":{"seven_day":{"used_percentage":80,"resets_at":1}}}'
    )
    assert line() == 'cx w0% used'
