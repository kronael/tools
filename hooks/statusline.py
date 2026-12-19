#!/usr/bin/env python3
import json
import re
import sys
from datetime import datetime
from datetime import timezone

EFFORT = {'low': 'l', 'medium': 'm', 'high': 'h', 'xhigh': 'x', 'max': 'M'}


def model(data):
    """'Opus 5.5' at high effort prints as 'O5.5h': family initial, version, effort letter."""
    if 'label' in data:
        return data['label']
    name = (data.get('model') or {}).get('display_name') or ''
    family, _, version = name.partition(' ')
    return family[:1] + version + EFFORT.get((data.get('effort') or {}).get('level'), '')


def window(limits, key, label, when):
    pct = (limits.get(key) or {}).get('used_percentage')
    if pct is None:
        return None
    text = f'{label}{int(pct)}%'
    resets = limits[key].get('resets_at')
    if resets:
        text += datetime.fromtimestamp(resets, tz=timezone.utc).astimezone().strftime(when)
    return text


def agy_label(model, effort):
    name = re.sub(r'^(Gemini|Claude) ', '', (model or {}).get('display_name') or '')
    if effort:
        name = re.sub(r' \([^)]*\)$', '', name)
    letter = EFFORT.get(effort, '')
    family, _, version = name.partition(' ')
    if version[:1].isdigit():
        return family[:1] + version + letter
    return f'{name}-{letter}' if letter else name


def agy_window(quota, key):
    bucket = quota.get(key) or {}
    fraction = bucket.get('remaining_fraction')
    if fraction is None:
        return None
    resets = None
    if bucket.get('reset_in_seconds') and bucket.get('reset_time'):
        resets = datetime.fromisoformat(bucket['reset_time'].replace('Z', '+00:00')).timestamp()
    return {'used_percentage': round((1 - fraction) * 100, 6), 'resets_at': resets}


def from_agy(data):
    model = data.get('model') or {}
    name = model.get('display_name') or ''
    pool = '3p' if name and not name.startswith(('Gemini ', 'Orchestrator')) else 'gemini'
    quota = data.get('quota') or {}
    return {
        'label': agy_label(model, model.get('effort')),
        'context_window': data.get('context_window'),
        'rate_limits': {
            'five_hour': agy_window(quota, f'{pool}-5h'),
            'seven_day': agy_window(quota, f'{pool}-weekly'),
        },
    }


def render(data):
    if data.get('product') == 'antigravity':
        data = from_agy(data)
    parts = [model(data)]
    ctx = (data.get('context_window') or {}).get('used_percentage')
    if ctx is not None:
        parts.append(f'c{int(ctx)}%')
    limits = data.get('rate_limits') or {}
    for key, label, when in ('five_hour', '5h', ' → %H:%M'), ('seven_day', 'w', ' → %a %-d. %H:%M'):
        text = window(limits, key, label, when)
        if text:
            parts.append(text)
    return ' · '.join(p for p in parts if p)


def main():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        data = {}
    print(render(data if isinstance(data, dict) else {}))


if __name__ == '__main__':
    main()
