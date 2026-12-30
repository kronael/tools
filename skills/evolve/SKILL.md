---
name: evolve
description: Search for a better strategy, model or program over many scored tries, each one commit. Starts only when the owner types /evolve. NOT for tuning a few numeric knobs (use research) or one improvement (use improve).
when_to_use: "/evolve, evolve this model, evolve this strategy, many tries against a score, search beyond a local best"
disable-model-invocation: true
argument-hint: "<target and goal>"
---

# Evolve

A run makes many versions of one target, scores each, keeps all of them and
hands over one winner. Git holds the change, the idea and the parent of a try;
`scores.db` holds only scores. `evolve.py` beside this file scores a commit and
says what comes next.

The run is named `YYYYMMDD_<tag>` (WISDOM § Git). Its directory is
`<record dir>/YYYYMMDD_<tag>/` (`ship` § Work record): `run.toml`, `scores.db`,
`map.md` and § Traces.

## Set up

1. **Goal** — settle with the owner what a win is, what a try may use, the time
   limit, and what the winner must do beyond its score, such as earn money.
2. **Scorer** — one command whose last output line is one number, higher is
   better. It fails a try that breaks a stated guard. Where the full score is
   slow, it prints an approximation in every try, and § End gives the full score
   to the three best. ALWAYS follow `research` → `method.md` for a
   forecast or a strategy.
3. **Data** — the scorer reads the learning data and refuses every other date.
   A second command scores the kept-out data; it runs once, in § End.
4. **Map** — ALWAYS have a fresh Fable worker (`dispatch`, high) assemble all
   past experience on the target into `map.md`: what is known, each number with
   its source; what it means; the dead ends and the number that killed each;
   five to eight orthogonal avenues, each with its belief, its data, its
   cheapest first test and the result that ends it; which three come first. Two
   avenues are orthogonal when one can fail and tell nothing about the other.
   ALWAYS read the map, and recompute from raw data each number that sets the
   goal or the first avenue: a record repeats its own error.
5. **`run.toml`** — `locked` names every path that defines the score: the
   scorer, its cases, its definitions, its config. Paths start at the root of
   the repository, and the scorer runs there.

   ```toml
   scorer = ["python3", "score.py"]
   locked = ["score.py", "config.toml"]
   timeout_minutes = 20
   hours = 12
   ```

6. Commit the start in a detached worktree of its own (`worktree`) and score it.

A run whose tries must not see past results works in a `qemubox -Q` box; the
map is then the one file of the past inside it.

Completion criterion: the start has a score. A scorer that uses chance or a time
limit is noisy, also when a second score of the start is the same.

## Loop

`python3 ~/.claude/skills/evolve/evolve.py next <run dir>` prints the step, its
base commit, and every try with its score, its mark and its idea. `line` marks
the ancestors and descendants of the `best`, `other` all the rest.

| Tries without a new best | Step | Do |
|---|---|---|
| 0, 1 | `climb` | a new idea on the printed base |
| 2 | `pivot` | a judge picks another base |
| 3 | `reset` | a new avenue from the start commit |
| 4 to 8 | the same three steps again, on the new line | |
| 9, or the time limit | `stop` | § End |

1. `git switch --detach <base>`.
2. Make the change. It may be of any size, a rewrite included. Read the ideas in
   the table first, so that none runs twice.
3. Commit it. The message states the idea and the avenue of the map.
4. `python3 ~/.claude/skills/evolve/evolve.py score <run dir>`. A failed try
   counts; repair it in the next one when the idea still stands.

- **Judge, on a pivot** — a fresh model reads the map, the table and the diffs.
  It picks a commit marked `other` that may lead further than the best, however
  low its score, and says why. With no `other`, it picks any commit but the best.
  It NEVER edits code and NEVER decides what the best is: the score does.
- **Reset** — read every try since the start. Write into `map.md` which belief
  was wrong and what the scores say about it. Take an avenue that no try has
  touched, and make its first try a full version of it: three weak tries prove
  nothing against the best. When none is left, a fresh Fable worker charts new ones.
- **Noisy scorer** — score a new best twice more before building on it: the
  highest of many scores is partly luck. `evolve.py` takes the mean,
  and one failed repeat fails the try.
- **New data** — store each source as a file with where it came from and when
  each value became known. A forecast NEVER reads a value before that time.
- NEVER work around a refusal of `evolve.py`. A scorer that is wrong ends the
  run: repair it and start a new one.

## End

1. Take one part out of the winner at a time and score the rest on the learning
   data. Leave the part out when the loss is within the noise, and take the next
   part from what is left. Commit the result: it is the winner.
2. Score the start and the winner once on the kept-out data. The gain counts
   when it is larger than its standard error over the kept-out cases or days.
3. Run the test of the goal beyond the score (§ Set up, 1).
4. Read the final diff for a trick that raises the number without doing the job.
5. Report: both scores on both data sets, the number of tries and resets, what
   each avenue taught, and the winner as one change against the start
   (`squash`). A run without a winner is a result; ALWAYS report it as plainly.
   ALWAYS add what the run taught to `map.md`.

## Traces

The run directory keeps what a later improvement of this skill needs. ALWAYS
fill it before the report, also for a run that failed:

- `output/<hash>_<time>.out` and `.err` — `evolve.py` lets the scorer write
  there. A timeout names the load of the machine; under a high one it says little.
- `lab/` — the scripts and logs of every experiment outside the scorer and of
  § End, each with its command and commit, without their data.
- `trace/` — the transcripts, compressed: the session that ran the tries, the map
  and each judge (`~/.claude/projects/<slug>/<session>.jsonl` and its
  `subagents/`), and each audit with its brief. A CLI worker started without a
  saved session gets its output redirected here.
- `lessons.md` — each instruction of this page that was unclear, missing or not
  followed, each score lost to the machine, and what the owner corrected.

The refs `refs/keep/<run>/*` keep every try. NEVER push them, and delete them
only on the owner's word.
