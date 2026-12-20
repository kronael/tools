---
name: squash
description: Rework history on a detached tip — squash, reorder, rebase — and force-push a rewritten head when the user explicitly asks. NOT for resolving conflicts (use merge) or a single commit (use commit).
when_to_use: "squash commits, rebase, reorder commits, rework history, clean up commit history, tidy the stack before a PR, collapse churn, force push, rewrite a pushed branch, rebase -i alternative"
user-invocable: true
---

# Squash

Reworks the history of a tip — squash, reorder, rebase — on invocation; the one
path WISDOM § Git allows history rework through. By default only UNPUSHED commits
change; a pushed head changes only on the user's ask (§ Force push). Method is a NON-INTERACTIVE rewrite via `reset --soft` — simpler
and safer than `git rebase -i` (which needs a scripted `GIT_SEQUENCE_EDITOR`, per-commit
message editors, and mid-rebase conflict handling): one reset, then re-commit in groups.

Goal: a reviewer-friendly stack — related changes grouped one-commit-each, churn
gone, each commit conventional-committed. NOT fewer commits for their own sake.

## 1. Bind the range — unpushed by default

```bash
git fetch origin                          # refresh every origin/* head first
OLD=$(git rev-parse HEAD)                 # old tip — the recovery anchor, record FIRST
BASE=$(for c in $(git rev-list --first-parent HEAD); do   # newest pushed first-parent commit
  [ -n "$(git branch -r --contains "$c")" ] && echo "$c" && break; done)
TAG=$(git describe --tags --abbrev=0 HEAD 2>/dev/null)     # newest local tag on HEAD
[ -n "$TAG" ] && git merge-base --is-ancestor "$BASE" "$TAG^{commit}" \
  && BASE=$(git rev-parse "$TAG^{commit}")                  # a tag raises the floor
MERGE=$(git rev-list --first-parent --merges -n1 "$BASE"..HEAD)  # newest unpushed merge
[ -n "$MERGE" ] && BASE=$MERGE                                   # a merge raises the floor
git log --oneline "$BASE"..HEAD --not --remotes=origin    # the rewrite set
```

- `BASE` is the floor: the newest first-parent commit that ANY `origin/*` head
  holds — `origin/<default head>` (WISDOM § Git) and every pushed `YYYYMMDD_<tag>`
  head alike, raised to the newest tag on HEAD: an unpushed release tag
  is published history too, and to the newest merge commit on the line: a merge
  cannot be replayed, so the commits below it stay as they are. ONLY commits in
  `BASE..HEAD` may be rewritten; NEVER touch anything at or below `BASE`.
- ALWAYS bind the range right after a fetch that succeeded: a `rip -g` push
  writes no `origin/*` ref, and a stale one sinks the floor below pushed
  commits. Where `git fetch origin` fails, fetch per WISDOM § Git.
- A pushed head the user asked to rework (§ Force push) sets `BASE` to the
  commit the user names, or to `origin/<default head>`, in place of the pushed
  floor; the merge floor and the STOP checks hold, except the remote-head count.
- STOP — nothing safe to squash — when `BASE` is empty (no pushed commit anchors
  the floor: ask), when `BASE..HEAD` is empty, or when
  `git rev-list --count "$BASE"..HEAD` differs from the same count with
  `--not --remotes=origin` (a merged-in remote head sits inside the range).
- Print `OLD` to the user so the pre-squash state is recoverable by SHA (also in `git reflog`).

## 2. Plan the mapping

Read `git log --stat "$BASE"..HEAD` and the diffs. Group into logical commits:

- One coherent change per commit; group related edits (a fix + files it spans).
- **Cancel churn**: an add-then-revert pair over the range nets to nothing — drop both.
- **Collapse bumps**: incremental bumps of the SAME dependency become one commit at the final version.
- Put a test WITH the change it covers, not in a separate commit.
- Give each new commit a conventional-commit message (`type(scope): subject`, imperative — see the `commit` skill).

## 3. Print the mapping, then rebuild

The invocation is the go-ahead and `OLD` is the undo, so NEVER stop to ask —
print the mapping and continue to step 4.

