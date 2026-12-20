#!/usr/bin/env python3
import json
import os
import signal
import subprocess
import sys
import time
import tomllib
from pathlib import Path


def main():
    home = Path.home()
    path = home / 'codex-reply.json'
    config = json.loads(path.read_text()) if path.exists() else {}
    args = sys.argv[1:]
    answer = Path(args[args.index('-o') + 1])
    schema = Path(args[args.index('--output-schema') + 1]) if '--output-schema' in args else None
    settings = {}
    for index, arg in enumerate(args):
        if arg == '-c':
            settings.update(tomllib.loads(args[index + 1]))
    instructions = Path(settings['model_instructions_file'])
    call = {
        'argv': args,
        'stdin': sys.stdin.read(),
        'env': {
            name: os.environ[name]
            for name in config.get('capture_env', ['CODEX_HOME'])
            if name in os.environ
        },
        'cwd': os.getcwd(),
        'files': os.listdir(),
        'file_data': {name: Path(name).read_bytes().hex() for name in os.listdir()},
        'pid': os.getpid(),
        'schema': json.loads(schema.read_text()) if schema else None,
        'instructions': instructions.read_bytes().decode('utf-8'),
    }
    with (home / 'codex-calls.jl').open('a') as stream:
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
        (home / 'codex-descendant').write_text(str(child.pid))
    time.sleep(config.get('delay', 0))
    if not config.get('missing_answer'):
        output = config.get('answer', 'because').encode('utf-8')
        answer.write_bytes(bytes(config['answer_bytes']) if 'answer_bytes' in config else output)
    events = config.get(
        'events',
        [
            {'type': 'thread.started', 'thread_id': 'test-thread'},
            {'type': 'turn.started'},
            {
                'type': 'item.completed',
                'item': {
                    'id': 'item_0',
                    'type': 'agent_message',
                    'text': 'progress is not the answer',
                },
            },
            {
                'type': 'turn.completed',
                'usage': {
                    'input_tokens': 12,
                    'cached_input_tokens': 4,
                    'cache_write_input_tokens': 2,
                    'output_tokens': 7,
                    'reasoning_output_tokens': 5,
                },
            },
        ],
    )
    stdout = config.get('stdout', '\n'.join(json.dumps(event) for event in events))
    print(config.get('stderr', ''), end='', file=sys.stderr)  # noqa: T201
    print(stdout, end='')  # noqa: T201
    sys.exit(config.get('exit', 0))


if __name__ == '__main__':
    main()
