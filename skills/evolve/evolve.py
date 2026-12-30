#!/usr/bin/env python3
"""Score the commit at HEAD and say what an evolve run does next."""

import argparse
import json
import math
import os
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
    case when count(score) = count(*) then avg(score) end as score
from scores group by hash order by min(at), min(rowid)"""


class RunError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Run:
    name: str
    scorer: list[str]
    locked: list[str]
    timeout_minutes: float
    hours: float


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
    tries = [Try(**row) for row in db.execute(TRIES)]
    if tries and tries[0].score is None:
        raise RunError('The start commit has no score: repair the scorer and start a new run')
    return tries


def find_best(tries: list[Try]) -> int:
    scores = [-math.inf if one.score is None else one.score for one in tries]
    return scores.index(max(scores))


def run_scorer(run: Run, output: Path) -> tuple[float | None, str | None]:
    """The scorer writes to `output`.out and `output`.err, which stay whatever happens to it."""
    output.parent.mkdir(exist_ok=True)
    out, err = Path(f'{output}.out'), Path(f'{output}.err')
    try:
        with out.open('wb') as stdout, err.open('wb') as stderr:
            done = subprocess.run(
                run.scorer,
                stdout=stdout,
                stderr=stderr,
                timeout=run.timeout_minutes * 60,
                check=False,
            )
    except subprocess.TimeoutExpired:
        load = os.getloadavg()[0]
        return None, f'no score after {run.timeout_minutes:g} minutes at load {load:.0f}'
    if done.returncode != 0:
        return None, f'exit {done.returncode}: {err.read_text(errors="replace").strip()[-500:]}'
    lines = out.read_text(errors='replace').split('\n')
    last = next((line for line in reversed(lines) if line.strip()), '')
    try:
        score = float(last)
    except ValueError:
        return None, f'the last line is no number: {last[:200]}'
    if not math.isfinite(score):
        return None, f'the score is {last.strip()}'
    return score, None


def do_score(run: Run, directory: Path, db: sqlite3.Connection) -> None:
    if run_git('status', '--porcelain'):
        raise RunError('Commit the try first: the tree has changes')
    commit = run_git('rev-parse', 'HEAD')
    tries = read_tries(db)
    start = tries[0].hash if tries else commit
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
    score, error = run_scorer(run, directory / 'output' / f'{commit}_{at:.0f}')
    with db:
        row = commit, score, error, time.time() - at, at, scorer
        db.execute('insert into scores values (?, ?, ?, ?, ?, ?)', row)
    print(f'{commit} {"failed: " + error if error else score}')


def choose_step(run: Run, tries: list[Try], now: float) -> tuple[str, str]:
    best = find_best(tries)
    misses = len(tries) - 1 - best
    if misses >= LADDER * (RESETS + 1):
        return 'stop', f'{misses} tries since the best, {RESETS} resets among them'
    if now - tries[0].at >= run.hours * 3600:
        return 'stop', f'the {run.hours:g} hours are over'
    if misses and misses % LADDER == 0:
        return 'reset', tries[0].hash
    if misses % LADDER == LADDER - 1:
        return 'pivot', 'the judge picks the base'
    return 'climb', tries[best if misses < LADDER else -1].hash


def print_next(run: Run, db: sqlite3.Connection) -> None:
    tries = read_tries(db)
    if not tries:
        raise RunError('Score the start commit first')
    step, detail = choose_step(run, tries, time.time())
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
