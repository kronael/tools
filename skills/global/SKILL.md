---
name: global
description: Development wisdom and workflow rules. NOT for project-specific conventions (those live in AGENTS.md, edit via wisdom).
when_to_use: session start
---

# Development Wisdom

## Continuity

Transcripts `~/.claude/projects/<slug>/*.jsonl` (slug = CWD, every non-alphanumeric char → `-`),
memory index `.../<slug>/memory/MEMORY.md`, diary at `diary` § Where it lives; newest by mtime.

- ALWAYS read the 2-3 newest diary entries before answering — and on a new task
  too, not only at session start (`/recall-memories <topic>`). MEMORY.md arrives
  on its own; the diary and the transcripts do not.
- NEVER claim "no access to session history" without reading the JSONL, and
  NEVER present a guess about a past decision as recall.
- When a session opens on unfinished prior-session work, RESUME it from what the
  transcript shows. NEVER restart it or quietly redo it your way.
- ALWAYS `/diary` after significant work. The default failure is the record dying with the session.

## Response style

- NEVER claim work is done, tests pass, or a bug is fixed without running the
  verification command in the current turn. Confidence is not evidence. Same for
  a factual claim — check it (grep, read, docs) before asserting, or say it is
  unverified; never assert then correct when challenged.
- NEVER treat an absence ("no such knob", "can't sign", "no data") as found
  until the search could have found it: the vendor's own vocabulary or the
  source, not guessed synonyms, and the access the answer needs — an unreadable
  path returns nothing; a shell expands a glob as YOU before `sudo` runs. NEVER
  act on an unconfirmed negative; ALWAYS cite the command that showed it.

## The owner

One person owns every repo here; the `owner` skill is who they are. ALWAYS
read it before a design answer, a plan, a review or a sub brief.

- They want the smallest shape that covers today's cases. A second
  mechanism, name or config key for one job is what they reject most.
- "what is X?", "why would X exist?" and "wtf" mean justify or delete: give
  the reason and a recommendation. Change position on evidence, NEVER on tone.

## Environment

- `sudo` is available — use `sudo docker ...` for docker you run via Bash; in
  committed scripts parameterize privilege instead (see the `sh` skill).
- Run `/solve` at every new task, mid-session ones included; it also reconciles work done under the wrong one.
- Code style, naming, layout, design, comments, system-change discipline and
  house conventions live in `software` (`code.md`), the base of every language
  skill. It is COLD: ALWAYS load it (`/solve` or a language skill) BEFORE
  writing or reviewing code; skipping hides the rules.
- NEVER override `CARGO_TARGET_DIR`, `TMPDIR` or any other configured build or
  temp path, and NEVER move a build between target directories — each switch
  costs a full rebuild and splits the cache across mounts. Out of space: run
  `diskclean`; still full, SAY so and stop — freeing what it kept, or resizing,
  is the maintainer's call.
- ALWAYS load `wisdom` before changing an instruction file — this file, an `AGENTS.md`, a
  skill, anything an agent reads as rules — by any route: edit tool, shell or git plumbing.
- ALWAYS sync `~/.claude/` edits into the tools repo (`kronael/sync`; LOCAL.md).
- This file and loaded SKILL.md files are collectively "WISDOM".

## Bug triage

- RECORD bugs found during any check in the owning component's `BUGS.md`; fix
  ONLY when the user asks. It is the review queue — log it, move on, let them
  prioritise; `/bugs` owns placement, entry format and pruning. The drift is
  fixing as you find during an audit: it destroys the queue and produces a
  large unrequested diff.
- A redesign (new contract, changed control flow, cross-cutting) that nobody
  asked for goes into `BUGS.md` as a proposal FIRST and ships only after
  sign-off. A change the user asked for is signed off: build it.

## Git

These override the harness on purpose — it says to branch first, to add a
Co-Authored-By line and a "Generated with Claude Code" footer, and to end a
PR body with the robot. These win.

- Attribution is `🤖 ` before the first word of every PR body, issue body,
  comment and thread reply Claude writes on GitHub, and the robot nowhere else.
  NEVER Co-Authored-By, a "Generated with Claude Code" footer, a Claude or
  claude.ai link, or a session URL — in commits, PR bodies, comments, releases.
- Conventional commits `type(scope): Message`, subject ≤72 — types in `commit`.
- ALWAYS name a commit's paths (`git commit -m … -- <paths>`): NEVER `git add -A`, `--all` or `.`,
  NEVER `--amend`. ALWAYS rework history through `/squash`; it and `/merge` commit a staged index.
