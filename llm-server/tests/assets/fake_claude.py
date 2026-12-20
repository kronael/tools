#!/usr/bin/env python3
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def main():
    home = Path.home()
    path = home / 'reply.json'
    config = json.loads(path.read_text()) if path.exists() else {}
    prompt = sys.stdin.read()
    call = {
        'argv': sys.argv[1:],
        'stdin': prompt,
        'env': {
            name: os.environ[name]
            for name in config.get(
                'capture_env',
                ['CLAUDE_CODE_OAUTH_TOKEN', 'CLAUDE_CODE_MAX_OUTPUT_TOKENS'],
            )
            if name in os.environ
        },
        'cwd': os.getcwd(),
        'files': os.listdir(),
        'file_data': {name: Path(name).read_bytes().hex() for name in os.listdir()},
        'system_file': (
            Path(sys.argv[sys.argv.index('--system-prompt-file') + 1]).read_text()
            if '--system-prompt-file' in sys.argv
            else None
        ),
        'pid': os.getpid(),
    }
    with (home / 'calls.jl').open('a') as stream:
        stream.write(json.dumps(call) + '\n')
    if config.get('ignore_term'):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    if config.get('descendant'):
        signal.signal(signal.SIGCHLD, signal.SIG_IGN)
        child = subprocess.Popen(  # noqa: S603 -- fixed test child command
            [
                sys.executable,
                '-c',
                'import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)',
            ]
        )
        (home / 'descendant').write_text(str(child.pid))
        if config.get('exit_after_spawn'):
            os._exit(0)
    time.sleep(config.get('delay', 0))
    result = {
        'type': 'result',
        'subtype': 'success',
        'is_error': False,
        'num_turns': 1,
        'stop_reason': 'end_turn',
        'terminal_reason': 'completed',
        'result': 'because',
        'structured_output': {'answer': 4},
    }
    if '--json-schema' in sys.argv:
        result['stop_reason'] = 'tool_use'
    result.update(config.get('response', {}))
    print(config.get('stderr', ''), end='', file=sys.stderr)  # noqa: T201
    print(config.get('stdout', json.dumps(result)), end='')  # noqa: T201
    sys.exit(config.get('exit', 0))


if __name__ == '__main__':
    main()
