# pyright: basic
from datetime import datetime
from datetime import timezone

from statusline import render

RESETS = 1738857600
FULL = {
    'model': {'display_name': 'Opus 5.5'},
    'effort': {'level': 'xhigh'},
    'context_window': {'used_percentage': 23.9},
    'rate_limits': {
        'five_hour': {'used_percentage': 7.2, 'resets_at': RESETS},
        'seven_day': {'used_percentage': 41.6, 'resets_at': RESETS},
    },
}


def local(fmt: str) -> str:
    return datetime.fromtimestamp(RESETS, tz=timezone.utc).astimezone().strftime(fmt)


def test_the_line_is_model_context_five_hour_and_week() -> None:
    """Every field in a compact line: model initial and version, whole percents, reset times."""
    assert (
        render(FULL) == f'O5.5x · c23% · 5h7% → {local("%H:%M")} · w41% → {local("%a %-d. %H:%M")}'
    )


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
    """Gemini model: effort letter after a hyphen, quota used from the gemini buckets."""
    assert render(AGY) == (
        f'Helium-l · c12% · 5h25% → {agy_local(AGY_RESET, "%H:%M")}'
        f' · w60% → {agy_local(AGY_WEEK_RESET, "%a %-d. %H:%M")}'
    )


def test_agy_claude_model_uses_claude_label_and_3p_buckets() -> None:
    line = render(agy_with('Claude Opus 5.5 (High)', 'high'))
    assert line.startswith('O5.5h · c12% · 5h0% · w50% → ')


def test_agy_label_keeps_a_non_version_name_whole() -> None:
    assert render(agy_with('Gemini Neon (XHigh)', 'xhigh')).startswith('Neon-x · ')
    assert render(agy_with('Orchestrator (Neon)')).startswith('Orchestrator (Neon) · ')


def test_agy_zero_reset_prints_no_time_and_missing_bucket_nothing() -> None:
    quota = {'gemini-5h': {'remaining_fraction': 0.5, 'reset_in_seconds': 0}}
    assert render(agy_with('Gemini Neon (High)', 'high', quota=quota)) == 'Neon-h · c12% · 5h50%'


def test_agy_quota_used_survives_float_subtraction() -> None:
    """1 - 0.8 is 0.19999… in floats; the line shows 20%, not 19%."""
    quota = {'gemini-5h': {'remaining_fraction': 0.8, 'reset_in_seconds': 0}}
    assert render(agy_with('Gemini Neon (High)', 'high', quota=quota)) == 'Neon-h · c12% · 5h20%'


def test_agy_without_model_or_quota_still_prints() -> None:
    assert render({'product': 'antigravity', 'model': None}) == ''
    assert render({'product': 'antigravity'}) == ''
