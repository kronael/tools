# Find — pick the one change

`improve find <aspect>` ends with one change, proven by one number, that fits
one pull request. The aspect file says what a candidate is and what number
proves it.

## Survey

- ALWAYS start from the repo's own build, test and lint commands (its
  `AGENTS.md`, `CLAUDE.md`, `Makefile` or `facts/repo.md`) and run them once
  before any edit. A red baseline is the finding: report it and stop — NEVER
  improve on top of a broken build.
- ALWAYS list candidates from evidence the aspect file names (a profile, a
  line count, a coverage report, a duplicate search), NEVER from a read of
  whatever file is open.
- ALWAYS skip a candidate that the repo's log of earlier runs records as tried,
  declined or found empty, and a path an open pull request already touches.

## Rank and pick

- ALWAYS measure each candidate's payoff in the aspect's unit, then pick the
  largest one whose diff a reviewer reads in about 15 minutes (as a guide,
  under 400 changed lines).
- ALWAYS pick one concern. Two unrelated wins are two runs — NEVER one patch.
- NEVER pick a change that alters behaviour a caller observes: an API, a wire
  format, a stored shape, an output text. Those are features or redesigns,
  outside this mode.
- No candidate clears the aspect's bar → the run ends with "nothing found" and
  the survey's numbers. NEVER lower the bar to have something to show.

## Prove

1. Run the protocol in `SKILL.md` on the picked target.
   Completion criterion: build, lint and the full test command are green.
2. Measure the aspect's number again with the same command as the survey.
   Completion criterion: the number moved by at least the aspect's bar.
3. Mutate once: undo the core of the change, or break the new test's subject.
   Completion criterion: the measurement or the test notices.

## Hand off

ALWAYS end with a pull-request body that holds the aspect, the before and
after numbers with the command that produced them, the tests run, and the one
risk a reviewer checks first. ALWAYS append one line to the repo's run log:
date, aspect, candidate, outcome (opened, nothing found, declined and why).
