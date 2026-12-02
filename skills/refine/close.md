# Close

Step 11 runs these sections in order.

## Commit range

ALWAYS read `git log --format='%an %s%n%b'` over the range: conventional
subjects ≤72 characters, one logical change each, NO `Co-Authored-By` trailer,
detached HEAD. ALWAYS do this before any push — a pushed violation is
permanent, and WISDOM § Git bans amend, force-push and a squash of a pushed
commit.

## PR body

ALWAYS read the open PR's body against `pr-draft` § Format — the cap, no
results, no history — and rewrite it through `pr-draft` when it fails.

## Threads

ALWAYS reply to each step-5 WON'T-FIX thread, and each FIX that step 8
deferred, with the invariant or `BUGS.md` entry it matches, via `gh-comment` —
its distill and review-on-wisdom phases and its sign-off gate. A FIX thread
gets no reply here: ALWAYS list each with its thread id and fix SHA, and show
the PR's own head refspec, `<fix-sha>:refs/heads/<headRefName>` (`rip -g` on
the owner's host, else `git push origin`); resolve and request re-review
through `gh-comment` once that push lands. A bot-authored thread resolves
once replied (`gh-comment` § Resolve a thread). ONLY threads addressed this
pass.

## Worktrees

ALWAYS take one this run created through `worktree` (reconciled, then removed).
ALWAYS list every other entry of `git worktree list` after the first by path
and reason, and leave it: a clean, integrated one can be another session's
fresh checkout. NEVER read age or a dead lock as abandonment.

## Verdict

ALWAYS state what was settled, what was corrected, what could not be settled
from here and why, and each step-1 instruction's outcome.

On a PR, ALWAYS also name the review the verdict makes, on the last audited
SHA: converged (step 10.5) → `APPROVE`; not converged → `REQUEST_CHANGES`,
its body each open finding with `file:line`, and the cap when the cap ended
the run. NEVER approve while a finding is open, and NEVER submit while the
PR's head differs from that SHA — push it first (§ Threads gives the
refspec). The verdict is an outcome; the caller submits it only when the
user's instruction names it, or for an autonomous agent its instruction file:
on the owner's host through `gh-comment` § Submit behind the permission
prompt, elsewhere with `gh api repos/{owner}/{repo}/pulls/<n>/reviews -f
commit_id=<sha> -f event=<EVENT> -f body=<body>`. GitHub refuses both events
from the account that opened the PR: then ALWAYS submit `COMMENT` with the
verdict as the body's first line.
