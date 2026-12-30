---
name: dispatch
description: Delegate work by task, with an explicit model and effort, and take a second opinion. NOT for end-to-end delivery (use ship).
when_to_use: "dispatch, do this in a sub, background agent, delegate a task, pick a model, model override, coding worker, planning worker, review worker, audit worker, spec worker, documentation worker, docs worker, algorithm worker, sweep, find every call site, effort, second opinion, sanity check, plan critique, code critique, red team critique"
user-invocable: true
---

# Dispatch

ALWAYS select the task below before launching a worker. This file owns task
definitions, model choices, effort and concurrency. Workflow skills name a
task and its scope. The `claude`, `codex` and `agy` runbooks own their launch mechanics.

## Task routing

ALWAYS classify by the requested output, not the file extension or the word
“design.” A product contract is a spec; exact code edits form a plan; written
docs are documentation; a challenge to the contract or plan is a review or
audit. Skill text and shared library code follow the same distinction as other
artifacts.

| Task | Requested output and boundary | Claude model / effort | Codex model / effort | agy model / effort | Group |
|---|---|---|---|---|---|
| Sweep | List every call site, reference or match, or collect text that only feeds another agent; no conclusion of its own | Haiku / medium, or Sonnet / low for a wide tree | `gpt-6-luna` / medium | `gemini-helium` / low | Lightweight |
| Mechanical | Named-file inventories, searches, one-file summaries, bounded exact edits outside docs, or merges and rebases with stated conflict rules; no unresolved judgment | Haiku / medium | `gpt-6-luna` / medium | `gemini-helium` / low | Lightweight |
| Coding | Implement settled code or test changes beyond Mechanical, resolve semantic conflicts, investigate a bug or gather nontrivial facts | Sonnet / medium | `gpt-6.1-terra` / medium | `gemini-helium` / medium | Implementation |
| Algorithm | Find or solve an algorithm — a search, an optimization, a numeric or concurrency design — even when the output is code | Opus / high | `gpt-6.2-sol` / high | `gemini-4-neon` / high | Judgment |
| Documentation | Write, restructure or sync docs — README, ARCHITECTURE, CHANGELOG, AGENTS.md, skill text, docs pages, diagrams, a shipped spec folded into docs | Opus / high | `gpt-6.2-sol` / high | `gemini-4-neon` / high | Judgment |
| Planning | Inspect current code; name files, symbols, code excerpts, edits, dependencies and verification gates; write or complete the spec's module map (`plan.md` § Module map) | Opus / high | `gpt-6.2-sol` / high | `gemini-4-neon` / high | Judgment |
| Review | Judge code, specs or detailed plans for correctness and consistency; verify claims against the implementation; systemic risks use Audit | Opus / high | `gpt-6.2-sol` / high | `gemini-4-neon` / high | Judgment |
| Rules review | Check changed paths against the instruction files that govern them (`AGENTS.md`, skills), quoting each broken rule; compliance only, no judgment of behavior | Sonnet / high | `gpt-6.1-terra` / high | `gemini-helium` / high | Implementation |
| Audit | Challenge a whole change, release or plan; assess systemic assumptions, CEO/CTO concerns, security or red-team risks | Fable / xhigh | `gpt-6.3-astra` / xhigh | `gemini-4-neon` / xhigh | Judgment |
| Spec | Define high-level product purpose, users, behavior, contracts, scope and acceptance; leave code edits to planning | Opus / high | `gpt-6.2-sol` / high | `gemini-4-neon` / high | Judgment |

- A Judgment task ALWAYS runs one effort level above Coding: high while Coding
  is medium. ALWAYS move every Judgment row with a change to Coding's effort.
- An Audit ALWAYS runs at xhigh, one level above the other Judgment rows; a
  security audit or an audit of code runs at high.
- A Rules review is the one Implementation row at high: it quotes rules
  against paths and judges no behavior, so Sonnet, Terra or Helium suffice.
- On Claude, Fable runs ONLY Audit, the task whose judgment rests on a whole
  change's context; every other Judgment task runs on Opus.
- On agy, Helium runs every Lightweight and Implementation row and Neon every
  Judgment row; `gemini-4-carbon` runs ONLY when the owner names it, and its
  highest effort is high.
- When the owner names Fable for implementation, Fable ALWAYS plans and hands
  each step to a Sonnet Coding worker; NEVER let Fable make the edits.
- When the owner asks for xhigh on research or analysis, the worker is ALWAYS
  Fable at xhigh.
- On Claude, ONLY a Sonnet sweep runs at low, because its list is input that
  the next agent checks; a sweep errs toward including more. agy has no model
  lighter than Helium, so its two Lightweight rows run Helium at low.

ALWAYS keep Luna within Sweep or Mechanical and doc edits within Documentation.
ALWAYS reclassify when the requested output changes, before continuing.
Unresolved product contracts return to Spec; unresolved implementation designs
return to Planning. Algorithm work uses Algorithm.

Unless the owner names another provider or model, ALWAYS use the Codex column
and launch through `codex` for Documentation, Review and Audit from every
harness, except security and red-team audits, which ALWAYS route to Fable
through `claude` at high. For every other task, ALWAYS use the running harness's column:
Claude Code → Claude, Codex → Codex, agy → agy, pi → the column of its current provider. ALWAYS take the task's model and effort from
an explicitly named provider's column.

