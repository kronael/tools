---
name: evolve
description: Search for a better strategy, model or program over many scored tries, each one commit. Starts only when the owner types /evolve. NOT for tuning a few numeric knobs (use research) or one improvement (use improve).
when_to_use: "/evolve, evolve this model, evolve this strategy, many tries against a score, search beyond a local best"
disable-model-invocation: true
argument-hint: "<target and goal>"
---

# Evolve

A run makes many versions of one target, scores each, keeps all of them and hands over one winner.
Git holds the change, the idea and the parent of a try; `scores.db` holds only scores. `evolve.py`
beside this file scores a commit and says what comes next.

The run directory is `<record dir>/YYYYMMDD_<tag>/` (`ship` § Work record, WISDOM § Git):
`run.toml`, `scores.db`, `map.md` and § Traces.

## Set up

1. **Goal** — settle with the owner what a win is, what a try may use, the number of tries, and
   what the winner must do beyond its score, such as earn money.
2. **Ceiling** — where the winner must do more than score, run that test FIRST, on a try that
   reads the answers (`research` → `forecast.md` § Does the target pay). NEVER search on a target
   whose true answers do not pass.
3. **Scorer** — one command whose last output line is one number, higher is better. It fails a try
   that breaks a stated guard. It reads the learning data and refuses every other date; a second
   command scores the kept-out data, once, in § End. ALWAYS follow `research` → `forecast.md` for
   a forecast and `research` → `method.md` for a strategy.
4. **Map** — ALWAYS have a fresh Fable worker (`dispatch`, high) assemble all past experience on
   the target into `map.md`: what is known, each number with its source; the dead ends and the
   number that killed each; five to eight avenues, each with its belief, its data, its cheapest
   first test and the result that ends it; which three come first. No two avenues share a belief:
   one can fail and tell nothing about another. ALWAYS recompute from raw data each number that
   sets the goal or the first avenue: a record repeats its own error.
5. **`run.toml`** — five keys, all required: `scorer`, `locked`, `timeout_minutes`, `tries` and
   `min_gain`. `scorer` is the command as a list of words. `locked` lists every path that defines
   the score: the scorer, its cases, its definitions, its config. Paths start at the root of the
   repository, and the scorer runs there. `min_gain` is the smallest gain that counts: three
   standard errors of the difference between two tries on the same cases. A scorer that uses
   chance or a clock also differs between two scores of one commit: score the start three times
   and count that spread in. A commit has the mean of its scores, and one failed score fails it.
   A gain under `min_gain` stays in the code, and the ladder counts it as a miss until the sum of
   such gains passes `min_gain`.
6. **Attack** — write the cheats a try could use: a value from after its moment, the kept-out
   data, the labels, the scorer's own files, a date from memory. Run each against the scorer,
   outside the run. The scorer refuses all of them, and they stay as its tests.
7. Commit the start in a detached worktree of its own (`worktree`), NEVER in `/tmp`, and score it.

Completion criterion: the start has a score.

## Loop

`python3 ~/.claude/skills/evolve/evolve.py next <run dir>` prints the step, its base commit, and
every try with its score, its mark and its idea. `line` marks the ancestors and descendants of the
`best`, `other` all the rest.

| Tries without a gain that counts | Step | Do |
|---|---|---|
| 0, 1 | `climb` | a new idea on the printed base |
| 2 | `pivot` | the judges name an idea and a base |
| 3 | `reset` | a new avenue from the start commit |
| 4 to 8 | the same three steps again, on the new line | |
| 9, or all `tries` | `stop` | § End |

1. `git switch --detach <base>` and make one change, of any size. A cheaper fit or a repair is a
   commit of its own.
2. Commit it. The message states the idea and the avenue of the map.
3. `python3 ~/.claude/skills/evolve/evolve.py score <run dir>`. A failed try counts; repair it in
   the next one when the idea still stands. NEVER let another job of the run compute beside the
   scorer.

- **Operator** — after each gain that counts and at each pivot, send the owner a summary: what won
  and by how much, where the model gains, where its error is largest with a few concrete cases
  from data the scorer does not score, what stayed unanswered, and one question. An idea of the
  owner is the next try, before a pivot or a reset.
- **Judge, on a pivot** — three fresh models of different families (`dispatch`) read the map, the
  table, the diffs and where the error is, each without the others' answers. Each gives one idea
  and the commit to build it on, which may be one marked `other`, however low its score. Try the
  idea furthest from what was tried. A judge NEVER edits code and NEVER decides what the best is.
- **Reset** — read every try since the start. Write into `map.md` which belief was wrong and what
  the scores say about it. Take an avenue that no try has touched, and make its first try a full
  version of it. An avenue that adds a part to the model may build on the best. When none is
  left, a fresh Fable worker charts new ones.
- **Timeout** — no verdict on the idea: it costs no step and is not in the table. Its message
  names the load of the machine. Free the machine when the load is high; else raise
  `timeout_minutes` or make the try cheaper. Then score again.
- **Interruption** — the state is in Git and `scores.db`: `next` says where to go on.
- NEVER work around a refusal of `evolve.py`. A scorer that is wrong ends the run: repair it and
  start a new one.

## End

1. Take one part out of the winner at a time and score the rest on the learning data. Leave the
   part out when the loss is under `min_gain`, and take the next part from what is left. Commit
   the result: it is the winner.
2. Score the start and the winner once on the kept-out data, and keep the result of each case, so
   that no later question needs a second look. A forecast or a strategy needs the owner's sign-off
   first (`research` → `method.md` § Holdout). The gain counts when the interval of its paired
   difference is above zero.
3. Run the test of the goal beyond the score (§ Set up, 1).
4. Read the final diff for a trick that raises the number without doing the job.
5. Report both scores on both data sets, the number of tries and resets, what each avenue taught,
   and the winner as one change against the start (`squash`). A run without a winner is a result:
   ALWAYS report it as plainly. ALWAYS add what the run taught to `map.md`.

## Traces

ALWAYS fill the run directory before the report, also for a run that failed: the next improvement
of this skill reads it.

- `output/<hash>_<time>.out` and `.err` — what the scorer printed; `evolve.py` writes them.
- `lab/` — the scripts and logs of every experiment outside the scorer and of § End, each with
  its command and commit, without their data.
- `trace/` — the transcripts, compressed: the session that ran the tries, the map and each judge
  (`~/.claude/projects/<slug>/<session>.jsonl` and its `subagents/`). A CLI worker started
  without a saved session gets its output redirected here.
- `lessons.md` — each instruction of this page that was unclear, missing or not followed, each
  score lost to the machine, and what the owner corrected.

The refs `refs/keep/<run>/*` keep every try. NEVER push them, and delete them only on the owner's
word.
