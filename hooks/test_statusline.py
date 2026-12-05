# pyright: basic
import re
from datetime import datetime
from datetime import timezone
from pathlib import Path

import tomllib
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


def test_codex_bridge_configures_the_four_native_footer_items() -> None:
    """Shipped and documented fields match."""
    reference = Path('../kronael/sync/reference.md')
    bridge = reference.read_text().split('## Codex bridge (step 6)\n', 1)[1]
    bridge = bridge.split('\n## ', 1)[0]
    fences = re.findall(r'```toml\n(.*?)```', bridge, re.DOTALL)
    assert len(fences) == 1, 'Expected one canonical Codex bridge TOML fence'
    config = Path('../codex/config.toml')
    assert tomllib.loads(config.read_text()) == tomllib.loads(fences[0])
    assert tomllib.loads(fences[0]) == {
        'model': 'gpt-6.2-sol',
        'model_reasoning_effort': 'high',
        'check_for_update_on_startup': False,
        'analytics': {'enabled': False},
        'feedback': {'enabled': False},
        'features': {'goals': False, 'daemon_auto_start': False},
        'tools': {'update_plan': {'enabled': True}},
        'tui': {
            'status_line': [
                'model-name',
                'context-used',
                'five-hour-limit',
                'weekly-limit',
            ],
        },
    }
