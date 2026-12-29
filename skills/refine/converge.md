# Converge

Steps 3.5 and 4.5 brief their workers from § The audit's lenses; step 10.5
runs § Rounds.

## A pull request assigned to you

An assignment is the ask in full: the PR's range is the scope, and every step
up to the verdict runs without a go-ahead. Submitting the verdict stays under
step 11's rule (`close.md` § Verdict).

## The audit's lenses

One file per lens. Each holds its question, its hunts with the evidence that
proves a hit, what it leaves to the other three, its severity ranking and
when it is done.

| Lens | File | Question |
|---|---|---|
| Feature implementation | `feature.md` | does the change do what was asked, in every case, end to end |
| Minimality | `minimality.md` | what can be deleted, or carried by what the tree already has |
| Code structure | `structure.md` | does each piece sit with its owner, under one name, in one place |
| Reviewability | `reviewability.md` | can a person approve the range in one sitting |

- ALWAYS brief the step-3.5 audit to prove the change wrong on all four.
- ALWAYS brief a step-4.5 lens worker with its one file. NEVER hand it another
  lens's findings or the audit's report: a reviewer that has read them
  ratifies them.
- ALWAYS have a finding carry its lens, its `file:line`, the evidence its hunt
  names, and `HIGH`, `MED` or `LOW` as its file ranks it.
- Four lens workers stand in for the first round's context reviews: the lens
  files read the tagged sections a context review reads. Later rounds follow
  § Rounds.
- An ask for lens audits alone runs steps 1, 3 and 3.2, the lens workers and
  step 7, and reports the settled findings. NEVER add the whole-change audit
  or a fix to it — ALWAYS record what it confirms (WISDOM § Bug triage).
- Where a hunt needs a separate checkout, a worker may create and remove its
  own throwaway detached worktree. It NEVER touches the tree under review.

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