ALWAYS print the mapping, and the final stack, so it reads in a 40-column terminal
(a phone): one block per new commit — its subject, then the old commits indented
under it. NEVER a side-by-side old → new layout; it wraps into noise. A full SHA
goes on a line of its own.

```
OLD tip:
<OLD>
BASE:
<BASE>

1. fix(parser): Handle empty input
   abc111 wip parser
   abc222 fix parser typo
   abc333 test parser
2. chore(deps): Bump serde to 1.3
   def444 bump serde 1.1
   def555 bump serde 1.2
   def666 bump serde 1.3
x. dropped, churn cancels
   aaa777 add debug print
   aaa888 remove it
```

## 4. Rebuild — non-interactive `reset --soft` (primary)

```bash
git reset --soft "$BASE"    # HEAD → BASE; whole old stack now staged, tree untouched
git restore --staged .      # unstage all; every change sits in the working tree
```

Then re-commit group by group, in a sensible order (foundational change first):

- **By path**: `git add <paths of the group>` then commit the staged index.
- **By hunk** (when one file spans two logical groups): `git add -p` to stage only that group's hunks.
- Commit the STAGED INDEX: `git commit -m "type(scope): subject" -m "why"`. Do NOT append `-- <files>`
  here — with hunk-level staging that would commit the whole file and defeat the split. (This is the
  one deliberate deviation from the `commit` skill's explicit-path rule, forced by hunk splitting.)
- Repeat until `git status` is clean (working tree empty) — every change must land in exactly one commit.

## 5. Alternative — cherry-pick onto a fresh worktree

When the working-tree collapse is awkward (e.g. reordering across many files), rebuild by replay:

```bash
git worktree add --detach "$(git rev-parse --show-toplevel)/.squash" "$BASE"
```

Cherry-pick only the keep-commits (`git cherry-pick <sha>…`), dropping churn commits, squashing a
run with `git cherry-pick -n <sha> <sha> && git commit`.
The step-6 gate applies identically; remove the worktree after: `git worktree remove --force .squash`.

## 6. Verify — the byte-identical gate (NON-NEGOTIABLE)

Reorganizing commits must NEVER change the resulting code. The new tree must equal the old tree:

```bash
git diff "$OLD" HEAD    # MUST print nothing
```

- Empty → the rewrite is content-preserving. Proceed.
- NON-EMPTY → the squash is WRONG. Recover and retry: `git reset "$OLD"`, then redo from step 4.
- Recovery any time: `git reset "$OLD"` (or `git reset <SHA from git reflog>`). The rebuild changes no file, so a plain reset restores the line; `pretool_nudge.py` blocks `--hard`.

Then the build/test gate — run this repo's `cargo build` + `cargo test` (or project equivalent) on the
new tip; it must still pass. Ideally each new commit builds: spot-check with
`git stash` off / `git checkout <new-sha> -- .` on a scratch worktree, or at minimum verify the tip.

## Rules

- ALWAYS record `OLD` and print the mapping BEFORE the first reset — NEVER wait for approval; the invocation already gave it.
- ALWAYS treat `git diff "$OLD" HEAD` being empty as the correctness gate; on any diff, `git reset "$OLD"` and retry.
- NEVER rewrite a commit that any `origin/*` head holds unless the user explicitly asks — fetch first; the `BASE` floor and its STOP checks enforce this by default.
- ALWAYS rebase a local line onto its base with a plain `git rebase origin/<head>`; conflicts follow `merge` § 0b.
- NEVER squash to hit a commit count; group by WHY. A three-commit stack that is already logical is left alone.

## Force push

A user's ask to squash or rebase a head that is already pushed IS the ask to
force-push it. `rip -g` refuses force, so:

- ALWAYS rewrite with the steps above, then push by SHA with a lease on the
  head's old SHA, through the credential `rip -g` uses: `git -c
  credential.helper= -c 'credential.helper=!gh auth git-credential' push
  --force-with-lease=refs/heads/<h>:<old-sha> "$(rip -g -u)"
  <new-sha>:refs/heads/<h>`. NEVER a bare `--force`.
- NEVER force-push the default head. ALWAYS name the refspec and both SHAs in
  the reply.