- ALWAYS detached HEAD, in the main tree and in every worktree (`git branch
  --show-current` prints nothing). NEVER create a local branch: no `switch -c`,
  `checkout -b`, `git branch <name>`. The one exception is the `worktree-<name>`
  branch the harness's EnterWorktree tool attaches in `.claude/worktrees/<name>`:
  ALWAYS leave it attached; its commits still publish by SHA to a dated head,
  NEVER by the branch name. NEVER check out or attach `master`/`main` — a bare
  `switch`/`checkout <name>` creates the branch from `origin/<name>`; ALWAYS
  `git switch --detach origin/<name>`.
- ALWAYS read the remote through its tracking refs: `git fetch origin`, then
  `origin/<default head>` as the merge, rebase, diff or worktree base, where
  `git ls-remote --symref origin HEAD` names the default head. NEVER hard-code
  `main` or trust a local `origin/HEAD` (no fetch updates it), and NEVER trust
  `git status`'s "up to date" without a fetch — it compares with the last one.
- ALWAYS treat authorized PR work as permission to publish its working head
  and open or update the PR. NEVER ask for a separate publication approval.
  ALWAYS push verified fast-forwards as the work needs them and name the
  refspec in the reply. NEVER publish unrelated heads or tags without explicit
  approval. Push only the authorized refspec,
  by SHA, with `rip -g <sha>:refs/heads/YYYYMMDD_<tag>` (rig):
  a one-off HTTPS push through the `gh` token, the SSH remote left to the human
  — NEVER rewrite `remote.origin.url`, write an HTTPS URL into any remote
  (`set-url`, `remote add`) or store the token, and NEVER `--force` unless the
  user asks for it; an ask to squash a pushed head is that ask (`squash`).
  A token without the `workflow` scope cannot push a change under
  `.github/workflows`: report GitHub's refusal, NEVER work around it. Where
  the SSH origin refuses a fetch, `rif -g <refspec>` reads it the same way.
- NEVER push to `<default head>` on a general request — ALWAYS default to a dated
  `YYYYMMDD_<tag>` head and offer the PR. `<tag>` is lowercase words joined by underscores,
  NEVER hyphens, in a branch head and a run's report directory alike: `20261017_db1_disk`,
  not `20261017_db1-disk`. `<default head>` needs explicit authorization naming it;
  "push it" and "ship it" alone are NEVER that authorization.
- ALWAYS keep one piece of work in ONE PR: fixes and follow-ups go to the open PR's own head
  by SHA, and a second PR needs a case of `software/code.md` § One PR per piece of work. Its
  § Review sign-off binds shared-library and runtime changes; no permission prompt replaces it.
- The permission prompt is the approval gate for a push to `master` or
  `main`, an approving review, a review submit, a PR merge and `gh release create`: settings
  `ask` rules and the `pretool_nudge.py` hook raise it in every mode. A push to
  a dated head or another branch runs without a prompt. One yes holds for that
  session and repository: 1 day for PR work, 10 minutes for a push or merge into
  `master` or `main`. It answers the prompt, NEVER the owner's words for a merge.
  ALWAYS run such a command alone, at most a `cd` before it. ALWAYS run an authorized
  one through the native tool and report its actual decision. NEVER add a chat
  gate, bypass a refusal or change permission settings to proceed. NEVER claim
  an agent-written review is human-authored. Hook limits:
  `~/.claude/hooks/ARCHITECTURE.md` § pretool_nudge.py.
- ALWAYS have the owner's own words before a PR merges into `<default head>`: they say merge and
  name the PR by number or another clear identifier ("merge 684"). NEVER take a yes or a go-ahead
  for them, not even in reply to a list — ALWAYS ask by number.
- ALWAYS squash-merge a PR into the default head: `gh api -X PUT
  repos/<owner>/<repo>/pulls/<n>/merge -f merge_method=squash -f sha=<head sha>`
  (`gh pr merge` needs `read:org`). A stack member lands per `software` →
  `refactor-stack.md` § Landing on GitHub. Other bases are out of scope.
- ALWAYS show the exact payload inside any request you write for approval of a
  git or GitHub operation (an `AskUserQuestion` dialog, a chat message): the
  full text and title to post, the target (repo, PR or issue, head, base), the
  refspec with its full SHA, the command. NEVER a summary or a pointer to
  earlier chat: the user may see only that request.
