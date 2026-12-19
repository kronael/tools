#!/usr/bin/env python3
import json
import os
import re
import sys
import time
from datetime import datetime
from datetime import timezone
from pathlib import Path

EFFORT = {'low': 'l', 'medium': 'm', 'high': 'h', 'xhigh': 'x', 'max': 'M'}
STATE_DIR = Path.home() / '.claude' / 'state'
CODEX_SESSIONS = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'sessions'
TAGS = {'claude': 'cl', 'codex': 'cx', 'agy': 'ag'}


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


def own_limits(data):
    """The rendering tool's name and its plan limits; agy's are its Gemini pool, whatever model runs."""
    if data.get('product') == 'antigravity':
        quota = data.get('quota') or {}
        return 'agy', {
            'five_hour': agy_window(quota, 'gemini-5h'),
            'seven_day': agy_window(quota, 'gemini-weekly'),
        }
    return 'claude', data.get('rate_limits') or {}


def save(tool, limits):
    """Keep the tool's limits for the other tools' lines; skip the write when nothing changed."""
    limits = {k: v for k, v in limits.items() if v and v.get('used_percentage') is not None}
    if not limits:
        return
    path = STATE_DIR / f'statusline-{tool}.json'
    text = json.dumps({'rate_limits': limits}, sort_keys=True)
    try:
        if path.is_file() and path.read_bytes() == text.encode():
            return
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f'{path.name}.{os.getpid()}')
        tmp.write_text(text)
        os.replace(tmp, path)
    except OSError:
        pass


def saved(tool):
    try:
        return (
            json.loads((STATE_DIR / f'statusline-{tool}.json').read_text()).get('rate_limits') or {}
        )
    except (OSError, ValueError, AttributeError):
        return {}


def codex_limits():
    """Codex has no status line command: read the last rate_limits record of its newest session log."""
    for day in newest_days(CODEX_SESSIONS, 2):
        logs = sorted(day.glob('rollout-*.jsonl'), key=mtime, reverse=True)
        for log in logs[:3]:
            try:
                with log.open('rb') as f:
                    f.seek(max(0, f.seek(0, 2) - 262144))
                    lines = f.read().decode(errors='replace').splitlines()
            except OSError:
                continue
            for line in reversed(lines):
                if '"rate_limits"' not in line:
                    continue
                try:
                    found = json.loads(line)['payload']['rate_limits']
                except (ValueError, KeyError, TypeError):
                    continue
                if isinstance(found, dict) and found.get('limit_id') in (None, 'codex'):
                    return codex_windows(found)
    return {}


def mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return 0


def newest_days(root, count):
    """The newest `count` YYYY/MM/DD directories, walking down from the newest year."""
    days = []

    def walk(path, depth):
        try:
            names = sorted((n for n in os.listdir(path) if n.isdigit()), reverse=True)
        except OSError:
            return
        for name in names:
            if len(days) >= count:
                return
            if depth == 2:
                days.append(path / name)
            else:
                walk(path / name, depth + 1)

    walk(root, 0)
    return days


def codex_windows(found):
    limits = {}
    for bucket in (found.get('primary'), found.get('secondary')):
        if not bucket or bucket.get('used_percent') is None:
            continue
        key = 'five_hour' if (bucket.get('window_minutes') or 0) <= 300 else 'seven_day'
        limits[key] = {
            'used_percentage': bucket['used_percent'],
            'resets_at': bucket.get('resets_at'),
        }
    return limits


def brief(tool, limits, now):
    """'cx 5h3% w40%': another tool's plan used; a window past its reset counts as 0%."""
    parts = []
    for key, label in ('five_hour', '5h'), ('seven_day', 'w'):
        bucket = limits.get(key) or {}
        pct = bucket.get('used_percentage')
        if pct is None:
            continue
        if bucket.get('resets_at') and bucket['resets_at'] <= now:
            pct = 0
        parts.append(f'{label}{int(pct)}%')
    return f'{TAGS[tool]} ' + ' '.join(parts) if parts else None


def peer(other, now):
    """One other tool's field; its bad or missing data drops only this field."""
    found = codex_limits() if other == 'codex' else saved(other)
    try:
        return brief(other, found, now)
    except (AttributeError, TypeError, ValueError):
        return None


def others(tool, now):
    return [b for t in TAGS if t != tool for b in [peer(t, now)] if b]


def main():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    line = render(data)
    try:
        tool, limits = own_limits(data)
        save(tool, limits)
        extra = others(tool, time.time())
    except Exception:
        extra = []
    print(' · '.join(p for p in [line, *extra] if p))


if __name__ == '__main__':
    main()
