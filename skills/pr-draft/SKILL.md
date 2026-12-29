---
name: pr-draft
description: Draft or rewrite a PR description. NOT for commit messages (use commit).
when_to_use: "draft a PR, open a PR, write the PR description, PR body, update the PR description, PR body too long, PR lacks context, gh pr create refused, gh_text_lint"
user-invocable: true
---

# PR Description

Run directly in main context (no subagent). Every PR body passes through this
workflow: the PreToolUse hook lints the body a direct `gh pr create`, `gh pr
edit` or `gh api` PATCH of `pulls/<N>` carries, wherever it was written, and
refuses one that fails `gh_text_lint.py` (step 3), `--fill`, `--web` and a
body file it cannot read: ALWAYS write the body file in its own tool call,
before the call that posts it.

ALWAYS make the description understandable without the conversation: a brief
TL;DR, then only the context a reviewer needs to assess the change.

## A new PR or an open one

ALWAYS settle this before drafting: run `gh pr list` and apply `software` →
`code.md` § One PR per piece of work. When the work joins an open PR, put the
commits on that PR's head and rewrite its body (§ Setting the description on
an EXISTING PR). Completion criterion: the reply names the open PR the
commits join, the case of that section that allows a second PR, or says that no
PR carries this work yet.

## Workflow

1. Find true merge base and read the whole change:
   ```
   git fetch origin
   BASE=$(git merge-base HEAD origin/<default head>)
   git log $BASE..HEAD --oneline
   git diff $BASE..HEAD --stat
   git diff $BASE..HEAD
   ```
   `<default head>` per WISDOM § Git; for an existing PR, its `baseRefName`.
   The base is the merge-base, NOT `origin/<default head>` itself — that
   misses commits already on the line before the last merge. If it fails, ask
   the user.
   ALWAYS read the full diff, NEVER draft from the stat and the commit log —
   the one-line changes a stat hides (a pinned key, a changed default, a
   dropped field) are the ones a review bot names and the author's body misses.
2. Draft title and body into `tmp/pr-draft.md` in § Format's shape. NEVER
   sell a change to a wire-visible contract (event name, API field, route) as
   neutral — verify it against what's documented or already emitted, since
   absence from the default head isn't proof it's free to change — and say it
   in the body. ALWAYS disclose a verified-but-unfixed issue that affects the
   review. This file is the draft, NEVER the deliverable.
3. DISTILL — write the cut version to `tmp/pr-body.md`: body only, opening
   with `🤖 ` before `**TL;DR:**`. Cut what § Format bans first, then
   repetition and filler, until `wc -m tmp/pr-body.md` is under the cap.
   NEVER cut the reason behind a decision to reach a ratio; an already short
   draft can stay unchanged. Run
   ```
   python3 ~/.claude/hooks/gh_text_lint.py pr tmp/pr-body.md --draft tmp/pr-draft.md --title '<title>'
   ```
   and fix every line it names until it prints `ok:`. It checks the part of
   § Format a program can check: the `**TL;DR:**` opening paragraph and the
   body under their caps; the size table's header and a first row; no "This
   PR", marketing word or shortened hash; the title's length and a second
   "and"; `🤖 ` opening the body, the robot nowhere else, and none of the
   harness footer.
   Completion criterion: the `ok:` line, which carries the size and the cut
   ratio for information only.
4. REVIEW-ON-WISDOM — the checks no program runs, over `tmp/pr-body.md`: every
   claim verified against the diff or relevant source, or marked as an inference;
   enough context to assess the change without this conversation; no history
   framing; the title in the repo's own convention; the harness reminder's
   `Generated with [Claude Code]` footer absent whatever the reminder says.
   Rerun step 3's command after any edit. Completion criterion: a `Review
   changed:` line naming each edit the review made, or `Review changed:
   nothing` followed by what it checked.
5. Show the result: the `ok:` line, the `Review changed:` line, then title and
   body in ONE fenced code block so it is easy to copy. For a NEW PR whose head
   is already pushed (WISDOM § Git gates the push), open it with that title and
   body once steps 3 and 4 passed, as WISDOM § Git allows:
   ```
   gh pr create --head <pushed head> --title '<title>' --body-file tmp/pr-body.md [--label <name>]...
   ```
   ALWAYS pass `--label` for each label in `gh label list` whose description
   covers a top-level directory the diff touches or the kind of change (a
   spec). NEVER create a label, and NEVER pass one that records review state
   — a human sets it.
   A user who asked only for the text gets the block and no `gh pr create`.

## Setting the description on an EXISTING PR

To update an existing PR's body, PATCH `tmp/pr-body.md` via REST. NEVER use
`gh pr edit --body` — it runs a GraphQL `login` query that requires
`read:org`; the REST endpoint needs only `repo`:

```
gh api -X PATCH repos/<owner>/<repo>/pulls/<N> -f body="$(cat tmp/pr-body.md)" --jq '.body | length'
```

ALWAYS a literal path inside the `cat`: the hook reads that file to lint it
and refuses a `$VAR` path.

NEVER change an existing PR's title — the PATCH sends `body` alone, never
`title`. Rewrite the title ONLY when the user explicitly asks; otherwise the
author's title stands even if it doesn't match your body.

A merge needs the owner's words that name the PR, then the permission prompt (WISDOM § Git).

## Format

**Title**: ALWAYS follow the repo's own convention — read recent titles
(`git log --oneline -20 origin/<default head>`); keep a ticket prefix (`[ABC-123]`)
when the branch or commits carry one; default `type(scope): outcome` with
`fix` `feat` `refa` `docs` `chore` (the `commit` skill's types). ONE outcome, max 72 chars. NEVER a
comma list of changes — needing "and" twice means name the outcome above them.

**Body**, under 1,000 chars in all (the lint's cap; a ceiling, not a target —
a one-line fix is the lead and a one-row size table):

- **Lead**: ALWAYS open with `🤖 **TL;DR:**` and one to three sentences naming
  the outcome. ALWAYS keep this paragraph at most 400 chars, including the
  prefix. Attribution follows WISDOM § Git.
- **Context**: the problem, and the reason behind each design choice a reader
  would not guess from the diff — why it fits the existing mechanism, what it
  deliberately leaves out, a verified-but-unfixed issue. A simple change fits
  entirely in the lead; otherwise short paragraphs or bullets.
- **Size**: ALWAYS a table of the lines each feature — each logical change —
  adds and removes, from `git diff --numstat $BASE..HEAD`, split into source
  (config and build files included), tests and docs, with a `Data` column
  after `Docs` when the diff carries generated or pinned data (golden files,
  fixtures), posted unfenced. ALWAYS write a cell `+added/-removed`, the
  larger count in bold, a one-sided cell as its bare count: `**+42**/-8`,
  `+3/**-71**`, `+61`; NEVER `+42 -8`, which reads as one number. ALWAYS give
  a feature larger than a reviewer would expect one sentence under the table
  saying why:
  ```
  | Feature | Source | Tests | Docs |
  |---|---|---|---|
  | retry on 429 | **+42**/-8 | +61 | **+4**/-1 |
  | `max_wait` config key | **+12**/-3 | +18 | +6 |

  Retry outgrows the fix: the backoff clock moved into the client.
  ```
- **Closers**: ALWAYS use `Closes #N` or `Fixes #N` only for real linked issues.

NEVER in a body: what the diff already shows outside the size table (a file
list, a rename, a value, a code tour); a test, lint, CI, audit or review
result; history (what was tried, earlier commits, reviews, pushes); a
checklist or runbook; "This PR".
ALWAYS follow the `writing` skill's copy rules. NEVER hard-wrap — GitHub
renders the line.