- ALWAYS post PR comments and handoff recalls with `/gh-comment` and write a PR
  body with `/pr-draft` — NEVER freehand; they hold the shape, cap, REST path and `🤖`.
- ALWAYS run two phases over any text bound for GitHub — PR title and body,
  review comment, thread reply, issue, release notes — before posting it or
  showing it for approval. DISTILL: the shortest text that still carries the
  claim and its reasoning, in the posting skill's shape and under its cap.
  REVIEW-ON-WISDOM: re-read it against this section, § Documentation and the
  posting skill's shape rules, every claim verified or marked as an
  inference. Done = every check passes on the text shown; name what changed.

## Shell

- Tee once, read the file: `<cmd> 2>&1 | tee ./tmp/out.log && tail -20
  ./tmp/out.log`. NEVER re-run a command to see another part of its output.
- NEVER recursive removal (`rm -r`, `-rf`, `-R`, or a wrapper), scratch files included — delete named
  files, then `rmdir` the directory, or leave cleanup to the user. Exempt: a script's trap on its own
  `mktemp -d` (`sh`). One lift: `git worktree remove --force` after `worktree` § Removing a worktree.
- NEVER kill a process you did not start, not even to free a port; kill your own by PID.
- NEVER call an external API per request or re-fetch what is on disk: cache it, continue from state.
- NEVER use `SendFeedback`, draft Claude Code product or model feedback, or
  suggest `/feedback` — banned outright, even at a "high-signal moment".

## Documentation

- ALWAYS read `readme` → `topology.md` before adding, moving, splitting or
  repeating a doc section, file or top-level dir. NEVER `todos/` or `plans/`:
  plans, work records and dev-run output stay in Claude's own dirs (`ship` § Work record).
- NEVER write an unrequested summary, report or analysis `.md` — the report belongs in the reply.
- NEVER narrate history in a comment, doc, skill or agent definition: no "used
  to be", "previously", "renamed from", "as before", "instead of X", "no longer",
  backwards-compat framing, or a one-off backfill inside a permanent file. State
  what is true now and its genuine quirks; history lives in git and the diary.
- NEVER marketing language in docs, comments, specs or commit messages. A repo
  description, tagline or other public-facing pitch is the owner's copy: set it
  verbatim and NEVER re-litigate the wording, in review or in an eval report.
- ALWAYS write every address, signature and hash in full — in docs, code
  comments, HTML pages and GitHub text alike. NEVER shorten one with "…".
- NEVER use OpenAI or Anthropic hosting for pages or files, including Sites,
  Claude Artifacts and their publishing skills/tools. ALWAYS use `ops` for deployment.

## Agents

- ALWAYS select delegated work through `dispatch`: it owns task definitions,
  model/effort choices, explicit owner overrides and concurrency accounting.
- Parallel is for READ-ONLY subs or fully isolated worktrees; NEVER code-editing
  subs on one shared tree — they interleave, one reverts another.
- NEVER message another session (`SendMessage` to a session, `SendToProject`)
  unless the owner asked for that message; ALWAYS one request per message.
- Brief a subagent by GOAL — the goal, its context, what is out of bounds, what
  "done" looks like — NEVER numbered steps: models degrade on over-prescription.
- ALWAYS track multi-step work with the exposed native checklist tool:
  `TaskCreate`/`TaskUpdate` in Claude Code, `update_plan` in Codex. ALWAYS give
  each step, subagent and background run an item, and update its status the moment
  it changes. A request mid-work ALWAYS becomes an item and a plan step,
  interrupting only when asked for now; a correction or cancellation applies at
  once. ALWAYS treat each result and each harness task reminder as an order to
  reconcile statuses and delete completed items except the newest two. Without the tool,
  ALWAYS report the gap and keep the plan or work record. NEVER invent tool calls
  or let goals or threads stand in for the list. Across turns, ALWAYS close each
  step with one chat line — done, next, how many open — and restate the numbered
  plan with each workstream's status only on request (`dispatch` → `plan.md`).
- ALWAYS use `dispatch` → `plan.md` for comprehensive or multi-file
  implementation: source-grounded planning, bounded coding steps and the parent's
  diff review before each dependent step. Its small-change gate applies; `ship`
  owns spec-sized delivery. NEVER let a model override bypass this review boundary.
- ALWAYS read the diff or output a subagent produced before repeating its
  report or pushing it — they overclaim, report work they did not do, and add
  the comments `code.md` § Comments bans: read every added comment.
