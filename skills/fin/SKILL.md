---
name: fin
description: /fin — drive the current goal to completion, no confirmation stops. NOT for a single command (just run it) or resuming paused agents or tasks from earlier in the session (use continue).
when_to_use: "finish this, keep going, don't stop, just do it"
user-invocable: true
---

# /fin — finish mode (the current goal, to done)

Drive the current goal to completion. Don't stop until it's actually done.

ALWAYS preserve WISDOM § Git and `software/code.md` § Review sign-off.
NEVER treat finish mode as human sign-off; ALWAYS prepare the reviewable result first.

## Behavior

1. **No stopping early** — Continue working through all pending tasks
2. **No unnecessary questions** — Only ask if results are clearly ambiguous or conflicting
3. **Verify completion** — Check all tasks are done before finishing
4. **Self-correct on blockers** — If something fails, find new ways. Grind harder before asking. Verification fails twice → try a third angle, not "should pass".

## When invoked

- Review current task list (if any)
- Execute all pending work
- Verify each task completed successfully
- Only stop when nothing remains or blocked by true ambiguity

## What counts as "ambiguous/conflicting"

- Two valid approaches with significant tradeoffs
- Contradictory requirements in the request
- Missing critical information that can't be inferred

## What doesn't count

- Implementation details (pick one and go)
- Minor style choices (use existing patterns)
- Uncertainty about best approach (try the obvious one first)

## Scope ledger

At invocation, reread every user message since the goal began and build one
acceptance ledger. Merge additions, apply the latest correction over
superseded wording, and preserve explicit pauses/deferments. Refresh it when
the user interrupts with another requirement.

Completion is semantic, not merely mechanical. A working substitute does not
close an item unless it matches the requested class of result or the user
accepted the substitution. Name every substitution explicitly.

NEVER say "everything is done" while an item is deferred or blocked. Say
"active scope complete" and name what remains.

## Stopping discipline (the hard part)

Before declaring done, run an **open-items pass**:

1. **Re-read the most recent diary entry's open-items list.**
   Anything in the diary summary's open items is a candidate.
2. **Scan your last 5 outputs in this conversation for**
   any of: "I'll … next", "still TBD", "pending", "next:",
   "next sprint", "queued", "leftover", "deferred". If you
   said it, it counts.
3. **List in-flight subagents** you spawned and haven't
   received completion for. They are pending work.
4. **Reap stale watches.** List the background watches you
   started: Monitor tasks, background Bash and `until` loops.
   ALWAYS stop each one whose work ended or whose condition
   can never become true. Stop it with
   TaskStop or by its recorded PID. NEVER leave a watch running
   past /fin — ALWAYS reap it or name it as pending.

For each candidate item, classify:

- **Active (this session)** — finish it now. The user
  asked you to /fin; that means resolve.
- **Deferred (next session, with reason)** — explicit log:
  "deferred because <X>". Diary entry must reflect it.
- **Blocked (waiting on user)** — ask the user a focused
  question; do NOT silently stop.

**Never declare done with active items unresolved.**
"Tree clean + no in-flight subs" is NOT a stopping
criterion. The criterion is: every item from the open-items
pass is in Deferred or Blocked, none in Active.

### Cleanup before done

/fin is the user's call to clean the repo's leftovers, so ALWAYS run both
passes before declaring done and list what each removed and kept:

- **Old plans** — ALWAYS delete each plan file this goal wrote (`ship` § Work
  record, `~/.claude/plans/`) whose work the default head or a release tag
  carries. NEVER delete a critique, a decision record or a plan with open steps
  or an open owner decision — ALWAYS keep and name it.
- **Old worktrees** — ALWAYS remove each worktree this goal created, once
  reconciled, through `worktree` § Removing a worktree. ALWAYS list every other
  worktree by path, HEAD and status and leave it: a clean one at the default
  head can be another session's fresh checkout.

### Cascade guard

If resolving an open item creates more than 3 new open items,
stop and report the cascade to the user before going deeper.
Otherwise /fin can spiral.

### Common anti-patterns

- "Natural stopping point" — no such thing in /fin. Either
  done or deferred-with-reason.
- "I have nothing in flight" — irrelevant; check the
  open-items list.
- "I'll come back to that" — fine if logged as Deferred
  with a reason. Not fine as a silent assumption.
