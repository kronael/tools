# Debugging a hard bug or a slowdown

Adapted from mattpocock/skills `diagnosing-bugs`, (c) 2026 Matt Pocock, MIT
(license text: `../grill-me/LICENSE`).

## 1. One command that fails on this bug

ALWAYS build and run it before forming a theory. It asserts the reported
symptom, gives the same verdict each run, takes seconds and needs no person.

- Try, cheapest first: a test at the nearest public boundary; a `curl` or CLI
  call with a fixed input; a headless browser script; a replay of a captured
  request or log; a small harness around the one code path; `git bisect run`;
  the same input through the old and the new version.
- Intermittent bug: ALWAYS raise the failure rate (loop, parallel load,
  injected delay) until a run of the command is a usable verdict.
- Only a person can trigger it: `wizard.md`.
- No command possible: ALWAYS stop, list what was tried and ask for access or
  a captured artifact. NEVER go on to guess.
- NEVER print a secret from a captured request or log — ALWAYS redact it.

## 2. Minimise

ALWAYS remove inputs, callers, config and steps one at a time, rerunning the
command, until each part left is needed for the failure.

## 3. Hypotheses, then probes

- ALWAYS write 3 to 5 ranked causes before testing one, each with a
  prediction: "if X is the cause, changing Y removes the failure". Drop a
  cause that predicts nothing.
- ALWAYS test one variable per run. A debugger first, then logs at the points
  that tell the causes apart, each line tagged with one unique prefix.
- Slowdown: ALWAYS measure a baseline and profile or bisect; logs change the
  timing.

## 4. Fix and clean up

- ALWAYS turn the minimised case into a test, see it fail, fix, see it pass
  (`testing.md`). No boundary can hold that test → ALWAYS say so: it is a
  design finding.
- ALWAYS rerun the command of step 1 on the original case.
- ALWAYS remove the tagged logs (grep the prefix) and scratch harnesses, and
  name the confirmed cause in the commit message.
