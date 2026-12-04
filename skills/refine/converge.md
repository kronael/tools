# Converge

Step 3.5 briefs its audit from § The audit's lenses; step 10.5 runs § Rounds.

## A pull request assigned to you

An assignment is the ask in full: the PR's range is the scope, and every step
up to the verdict runs without a go-ahead. Submitting the verdict stays under
step 11's rule (`close.md` § Verdict).

## The audit's lenses

ALWAYS brief the audit to prove the change wrong, on each of these:

- **Correctness** — a claim in the code, a comment or the description that
  the code contradicts; an input that breaks the change.
- **Test completeness** — `software/refine.md` § Changed behaviour no test
  pins, and the mutation run on changed lines (`diff.md`, or the repo's own
  target).
- **Minimality** — a smaller change that does the same job: the `simplify`
  lenses of `software/refine.md`, among them a comment that tells history, a
  test that cannot fail, an option or a rename nobody asked for.

## Rounds

Steps 3.5 to 10 are one round; each audits `<base>...HEAD` at the local head.

- ALWAYS run another round after a round that applied a fix: a new audit
  worker that has not seen the earlier rounds, the step-3 gates, and context
  reviews where the audit's depth asks for them. NEVER hand it the earlier
  findings: a reviewer that has read them ratifies them.
- A finding is **open** when the run confirmed it and did not fix it:
  deferred to `BUGS.md` at step 8, or confirmed in the third round.
- The run **converged** when its last round applied no fix and no finding is
  open.
- Three rounds are the cap. In the third round step 8 applies nothing: every
  finding it confirms, a lint failure included, stays open for the verdict,
  and the report says the cap ended the run.
