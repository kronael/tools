---
name: commit
description: Git commits. NOT for PR descriptions (use pr-draft).
when_to_use: "commit this, make a commit, committing changes"
user-invocable: true
---

# Commit

## When

- `/commit`: ALWAYS proceed
- Auto (hook): throttled ~once per 10 min — split accumulated work into coherent commits, don't dump it all in one.
- Otherwise: finished, verified, user-directed work is committed by default, split per Splitting below — NEVER ask "should I commit?" as a separate question. Hold off only for a user-owned call: unclear scope, not what was asked, an unapproved redesign. `/refine`, `/ship`, `/release` commit by design.

## Splitting

One commit = one logical change. Group by WHY, not by directory:

- ALWAYS separate fix, refa, simp, docs and test commits.
- a fix + its test → one commit
- a doc/SCREENS/ARCHITECTURE update for a behavior change → same commit

## Format

ALWAYS read the repo's commit-msg gate before its first commit
(`commitlint.config.*`, `.commitlintrc*`, `.husky/commit-msg`); where it
disagrees with this section, the gate wins. Under
`@commitlint/config-conventional`: no `refa`/`simp`/`fixup`/`merge` types
(`refactor` instead), lowercase subject, body lines ≤100; a merge keeps git's
default `Merge remote-tracking branch …` subject, which commitlint ignores.

Use `type(scope):` — scope is optional, omit only when the change is truly cross-cutting.

Format shapes:
- `fix(scope): Fix why it broke`
- `feat(scope): Add what`
- `refa(scope): Restructure what`
- `simp(scope): Simplify what`
- `chore: Maintain what`
- `docs(scope): Document what`
- `test(scope): Cover what`
- `perf(scope): Speed up what`
- `style: Format what`
- `build: Change what`
- `ci: Change what`
- `revert: <subject>`
- `merge: <subject>`
- `release: vX.Y.Z`

Subject: ≤ 72 chars, imperative mood, capitalize first word after the colon. Test: "If applied, this commit will: _____"

Body (second `-m`): explain *why* — the diff shows what. Both follow `writing` § Language.
`git commit -m "subj" -m "why" -- files`

Breaking changes: `feat!:` / `fix!:` + footer `BREAKING CHANGE: what breaks and migration path`

Fixup: `fixup: <exact HEAD subject>` — correction to the immediately preceding commit.

## Workflow

1. `git status` + `git diff` + `git log --oneline -5`
2. Commit: `git commit -m "msg" -- file1 file2`
3. If pre-commit reformats, retry once; fix any other failed check first. NEVER `--no-verify`
4. If index.lock: `rm -f .git/index.lock`, retry once

## Rules

- NEVER `git commit` without `-m "msg" -- file1 file2` (explicit files); a new
  file takes `git add <path>` first. `squash` and `merge` alone commit a staged index
- ALWAYS hold every commit to WISDOM § Git — it owns the history and branch rules
- NEVER commit if unrelated dirty files exist alongside the cohesive chunk
- Ignore other agents' uncommitted changes
- Worktrees — creation, reconciliation and removal — are the `worktree` skill's.