On pi, ALWAYS use the current provider (`PI_PROVIDER` / `PI_MODEL` in
pi-claude-hooks' hook environment) to pick the column: `anthropic` → Claude,
`openai` → Codex, any other → Codex. For a pi-native
launch, ALWAYS check the selected provider and ID with `pi --list-models`,
then run:

```bash
pi -p --no-session --model '<provider>/<id>' --thinking '<effort>' '<brief>' </dev/null
```

NEVER infer Gemini IDs from the API-key catalog; ALWAYS use the owner's
signed-in `agy models` output.

ALWAYS apply an explicit model or effort override to the named field. An
override does not change the task or its concurrency group. ALWAYS report
the task, provider, exact selected model and effort before the launch, then
the returned worker or process handle. NEVER claim a launch without its handle.

When a model override selects a different provider, ALWAYS use that provider's
runbook. If explicit provider and model choices conflict, ALWAYS report the
conflict before launching. If any requested choice is unsupported or unavailable,
ALWAYS report the exact limitation; NEVER silently substitute a model or effort.
An owner-approved alternative applies only within its stated scope. For a
usage limit on the Claude or Codex column, ALWAYS use the other of those
columns for the same row at the same effort, name both in one line and continue.

An isolated worker remains isolated even when it uses the parent's model.
For a request spanning several tasks, ALWAYS use the execution flow below;
NEVER run a spec, implementation and review on one inherited model setting.

## Capacity

The caps hold per session. ALWAYS count the active workers of your session by
task group across providers and launch methods: at most 2 Lightweight, 2
Implementation and 1 Judgment worker. Algorithm, planning, review, audit, spec
and documentation share the Judgment slot. Native workers, CLI processes and
built-in agents all count; a stricter runtime limit also applies. A Haiku relay
counts as one Lightweight worker, the Fable subagent it launches as one Judgment
worker.

ALWAYS go above a cap only when the user asked for more workers, and only for
the task they named. NEVER change the task label, lower effort, substitute a
model or split work to avoid a full slot. ALWAYS say which task waits behind
which worker, then start it when the slot is free. NEVER treat a provider
switch as extra capacity.

Twice the caps is the hard limit, and tools hold it for subagents and CLI
workers apart. Claude Code refuses the eleventh subagent of a session, whatever
its group. The `dispatch` launcher starts a CLI worker in a slot of its model's
group (4, 4 and 2), and `pretool_nudge.py` blocks a `codex exec`, `agy -p` or
`claude -p` started past it. Exit 75 means every slot of the group is taken and
the worker did not start: ALWAYS wait for a worker to end or tell the user.
NEVER hide a launch in a script: a worker started there without `dispatch`
takes no slot, and the hook does not see it. Without `dispatch` on `PATH`, ALWAYS start
`codex`, `agy` or `claude` itself with the same arguments.

## Execution flow

ALWAYS read exactly the matched file when the request needs this workflow.

| Need | Read |
|---|---|
| Source-grounded implementation plan, one worker per step, parent diff review, gates and bounded recovery | `plan.md` |

ALWAYS take spec-sized, mostly unattended delivery to `ship`. A routine lookup
stays in direct tools. A small unrequested delegation stays inline under
`plan.md`'s size gate unless its owning workflow requires context isolation.
An explicit request to dispatch still delegates it.

For a single bounded task, ALWAYS launch in the background when the runtime
supports it and continue independent work. When the result is needed next,
ALWAYS wait on the same handle. NEVER imply a synchronous call runs in the
background or that elapsed time proves completion.

## Second opinion

Use it when an independent check can change a decision: a plan before it is
built, a change before it merges, a claim before it is reported, or an approach
that stalls. NEVER use it for a lookup or a fact the parent can verify itself.

- ALWAYS run it as an independent Audit on a model family other than the
  artifact author's: for a security or red-team audit, or for an artifact a
  Codex model wrote, Documentation included, ALWAYS Fable through `claude`; for
  any other, `gpt-6.3-astra` through `codex`. It runs at the Audit effort: xhigh, or high
  when the artifact is code or the question is security. ALWAYS honor an owner-named
  provider, model or effort. NEVER use the author's own model.
- ALWAYS ask what breaks or what is missing, NEVER "is this correct?". Give the
  artifacts and the goal, NEVER your suspected flaw or reasoning.
- ALWAYS require findings with `file:line` or a command and its output. Verify
  each against the source before acting; cite the evidence when applying one,
  give a one-line reason when discarding it.
- ALWAYS use `pi` for a second opinion only on an explicit Pi request.

## Brief

- ALWAYS brief by goal: what and why, context, owned files, exclusions,
  acceptance and the required return. NEVER send a bare task or numbered
  implementation instructions in place of a self-contained goal.
- ALWAYS quote the owner's latest relevant decision verbatim. Give an executor
  the accepted plan's decisions as constraints. NEVER seed an investigator or
  reviewer with your reasoning, suspected cause or preferred conclusion.
- ALWAYS open a Codex brief with “Start by invoking the solve skill on this
  request.” Let solve choose the domain skill. NEVER prescribe domain skill
  files in a Codex brief.
- ALWAYS track the run before launching, using WISDOM's exposed native
  checklist or existing work record. Mark it complete when its result is read.
- ALWAYS ask for changed paths, commands with output, findings and deviations.
  ALWAYS inspect the diff or evidence before accepting the worker's report.
- NEVER take a read-only brief as proof of an unchanged tree. ALWAYS record the
  snapshot of `plan.md` § 4 before a read-only worker too, and read
  `git diff <snapshot>` and `git status` when it returns.
- ALWAYS obey WISDOM's shared-tree rule and use `worktree` when isolation is
  required. A worker assigned one bounded step performs it itself; NEVER
  recursively delegate that same assignment. A Fable implementation lead
  delegates its steps (Task routing).
