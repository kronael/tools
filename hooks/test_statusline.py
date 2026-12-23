# pyright: basic
import io
import json
from datetime import datetime
from datetime import timezone

import statusline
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


def run_main(monkeypatch, capsys, tmp_path, payload):
    monkeypatch.setattr(statusline, 'STATE_DIR', tmp_path / 'state')
    monkeypatch.setattr(statusline, 'CODEX_SESSIONS', tmp_path / 'sessions')
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(payload)))
    statusline.main()
    return capsys.readouterr().out.strip()


def codex_log(tmp_path, record):
    day = tmp_path / 'sessions' / '2026' / '01' / '09'
    day.mkdir(parents=True)
    lines = [{'type': 'event_msg', 'payload': {'type': 'token_count', 'rate_limits': record}}]
    (day / 'rollout-a.jsonl').write_text('\n'.join(json.dumps(x) for x in lines) + '\n')


def test_each_tool_line_shows_the_other_tools_plans(monkeypatch, capsys, tmp_path) -> None:
    """agy saves its quota; Claude's line then carries it, with Codex's from its session log."""
    future = 4102444800
    codex_log(
        tmp_path, {'primary': {'used_percent': 20.0, 'window_minutes': 10080, 'resets_at': future}}
    )
    agy = {**AGY, 'quota': {'gemini-weekly': {'remaining_fraction': 0.75, 'reset_in_seconds': 0}}}
    assert run_main(monkeypatch, capsys, tmp_path, agy) == 'Hel c12% w25% cx w20%'
    claude = {
        'model': {'display_name': 'Opus 5.6'},
        'rate_limits': {'five_hour': {'used_percentage': 9}, 'seven_day': {'used_percentage': 30}},
    }
    assert run_main(monkeypatch, capsys, tmp_path, claude) == 'O5.6 w30% cx w20% ag w25%'
    assert run_main(monkeypatch, capsys, tmp_path, agy) == 'Hel c12% w25% cl w30% cx w20%'


def test_a_window_past_its_reset_shows_zero(monkeypatch, capsys, tmp_path) -> None:
    codex_log(
        tmp_path, {'primary': {'used_percent': 80.0, 'window_minutes': 10080, 'resets_at': 1}}
    )
    assert run_main(monkeypatch, capsys, tmp_path, {}) == 'cx w0%'


def test_bad_peer_data_drops_only_that_field(monkeypatch, capsys, tmp_path) -> None:
    (tmp_path / 'state').mkdir()
    (tmp_path / 'state' / 'statusline-agy.json').write_text('{"rate_limits": {"seven_day": "x"}}')
    codex_log(
        tmp_path, {'limit_id': 'other', 'primary': {'used_percent': 99.0, 'window_minutes': 10080}}
    )
    claude = {
        'model': {'display_name': 'Opus 5.6'},
        'rate_limits': {'seven_day': {'used_percentage': 9}},
    }
    assert run_main(monkeypatch, capsys, tmp_path, claude) == 'O5.6 w9%'


def test_agy_saves_its_gemini_pool_under_any_model(monkeypatch, capsys, tmp_path) -> None:
    agy = agy_with('Claude Opus 5.5 (High)', 'high')
    run_main(monkeypatch, capsys, tmp_path, agy)
    saved = json.loads((tmp_path / 'state' / 'statusline-agy.json').read_text())
    assert saved['rate_limits']['seven_day']['used_percentage'] == 60


def test_a_payload_without_a_week_keeps_the_saved_week(monkeypatch, capsys, tmp_path) -> None:
    """A startup or five-hour-only payload must not blank another tool's weekly field."""
    agy = {**AGY, 'quota': {'gemini-weekly': {'remaining_fraction': 0.25, 'reset_in_seconds': 0}}}
    run_main(monkeypatch, capsys, tmp_path, agy)
    run_main(
        monkeypatch, capsys, tmp_path, {**AGY, 'quota': {'gemini-5h': {'remaining_fraction': 0.5}}}
    )
    claude = {'rate_limits': {'seven_day': {'used_percentage': 9}}}
    run_main(monkeypatch, capsys, tmp_path, claude)
    run_main(monkeypatch, capsys, tmp_path, {'rate_limits': {'five_hour': {'used_percentage': 3}}})
    assert run_main(monkeypatch, capsys, tmp_path, {}) == 'ag w75%'
    no_week = {**AGY, 'quota': {}}
    assert run_main(monkeypatch, capsys, tmp_path, no_week).endswith(' cl w9%')


def test_codex_takes_only_the_week_window(monkeypatch, capsys, tmp_path) -> None:
    week = {'used_percent': 20.0, 'window_minutes': 10080}
    codex_log(
        tmp_path, {'primary': week, 'secondary': {'used_percent': 80.0, 'window_minutes': 43200}}
    )
    assert run_main(monkeypatch, capsys, tmp_path, {}) == 'cx w20%'
