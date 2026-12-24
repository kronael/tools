#!/usr/bin/env python3
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import suppress
from datetime import datetime
from datetime import timezone
from pathlib import Path
from threading import Timer

from lib.state import state_dir

EFFORT = {'low': 'l', 'medium': 'm', 'high': 'h', 'xhigh': 'x', 'max': 'M'}
MODEL_CODES = {'Helium': 'He'}
STATE_DIR = Path(state_dir())
TIMEOUT = 10
TAGS = {'claude': 'cl', 'codex': 'cx', 'agy': 'ag'}


def model(data):
    """'Opus 5.6' at high effort prints as 'O5.6h': family initial, version, effort letter."""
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
    if not version:
        return MODEL_CODES.get(family, family[:1]) + letter
    return f'{name}-{letter}' if letter else name


def agy_window(bucket):
    fraction = (bucket or {}).get('remaining_fraction')
    if fraction is None:
        return None
    resets = None
    if bucket.get('reset_in_seconds', True) and bucket.get('reset_time'):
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
        'rate_limits': {'seven_day': agy_window(quota.get(f'{pool}-weekly'))},
    }


def render(data):
    if data.get('product') == 'antigravity':
        data = from_agy(data)
    parts = [model(data)]
    ctx = (data.get('context_window') or {}).get('used_percentage')
    if ctx is not None:
        parts.append(f'c{int(ctx)}%')
    limits = data.get('rate_limits') or {}
    parts.append(window(limits, 'seven_day', 'w', '→%a %H:%M'))
    return ' '.join(p for p in parts if p)


def save(tool, week):
    path = STATE_DIR / f'statusline-{tool}.json'
    if not week:
        path.unlink(missing_ok=True)
        return
    pct = week['used_percentage']
    resets = week.get('resets_at')
    if not isinstance(pct, (int, float)) or not 0 <= pct <= 100:
        return
    if resets is not None and not isinstance(resets, (int, float)):
        return
    bucket = {'used_percentage': pct, 'resets_at': resets}
    text = json.dumps({'rate_limits': {'seven_day': bucket}})
    if tool == 'claude' and path.exists() and path.read_text() == text:
        return
    tmp = path.with_suffix(f'.{os.getpid()}')
    tmp.write_text(text)
    tmp.replace(path)


def run_codex():
    client = {'name': 'statusline', 'version': '1'}
    messages = [
        {'id': 1, 'method': 'initialize', 'params': {'clientInfo': client}},
        {'method': 'initialized'},
        {'id': 2, 'method': 'account/rateLimits/read'},
    ]
    with subprocess.Popen(
        ['codex', 'app-server'],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    ) as proc:
        timer = Timer(TIMEOUT, proc.kill)
        timer.start()
        try:
            for message in messages:
                print(json.dumps(message), file=proc.stdin)
            proc.stdin.flush()
            for line in proc.stdout:
                reply = json.loads(line)
                if reply.get('id') == 2:
                    limits = reply.get('result', {}).get('rateLimits') or {}
                    for key in ('primary', 'secondary'):
                        week = limits.get(key)
                        if week and week.get('windowDurationMins') == 10080:
                            return {
                                'used_percentage': week['usedPercent'],
                                'resets_at': week.get('resetsAt'),
                            }
                    return None
        finally:
            proc.kill()
            timer.cancel()
    if proc.returncode < 0:
        raise TimeoutError
    return None


def run_agy():
    result = subprocess.run(
        ['agy', '-p', '/usage', '--output-format', 'json'],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=TIMEOUT,
    )
    if result.returncode:
        return None
    data = json.loads(result.stdout)['command']['data']
    for group in data['groups']:
        for bucket in group['buckets']:
            if bucket['id'] == 'gemini-weekly':
                return agy_window(bucket)
    return None


def refresh(tool, read):
    with suppress(
        OSError, subprocess.TimeoutExpired, ValueError, TypeError, KeyError, AttributeError
    ):
        save(tool, read() if shutil.which(tool) else None)


def start_refresh(now):
    with (STATE_DIR / 'statusline-refresh').open('a+') as stamp:
        fcntl.flock(stamp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stat = os.fstat(stamp.fileno())
        if stat.st_size and now - stat.st_mtime < 300:
            return
        subprocess.Popen(
            [sys.executable, sys.argv[0], '--refresh'],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            pass_fds=(stamp.fileno(),),
            start_new_session=True,
        )
        stamp.truncate(0)
        stamp.write('1')


def brief(tool, limits, now):
    """'cx w40%': another tool's weekly plan use; a week past its reset counts as 0%."""
    bucket = limits.get('seven_day') or {}
    pct = bucket.get('used_percentage')
    if pct is None:
        return None
    if bucket.get('resets_at') and bucket['resets_at'] <= now:
        pct = 0
    return f'{TAGS[tool]} w{int(pct)}%'


def peer(tool, now):
    path = STATE_DIR / f'statusline-{tool}.json'
    try:
        if tool != 'claude' and (not shutil.which(tool) or now - path.stat().st_mtime >= 3600):
            return None
        return brief(tool, json.loads(path.read_text())['rate_limits'], now)
    except (OSError, AttributeError, KeyError, TypeError, ValueError):
        return None


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}
    data = data if isinstance(data, dict) else {}
    tool = 'agy' if data.get('product') == 'antigravity' else 'claude'
    now = time.time()
    parts = [render(data)]
    parts.extend(peer(t, now) for t in TAGS if t != tool)
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        week = (data.get('rate_limits') or {}).get('seven_day')
        if tool == 'claude' and week and week.get('used_percentage') is not None:
            save(tool, week)
        start_refresh(now)
    except (OSError, ValueError):
        pass
    line = ' '.join(p for p in parts if p)
    print(line + ' used' if '%' in line else line)


if __name__ == '__main__':
    if sys.argv[1:] == ['--refresh']:
        refresh('codex', run_codex)
        refresh('agy', run_agy)
    else:
        main()
