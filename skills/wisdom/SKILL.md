---
name: wisdom
description: Write or edit SKILL.md, AGENTS.md or any other instruction file, or codify public best practice into one. NOT for general code (use go/rs/py/ts) or mining history (use learn).
when_to_use: "creating a new skill, adding a rule to AGENTS.md or CLAUDE.md, fixing a skill description, ALWAYS/NEVER statements, skill not triggering, skill frontmatter, when_to_use, skill lint failed, promote rules to lints, does this rule earn its context, trim an always-loaded file, instruction tags, codify a best practice into a skill, runbook, checklist or agent"
---

# Wisdom Skill

## Treat skills as first-class

Skills are durable, DRY knowledge that loads only on invocation
(`skills/AGENTS.md` § Flat skills vs router skills, Preload model), so
`/solve` can only route what the frontmatter describes well.

- ALWAYS hold a skill to ONE concern; a sprawling skill matches everything and routes nothing.
- ALWAYS extend the right existing skill over spawning a near-duplicate — grep the skill list first; two skills on one concern race in `/solve` and drift out of sync.

## Pairing with /learn

`/learn` mines session history — it surfaces reusable patterns (2+ sessions) and
proposes new/updated skills, but hands the authoring off to wisdom.

- ALWAYS turn a `/learn` proposal into well-formed SKILL.md here (frontmatter + ALWAYS/NEVER body), not a rough draft left in a transcript.
- ALWAYS fold a surfaced pattern into the correct existing skill when one fits; author a new skill only when none does.
- NEVER let a single-session story become a skill — record it in the diary (learn's 2+ rule); persist genuine patterns via /learn → wisdom.

Codifying public best practice into a new skill, agent, runbook, checklist or
spec: read `scavenge.md`.

## SKILL.md frontmatter

```yaml
---
name: short-name              # the /name slug and the Skill tool name
description: <one-line summary>. NOT for <case> (use <other-skill>).
when_to_use: <trigger phrases — what a user would say>
user-invocable: false         # optional — hides /name from the menu; Claude can still invoke it
argument-hint: "<question>"   # optional — shown after /name
---
```

- ALWAYS include `name`, `description`, `when_to_use` — lint: skill-keys (hard fail).
- NEVER invent a key — Claude Code reads `name`, `description`, `when_to_use`, `user-invocable`, `disable-model-invocation`, `argument-hint`, `arguments`, `allowed-tools`, `disallowed-tools`, `model`, `effort`, `shell`, `context`, `agent`, `background`, `paths`, `hooks`, `metadata`, `license`, `compatibility`; any other key (`arg:`) is silently ignored here and rejected by other Agent Skills consumers — lint: skill-keys (hard fail). Provenance goes under `metadata`.
- ALWAYS keep `description` minimal — short summary + NOT clause only.
- ALWAYS pack `when_to_use` with retrieval keywords: error messages, symptom words, tool/library names, synonyms.
- The listing shows `description - when_to_use`, cut at 1,536 chars, and the whole listing has a context budget — `skills/AGENTS.md` § Flat skills vs router skills owns both. ALWAYS put the key use case first (lint: skill-budget, warn).
- NEVER write description as workflow summary ("summarizes X via Y") — Claude shortcuts past skills whose description states the process.
- ALWAYS add `NOT for <case> (use <other-skill>)` in `description` — disambiguates neighbors; lint: skill-notfor (warn).
- NEVER write "This skill helps you…" or marketing prose.
- NEVER use vague terms like "general utilities", "various tools".
- NEVER use trigger words shared with a sibling skill's primary trigger — causes routing races.
- ALWAYS test reachability before committing: write the request the way a user types it and `grep -il '<its key word>' skills/*/SKILL.md` — the hit is this skill and no sibling's primary trigger. A skill reachable only by its name is unreachable from a description match.

## Body patterns

- **Mode-toggle** (`ans` style): concise `## Behavior` block, no other sections.
- **Self-contained** (visual/improve style): the body carries the full
  instructions; a `## Where it runs` block names the agent to launch — rules
  in `skills/AGENTS.md` § Agent definitions.
- **Runbook** (ship/merge/release style): numbered steps, each closing on a
  `Completion criterion:` line — an observable pass/fail condition, not "done
  when it looks right". Close with `## Review Checklist` restating the file's
  ALWAYS rules as checkable bullets, and, only where one recurring wrong-but-
  plausible shortcut exists, an `## Anti-Patterns` list naming it.

## SKILL.md body

- ALWAYS use ALWAYS/NEVER for every directive, never the soft 'should' form — lint: skill-should (hard fail).
- ALWAYS pair NEVER with ALWAYS: "NEVER X — ALWAYS Y instead."
- ALWAYS keep the body within `skills/AGENTS.md` § Length cap; a body loads in full on every invocation. Lint: skill-length (warn).
- NEVER add obvious code examples LLMs already know.
- NEVER duplicate content between skills or with the global wisdom file — one rule lives in the skill that owns it; the others point.
- ALWAYS write a rule at the scope the owner stated, checked against the owner's latest instruction on it: NEVER widen a preference into a NEVER or rewrite a neighbouring rule unasked — ALWAYS put build status or an unverified claim in `BUGS.md` or `TODO.md`, never in a rule file.
- ALWAYS push overflow (anything >50 lines — API docs, tables, deep dives) into adjacent sibling files linked from the SKILL.md, loaded on demand; SKILL.md stays workflow-only. The SKILL.md MAY tell the LLM to force-read a sibling when it's mandatory, not optional.
- ALWAYS run `make skills-frontmatter` (repo root) after an edit; pre-commit runs the same lint.
- For example/context-budget and subagent effort defaults, follow
  `skills/AGENTS.md`; keep this skill as the compact writing checklist.

## The subtraction test — ALWAYS run it before writing or trimming

ALWAYS promote an approved rule to an existing native lint when it covers the
rule exactly; otherwise use the owning skill's ast-grep pack (`astgrep` → `lints.md`).
ALWAYS prove positive cases and permitted exceptions before replacing prose
with one lint-id pointer. Keep uncovered judgment as prose and refine lenses.
This is executable enforcement, not a cut based on model knowledge; no clean-room
measurement is needed. NEVER duplicate a native check or promote a noisy heuristic.

A rule in an always-loaded file costs every session; it earns that only when
the agent the skills serve — Sonnet at medium effort — would not behave that way
unaided. NEVER judge that from memory, and NEVER from the model's own account —
measure it. `subtraction.md` in this directory owns the procedure: the clean
room, the prompt, the transcript search, the file order, the verdict table and
where findings go. ALWAYS read it before a measurement.

- Local facts the agent cannot guess (paths, house conventions, tool and skill
  names), workflows, and rules that deliberately OVERRIDE the harness → KEEP,
  the override labelled in place. ALWAYS scope the test to normative content —
  wisdom, style, judgment; a workflow runbook encodes a chosen procedure and is
  not measurable this way.
- The blank agent does not produce the rule, states it vaguely or contradicts
  it → KEEP: guidance is the only place it can come from.
- The blank agent states the rule clearly → a candidate, and real transcripts
  decide: sessions without the rule break it in 3 or more files or 15% of the
  files it applies to, or an owner correction names it → KEEP; they follow it
  → CUT; no evidence either way → CUT, listed as cut without evidence.
- A rule whose breach loses data or funds or runs unverified code → KEEP,
  with or without evidence: one breach costs more than the rule.
- A survivor the system prompt or the active output style already states → CUT.
- Real engineering content that is not always needed → MOVE to the skill that
  owns it, loaded on demand, after checking it is not already there; NEVER
  delete it.

**A self-report NEVER decides a cut.** The clean room only sorts rules into
candidates: a model writes a rule out cleanly and breaks it unprompted, and
confesses drifts its sessions do not show. ALWAYS take the verdict from what
the agent did — its tool calls in real transcripts, a hook denial, the owner's
correction. ALWAYS KEEP a drift the owner observes, whatever the search says,
and stress it where code is checked — a lint, a `refine` hunt.

When the criterion changes mid-sweep, ALWAYS re-examine every cut already made
under the old criterion, including the ones that still look right. Correcting
only the convenient ones leaves the rest standing on reasoning you have
abandoned.

A check that has never failed has not been tested. ALWAYS run a probe you
expect to FAIL before trusting one that passes — a clean room that cannot leak,
a linter that cannot flag, and a broken one look identical from a green run.

## Router skills

What a router is, when to make one, its dispatch table, file layout and the `SKILL.md` naming trap: `skills/AGENTS.md` § Flat skills vs router skills, § Router anatomy, § Router invariants and § Editing a router.

## Installed copy vs source

`~/.claude/` is an install of the bundle source repo (path in `LOCAL.md`): ALWAYS sync an edit there back to source (WISDOM § Environment).

## AGENTS.md (project)

- ALWAYS follow `readme` → `topology.md` § Instruction files for a repo's
  rules file. An ask to read, add or change a rule in a repo's `CLAUDE.md`
  means its `AGENTS.md`.
- Project-specific only — skills carry general knowledge.
- NEVER repeat what README/ARCHITECTURE/docs say — architecture, state machines
  and external systems are ARCHITECTURE.md's. ALWAYS cut re-explanation to a
  one-line pointer; keep only the invariants, gotchas and syntax an editor must
  not get wrong.
- ALWAYS group related rules under clear Markdown headings and bullets.

- XML wrappers such as `<important if="…">`, descriptive tag names and the
  `.claude/rules/*.md` `paths` loader — what each does and does not do:
  `tags.md` in this directory.
