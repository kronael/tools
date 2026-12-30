# Skills

Context for Claude Code, one `<name>/SKILL.md` each. How a skill loads:
[`AGENTS.md` § Flat skills vs router skills](AGENTS.md#flat-skills-vs-router-skills),
Preload model. Some are user-invocable as slash commands (`/refine`,
`/diary`, ...).

## Why these exist

LLMs forget. Every conversation starts cold, every long generation
drifts from the rules, and the right skill rarely fires on its own.
Each skill in this directory addresses one of five problems:

- **Style alignment** — language conventions the model wouldn't guess
- **Session continuity** — facts and history across conversations
- **Multi-pass refinement** — first-pass code drifts from AGENTS.md
- **Frequent shortcuts** — common instructions named once
- **Discovery nudging** — handled by hooks, not skills (see below)

## Session continuity (memory + diary + recall-memories)

LLMs have no memory between conversations. Three pieces cover this:

- **memory** (Claude Code's auto-memory under
  `~/.claude/projects/<slug>/memory/`): durable facts about the user,
  project and feedback rules; `learn` owns the types and the file format.
- **diary**: chronological work log under `~/.claude/` (`diary` § Where
  it lives).
  Different from memory: diary is *what happened today*, memory is
  *what's true forever*.
- **recall-memories**: explicit search across diary + memory + Claude
  Code, Codex and Antigravity session records, down to single tool and agent results,
  so an earlier run is reused instead of repeated. `recall.py` beside the
  skill parses the records. Memory and diary don't auto-fire on relevant
  prompts — recall-memories is the "look it up" verb.

## Multi-pass refinement (refine, improve, readme)

LLMs drift from AGENTS.md and codestyle on a single pass. Even when
the rules are loaded, a long generation introduces noise: extra
comments, inconsistent naming, broken imports, stale doc counts.
Refinement is a deliberate second pass that re-reads the rules with
the diff visible.

- **improve**: DO → CRITICIZE → EVALUATE → IMPROVE → VERIFY → REPEAT on changed code
- **evolve**: many versions of one target, each a scored commit; the owner starts it with `/evolve`
- **readme**: sync README/ARCHITECTURE/CHANGELOG with what shipped
- **refine**: orchestrates both, validates build/test, commits `refa: …`

Reach for these when: about to PR, after a feature lands, after a
long generation pass.

## Shortcuts

Macros for instructions you'd otherwise type out every time:

- **fin**: "finish all pending tasks without stopping for confirmation"
- **dispatch**: "select a worker by task, show its model and effort, then delegate"
- **next**: "park a discovered bug/TODO for later without stopping current work"
- **ans**: "answer-only read-only mode — explain, never edit code or run shell"
- **continue**: "resume every interrupted/paused task; if none, confirm the session is clean, suggest /recall-memories, and present where to go next"
- **bugs sweep**: "dispatch a background audit for one bug category across the whole repo, filing each hit in BUGS.md"

## Discovery nudging (hooks, not skills)

On its own the model often misses the right skill (Preload model, above).
Hooks add explicit nudges: keyword →
skill routing on prompt submit, file extension → language skill
on file touch, a diary check on stop. Without them the LLM picks
the wrong skill or none. With them, common workflows surface
automatically. The hook list and wiring live in `../hooks/README.md`.

## Skill categories

The one list of every skill is the index in [`solve`](solve/SKILL.md) § 3,
which the agent picks from; a lint fails when a skill is missing there. Each
dir has a `SKILL.md` whose frontmatter (`name`, `description`, `when_to_use`)
is the authoritative entry. What the kinds of skill are for:

- **Languages** (`go`, `py`, `rs`, `sh`, `sql`, `ts`, `tsx`) —
  codestyle only: naming, idioms, test layout, build flags.
- **Domain** (e.g. `ops`, `solana`, `ui`, `htmx`, `browse`, `diagrams`,
  `astgrep`, `demo`, `ingest`, `emacs`) —
  patterns for a kind of program or tool. They compose with language skills: a
  structural codemod loads `astgrep` + the target language. The CLI, service,
  collector, codemap and Serena runbooks are cold files of `software`. `ingest` (any file → Markdown via `uvx markitdown`; URL →
  transcript/audio/video via `yt-dlp`) is adapted from
  [steipete/agent-scripts](https://github.com/steipete/agent-scripts).
- **Workflow** (e.g. `solve`, `commit`, `diary`, `refine`, `review`, `ship`,
  `release`, `specs`, `grill-me`, `merge`, `squash`, `bugs`, `recall-memories`,
  `wisdom`) — triage, design decisions, multi-pass refinement, git flow,
  memory, scaffolding, codifying public best practice.
- **Delegation** (`dispatch`, `claude`, `codex`, `agy`, `pi`) — `dispatch` owns task
  definitions, model/effort choices and capacity. Provider skills own native
  and CLI launches. See [dispatch](dispatch/SKILL.md) for the single routing
  matrix and [`AGENTS.md` § Agent definitions](AGENTS.md#agent-definitions)
  for native bindings. `fin` owns persistence within the task's scope.
- **Evaluation lenses** (`eval/` — CEO, CTO, red team, design craft, novice
  UX, hiring, or every lens at once) — judge a product, codebase, UI or
  engineer from a fixed perspective.
- **Routers** — one preloaded
  `SKILL.md` dispatching to cold data files read on demand. `create/` holds the
  creative artifact generators (HTML, SVG, ASCII, video), mostly ported
  from
  [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent/tree/main/skills/creative)
  and **local-only** — no generator needs a paid API, a cloud account or an
  external app; local CLI deps (ffmpeg, manim) are fine.
  `software/` holds engineering runbooks for code, tests, CI, typing, deploys,
  observability, and the attribution/NOTICE practice for ported work
  (`credits.md`); `specs/` the design record; `readme/` syncs docs after
  shipping and holds the doc file topology, single-page shape and the HTML
  pages (onepager, doc page); `review/` gives or takes a code review;
  `research/` holds the quantitative-research runbooks: method (evidence),
  layout (organisation), traps (silent wrong numbers). Structure rules:
  [`AGENTS.md`](AGENTS.md) in this directory.
- **Shared references** (`writing`, `humanize`, `owner`) —
  `owner` is the person behind WISDOM: how they decide, what they check first,
  what draws a correction and how they want to be told things; the wisdom file
  points at it before a design answer, a plan, a review or a sub brief.
  `writing` owns the prose rules and, in its cold `page.md`, how a document or
  page is laid out; `humanize` is the AI-tells catalogue it finishes with.
  `caveman` holds the chat reply rules; the selected output style
  `../output-styles/caveman.md` and the prompt hook line only point at it.
- **`global`** — special case, not installed as a skill: its body
  becomes the wisdom file `~/.claude/CLAUDE.md` at install.

## Skill workflow diagram

Skills cluster into phases. Main spine: orientation → planning → coding → quality → output.
Side-channels (escalation, communication) fire at any stage.

```
┌─ orientation ───────────────┐
│ solve recall-memories       │
│ ans                         │
└──────────────┬──────────────┘
               │
┌─ planning ───▼──────────────┐
│ grill-me specs ship         │
└──────────────┬──────────────┘
               │
┌─ coding ─────▼──────────────┐         ┌─ delegation ────────┐
│ go rs py ts tsx sh sql      ├────────►│ dispatch            │
└──────────────┬──────────────┘         │ claude codex agy    │
               │                        │ fin                 │
               │                        └─────────────────────┘
┌─ quality ────▼──────────────┐
│ review improve              │
│ refine visual software      │
│ bugs                        │
└──────────────┬──────────────┘
               │
┌─ output ─────▼──────────────┐         ┌─ communication ─────┐
│ commit pr-draft release     │         │ diary readme wisdom │
│ gh-comment                  ├────────►│ learn tweet         │
└─────────────────────────────┘         └─────────────────────┘
```

**orientation** — load context before acting. `solve` is the universal entry point;
`recall-memories` searches diary/memory/sessions; `ans` answers without modifying.

**planning** — `specs` for design docs; `ship` to drive a change end to end, mostly unattended.
Skip for one-off tasks.

**coding** — language skills (go, rs, py, ts, tsx, sh, sql) carry per-language rules;
`software` routes the shape runbooks (CLI, service, collector) for what you're building.
They compose: a Rust CLI loads `rs` + `software` → `cli.md`.

**quality** — `review` covers the whole loop: `review give` produces findings
(local diff, or a GitHub PR with `gh`), `review take` applies them (a local list
or a PR's comments); it supersedes the built-in `/code-review` for local work.
`improve` for a targeted fix; `refine` for the finalizing pass — read-only
subagents per context of the change, and every claim it makes re-derived
against the tree, or on request one audit per lens (feature implementation,
minimality, code structure, reviewability); `visual` for UI; `software`
(`testing.md`) for test patterns; `bugs` for the record-don't-fix queue.

**output** — `commit`, `pr-draft`, `release`, `gh-comment`, `gh-issue`. Use once work is verified.

**communication** — fires after milestones at any stage. `diary` logs decisions;
`readme` syncs docs; `wisdom` edits skills; `learn` mines history; `tweet` drafts threads.

**delegation** — `/dispatch` selects a task route from any stage and reports
its model and effort. `claude` and `codex` execute that selection. Explicit
owner choices override defaults; full capacity queues work without downgrading.
`fin` drives the authorized work to completion.

## Working with skills

- Frontmatter, body and listing-budget rules: `wisdom/SKILL.md`.
- `user-invocable: false` hides a skill from the `/` menu; Claude can still invoke it.
