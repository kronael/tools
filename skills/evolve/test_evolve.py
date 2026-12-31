# pyright: basic
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest
from evolve import Run
from evolve import Try
from evolve import choose_step

SCORER = """import sys
text = open('x').read().strip()
if text == 'crash':
    sys.exit('boom')
if text == 'hang':
    import time
    time.sleep(60)
print('some log')
print(text if text in ('nan', 'word') else -abs(float(text) - 7))
"""
ENV = {
    **os.environ,
    'GIT_CONFIG_GLOBAL': '/dev/null',
    'GIT_AUTHOR_NAME': 't',
    'GIT_AUTHOR_EMAIL': 't@t',
    'GIT_COMMITTER_NAME': 't',
    'GIT_COMMITTER_EMAIL': 't@t',
}


class Toy:
    def __init__(self, script, repo, run):
        self.script = script
        self.repo = repo
        self.run = run

    def git(self, *args):
        done = subprocess.run(
            ['git', *args], cwd=self.repo, env=ENV, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def commit(self, text, base=None, path='x'):
        if base:
            self.git('switch', '-q', '--detach', base)
        (self.repo / path).write_text(f'{text}\n')
        self.git('add', path)
        self.git('commit', '-qm', f'try {text}')
        return self.git('rev-parse', 'HEAD')

    def evolve(self, command, folder='.'):
        return subprocess.run(
            [sys.executable, str(self.script), command, str(self.run)],
            cwd=self.repo / folder,
            env=ENV,
            capture_output=True,
            text=True,
            check=False,
        )

    def score(self, text, base=None):
        commit = self.commit(text, base)
        done = self.evolve('score')
        assert done.returncode == 0, done.stderr
        return commit

    def rows(self):
        db = sqlite3.connect(self.run / 'scores.db')
        return db.execute('select hash, score, error from scores order by rowid').fetchall()


@pytest.fixture
def toy(pytestconfig, tmp_path):
    repo = tmp_path / 'repo'
    run = tmp_path / '20261230_toy'
    repo.mkdir()
    run.mkdir()
    (run / 'run.toml').write_text(
        f"scorer = ['{sys.executable}', 'scorer.py']\nlocked = ['scorer.py']\n"
        'timeout_minutes = 0.05\nhours = 1\n'
    )
    toy = Toy(pytestconfig.rootpath / 'skills' / 'evolve' / 'evolve.py', repo, run)
    toy.git('init', '-q')
    (repo / 'scorer.py').write_text(SCORER)
    toy.git('add', 'scorer.py')
    return toy


def test_a_try_gets_a_row_and_a_ref_that_keeps_it(toy):
    start = toy.score(1)
    dropped = toy.score(0)
    toy.git('switch', '-q', '--detach', start)
    toy.git('reflog', 'expire', '--expire=now', '--all')
    toy.git('gc', '-q', '--prune=now')

    assert toy.rows() == [(start, -6.0, None), (dropped, -7.0, None)]
    assert toy.git('cat-file', '-t', dropped) == 'commit'
    assert toy.git('for-each-ref', '--format=%(refname)', 'refs/keep/20261230_toy').split() == [
        f'refs/keep/20261230_toy/{commit}' for commit in sorted((start, dropped))
    ]


@pytest.mark.parametrize(
    ('text', 'error'),
    [
        ('crash', 'exit 1: boom'),
        ('nan', 'the score is nan'),
        ('word', 'the last line is no number: word'),
    ],
)
def test_a_try_without_a_score_is_recorded_as_failed(toy, text, error):
    toy.score(1)
    toy.score(text)
    assert toy.rows()[1][1] is None
    assert toy.rows()[1][2].startswith(error)
    assert len(list((toy.run / 'output').glob(f'{toy.rows()[1][0]}_*.out'))) == 1
    assert ' failed other' not in toy.evolve('next').stdout.splitlines()[1]
    assert '    failed line ' in toy.evolve('next').stdout


def test_a_timeout_stops_all_the_scorer_started(toy):
    (toy.repo / 'scorer.py').write_text(
        "import subprocess\nchild = subprocess.Popen(['sleep', '60'])\n"
        'print(child.pid, flush=True)\nchild.wait()\n'
    )
    toy.git('add', 'scorer.py')
    toy.score(1)
    [out] = (toy.run / 'output').glob('*.out')
    status = Path(f'/proc/{out.read_text().strip()}/status')
    assert not status.exists() or 'State:\tZ' in status.read_text()


def test_a_timeout_costs_no_step_and_a_later_score_counts(toy):
    start = toy.score(1)
    late = toy.score('hang')
    assert toy.evolve('next').stdout.splitlines() == [
        f'climb {start}',
        f'{start}         -6 best  try 1',
    ]
    db = sqlite3.connect(toy.run / 'scores.db')
    with db:
        db.execute(
            'insert into scores select hash, -1, null, 1, at + 1, scorer from scores where score is null'
        )
    assert toy.evolve('next').stdout.splitlines()[0] == f'climb {late}'


def test_a_start_that_timed_out_stays_the_start(toy):
    start = toy.score('hang')
    assert f'Score the start commit first: {start}' in toy.evolve('next').stderr
    toy.commit(5)
    assert f'Score the start commit first: {start}' in toy.evolve('score').stderr
    toy.git('switch', '-q', '--detach', start)
    assert toy.evolve('score').returncode == 0
    db = sqlite3.connect(toy.run / 'scores.db')
    with db:
        db.execute('update scores set score = 1, error = null where rowid = 2')
        db.execute('update scores set at = at - 3700')
        db.execute('update scores set at = at + 3700 where rowid = 2')
    assert toy.evolve('next').stdout.startswith('stop the 1 hours are over')


def test_a_stopped_run_stops_the_scorer(toy):
    toy.commit('hang')
    command = [sys.executable, str(toy.script), 'score', str(toy.run)]
    (toy.run / 'run.toml').write_text(
        (toy.run / 'run.toml').read_text().replace('timeout_minutes = 0.05', 'timeout_minutes = 5')
    )
    with subprocess.Popen(command, cwd=toy.repo, env=ENV) as driver:
        children = Path(f'/proc/{driver.pid}/task/{driver.pid}/children')
        while not list((toy.run / 'output').glob('*.err')) or not children.read_text().strip():
            time.sleep(0.05)
        scorer = children.read_text().split()[-1]
        driver.terminate()
    assert driver.returncode == 143
    assert not Path(f'/proc/{scorer}').exists()


def test_every_score_keeps_what_the_scorer_printed(toy):
    start = toy.score(1)
    [out] = (toy.run / 'output').glob(f'{start}_*.out')
    assert out.read_text() == 'some log\n-6.0\n'


def test_a_scorer_that_prints_no_text_keeps_its_bytes(toy):
    (toy.repo / 'scorer.py').write_text(
        "import sys\nsys.stderr.buffer.write(b'\\xff')\nsys.stdout.buffer.write(b'\\xff\\n7')\n"
    )
    toy.git('add', 'scorer.py')
    start = toy.score(1)
    assert toy.rows() == [(start, 7.0, None)]
    [out] = (toy.run / 'output').glob('*.out')
    assert out.read_bytes() == b'\xff\n7'


def test_uncommitted_work_gets_no_score(toy):
    toy.score(1)
    (toy.repo / 'x').write_text('7\n')
    done = toy.evolve('score')
    assert done.returncode == 2
    assert 'Commit the try first' in done.stderr
    assert len(toy.rows()) == 1


def test_a_try_that_changes_the_scorer_gets_no_score(toy):
    toy.score(1)
    toy.commit('print(100)', path='scorer.py')
    done = toy.evolve('score')
    assert done.returncode == 2
    assert 'changes the scorer, so it gets no score: scorer.py' in done.stderr
    toy.commit(5)
    assert toy.evolve('score').returncode == 2
    assert len(toy.rows()) == 1


def test_the_folder_of_the_call_changes_nothing(toy):
    (toy.repo / 'sub').mkdir()
    toy.commit(1, path='sub/note')
    toy.commit(1)
    assert toy.evolve('score', 'sub').returncode == 0
    assert toy.rows()[0][1] == -6
    toy.commit('print(100)', path='scorer.py')
    assert 'changes the scorer' in toy.evolve('score', 'sub').stderr


def test_another_scorer_in_the_same_run_gets_no_score(toy):
    toy.score(1)
    config = toy.run / 'run.toml'
    config.write_text(config.read_text().replace('hours = 1', 'hours = 2'))
    toy.score(2)
    config.write_text(config.read_text().replace("'scorer.py']\nl", "'scorer.py', 'x']\nl"))
    toy.commit(3)
    assert 'another scorer' in toy.evolve('score').stderr
    assert len(toy.rows()) == 2


def test_a_locked_path_that_does_not_exist_is_an_error(toy):
    config = toy.run / 'run.toml'
    config.write_text(config.read_text().replace("['scorer.py']\nt", "['absent.py']\nt"))
    toy.commit(1)
    done = toy.evolve('score')
    assert done.returncode == 2
    assert 'absent.py' in done.stderr
    assert toy.rows() == []


def test_next_names_the_best_and_the_other_lines(toy):
    assert 'Score the start commit first' in toy.evolve('next').stderr
    start = toy.score(1)
    best = toy.score(5)
    other = toy.score(3, base=start)
    lines = toy.evolve('next').stdout.splitlines()
    assert lines[0] == f'climb {best}'
    assert [line.split(maxsplit=3) for line in lines[1:]] == [
        [start, '-6', 'line', 'try 1'],
        [best, '-2', 'best', 'try 5'],
        [other, '-4', 'other', 'try 3'],
    ]


def test_a_start_without_a_score_is_an_error(toy):
    toy.score('crash')
    assert 'The start commit has no score' in toy.evolve('next').stderr
    toy.commit(5)
    assert 'The start commit has no score' in toy.evolve('score').stderr


def test_a_second_score_of_a_commit_counts_as_one_try_with_the_mean(toy):
    start = toy.score(1)
    toy.evolve('score')
    db = sqlite3.connect(toy.run / 'scores.db')
    with db:
        db.execute('update scores set score = -4 where rowid = 2')
    lines = toy.evolve('next').stdout.splitlines()
    assert lines[1:] == [f'{start}         -5 best  try 1']


def test_one_failed_repeat_fails_the_try(toy):
    start = toy.score(1)
    toy.score(5)
    toy.evolve('score')
    db = sqlite3.connect(toy.run / 'scores.db')
    with db:
        db.execute("update scores set score = null, error = 'x' where rowid = 3")
    assert f'{start}         -6 best  try 1' in toy.evolve('next').stdout


RUN = Run('r', ['true'], [], 1, 12)


def ladder(*scores, now=0.0):
    tries = [Try(str(i), score, float(i)) for i, score in enumerate(scores)]
    return choose_step(RUN, tries, now)


def test_the_ladder_climbs_pivots_resets_and_stops():
    assert ladder(5) == ('climb', '0')
    assert ladder(5, 1) == ('climb', '0')
    assert ladder(5, 1, 2) == ('pivot', 'the judge picks the base')
    assert ladder(5, 1, 2, 3) == ('reset', '0')
    assert ladder(5, 1, 2, 3, 4) == ('climb', '4')
    assert ladder(5, 1, 2, 3, 4, 3) == ('pivot', 'the judge picks the base')
    assert ladder(5, 1, 2, 3, 4, 3, 2) == ('reset', '0')
    assert ladder(5, 1, 2, 3, 4, 3, 2, 1, 1) == ('pivot', 'the judge picks the base')
    assert ladder(5, 1, 2, 3, 4, 3, 2, 1, 1, 1)[0] == 'stop'


def test_a_new_best_starts_the_ladder_again():
    assert ladder(5, 1, 2, 3, 6) == ('climb', '4')
    assert ladder(4, 5, 1, 2, 3) == ('reset', '0')
    assert ladder(5, None, None) == ('pivot', 'the judge picks the base')


def test_an_equal_score_is_no_new_best():
    assert ladder(5, 5, 5) == ('pivot', 'the judge picks the base')


def test_the_run_stops_at_its_time_limit():
    assert ladder(5, 6, now=12 * 3600 - 1)[0] == 'climb'
    assert ladder(5, 6, now=12 * 3600)[0] == 'stop'
