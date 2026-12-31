#!/usr/bin/env python3
"""Score the commit at HEAD and say what an evolve run does next."""

import argparse
import contextlib
import json
import math
import os
import signal
import sqlite3
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

LADDER = 3
RESETS = 2
SCHEMA = """create table if not exists scores (
    hash text not null,
    score real,
    error text,
    seconds real not null,
    at real not null,
    scorer text not null
)"""
TRIES = """select hash, min(at) as at,
    case when count(error) = 0 then avg(score) end as score
from scores where error is null or error not like 'no score after%' group by hash order by min(at), min(rowid)"""


class RunError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Run:
    name: str
    scorer: list[str]
    locked: list[str]
    timeout_minutes: float
    tries: int
    min_gain: float


@dataclass(frozen=True, slots=True)
class Try:
    hash: str
    score: float | None
    at: float


def run_git(*args: str) -> str:
    done = subprocess.run(['git', *args], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RunError(f'git {args[0]}: {done.stderr.strip()}')
    return done.stdout.strip()


def is_ancestor(old: str, new: str) -> bool:
    args = ['git', 'merge-base', '--is-ancestor', old, new]
    return subprocess.run(args, capture_output=True, check=False).returncode == 0


def load_run(directory: Path) -> Run:
    with (directory / 'run.toml').open('rb') as file:
        return Run(name=directory.name, **tomllib.load(file))


def read_tries(db: sqlite3.Connection) -> list[Try]:
    return [Try(**row) for row in db.execute(TRIES)]


def read_start(db: sqlite3.Connection) -> Try | None:
    """The first commit of the run, also when its scores timed out."""
    row = db.execute('select hash, score, at from scores order by rowid limit 1').fetchone()
    if not row:
        return None
    return Try(**row)


def find_best(tries: list[Try]) -> int:
    scores = [-math.inf if one.score is None else one.score for one in tries]
    return scores.index(max(scores))


def run_scorer(run: Run, output: Path) -> tuple[float | None, str | None]:
    """The scorer writes to `output`.out and `output`.err, which stay whatever happens to it."""
    output.parent.mkdir(exist_ok=True)
    out, err = Path(f'{output}.out'), Path(f'{output}.err')
    with out.open('wb') as stdout, err.open('wb') as stderr:
        scorer = subprocess.Popen(run.scorer, stdout=stdout, stderr=stderr, process_group=0)
    try:
        code = scorer.wait(run.timeout_minutes * 60)
    except subprocess.TimeoutExpired:
        load = os.getloadavg()[0]
        return None, f'no score after {run.timeout_minutes:g} minutes at load {load:.0f}'
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(scorer.pid, signal.SIGKILL)
        scorer.wait()
    if code != 0:
        return None, f'exit {code}: {err.read_text(errors="replace").strip()[-500:]}'
    lines = out.read_text(errors='replace').split('\n')
    last = next((line for line in reversed(lines) if line.strip()), '')
    try:
        score = float(last)
    except ValueError:
        return None, f'the last line is no number: {last[:200]}'
    if not math.isfinite(score):
        return None, f'the score is {last.strip()}'
    return score, None


def check_start(tries: list[Try], start: str) -> None:
    if not tries or tries[0].hash != start:
        raise RunError(f'Score the start commit first: {start}')
    if tries[0].score is None:
        raise RunError('The start commit has no score: repair the scorer and start a new run')


def do_score(run: Run, directory: Path, db: sqlite3.Connection) -> None:
    if run_git('status', '--porcelain'):
        raise RunError('Commit the try first: the tree has changes')
    commit = run_git('rev-parse', 'HEAD')
    tries, first = read_tries(db), read_start(db)
    start = first.hash if first else commit
    if commit != start or tries:
        check_start(tries, start)
    scorer = json.dumps([run.scorer, run.locked])
    if db.execute('select 1 from scores where scorer <> ?', [scorer]).fetchone():
        raise RunError('run.toml names another scorer than the first score')
    for path in run.locked:
        run_git('rev-parse', f'{start}:{path}')
    changed = run_git('diff', '--name-only', start, commit, '--', *run.locked)
    if changed:
        raise RunError(f'The try changes the scorer, so it gets no score: {changed}')
    run_git('update-ref', f'refs/keep/{run.name}/{commit}', commit)
    at = time.time()
    score, error = run_scorer(run, directory / 'output' / f'{commit}_{at}')
    with db:
        row = commit, score, error, time.time() - at, at, scorer
        db.execute('insert into scores values (?, ?, ?, ?, ?, ?)', row)
    print(f'{commit} {"failed: " + error if error else score}')


def count_misses(tries: list[Try], min_gain: float) -> int:
    """The tries since the last gain that counts: `min_gain` over the one before it."""
    top, last = -math.inf, 0
    for index, one in enumerate(tries):
        if one.score is not None and one.score > top and one.score >= top + min_gain:
            top, last = one.score, index
    return len(tries) - 1 - last


def choose_step(run: Run, tries: list[Try]) -> tuple[str, str]:
    best = find_best(tries)
    misses = count_misses(tries, run.min_gain)
    if misses >= LADDER * (RESETS + 1):
        return 'stop', f'{misses} tries without a gain that counts, {RESETS} resets among them'
    if len(tries) > run.tries:
        return 'stop', f'the {run.tries} tries are done'
    if misses and misses % LADDER == 0:
        return 'reset', tries[0].hash
    if misses % LADDER == LADDER - 1:
        return 'pivot', 'the judge picks the base'
    return 'climb', tries[best if misses < LADDER else -1].hash


def print_next(run: Run, db: sqlite3.Connection) -> None:
    tries, first = read_tries(db), read_start(db)
    if not first:
        raise RunError('Score the start commit first')
    check_start(tries, first.hash)
    step, detail = choose_step(run, tries)
    print(f'{step} {detail}')
    best = tries[find_best(tries)].hash
    for one in tries:
        related = is_ancestor(one.hash, best) or is_ancestor(best, one.hash)
        mark = 'best' if one.hash == best else 'line' if related else 'other'
        score = 'failed' if one.score is None else f'{one.score:.6g}'
        print(f'{one.hash} {score:>10} {mark:<5} {run_git("log", "-1", "--format=%s", one.hash)}')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['score', 'next'])
    parser.add_argument('run', type=Path, help='the run directory, which holds run.toml')
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        directory = args.run.resolve()
        os.chdir(run_git('rev-parse', '--show-toplevel'))
        run = load_run(directory)
        db = sqlite3.connect(directory / 'scores.db')
        db.row_factory = lambda cursor, row: {
            column[0]: value for column, value in zip(cursor.description, row, strict=True)
        }
        db.execute(SCHEMA)
        if args.command == 'score':
            do_score(run, directory, db)
        else:
            print_next(run, db)
    except (RunError, OSError, TypeError, tomllib.TOMLDecodeError) as error:
        print(f'evolve: {error}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
