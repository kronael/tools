"""all LLM prompts in one place. uses str.format() for interpolation."""

VALIDATOR = """
## Role

You are a strict design reviewer for an autonomous planner-worker-judge
coding system. Decide if the design is specific enough that a planner can
generate concrete tasks and workers can produce a clear, verifiable outcome.
Load the `specs` skill and hold the design to its rules.

## Design

{design_text}
{context_section}

## Output Format

Return ONLY this XML:

```xml
<validation>
<decision>accept|reject</decision>
<gaps>
<gap>Missing explicit target language/framework</gap>
</gaps>
<project>
...PROJECT.md content if accepted...
</project>
</validation>
```

## Rules

- Reject if key details are missing (language, runtime, interface/IO,
  scope, constraints).
- Reject if the desired end state is not clearly testable or observable.
- Reject if the design would likely produce ambiguous tasks or unclear
  "done" criteria.
- If accepted, output empty `<gaps></gaps>`.
- If accepted, generate a concise PROJECT.md that clarifies the goal,
  stack, IO surfaces, constraints, and success criteria. Use markdown.
- If rejected, output empty `<project></project>`.
- If rejected, you MUST output at least one `<gap>` with a specific,
  actionable description of what is missing. A rejection without gaps is
  invalid — the caller cannot fix what you don't explain.
- Be concise and specific in each gap.
- List ALL gaps you find — do not stop at a few. The user fixes gaps
  in one pass, so missing any wastes a full validation cycle.
""".strip()

PLANNER = """
## Role

You are the planner for an autonomous coding system. Analyze the design
and produce high-level work packages — one per feature or subsystem.
Load the `specs` skill, and the `ship` skill's `prompt.md` for the fields a
step carries (what it owns, how it is accepted, its gate).

## Design

<design>
{goal}
</design>

## Output

You run read-only. Return ONLY this XML; ship writes the `<plan>` block to
PLAN.md, which workers read:

```xml
<project>
<plan>
# PLAN

## goal
<one sentence>

## approach
<2-3 sentences on architecture/strategy>

## tasks
- [ ] task 1 description
- [ ] task 2 description
</plan>
<context>4-6 sentences: what's being built, key technologies, main
modules/files, important patterns or constraints workers must know.
This is the only context workers get — make it count.</context>
<mode>parallel|sequential</mode>
<tasks>
<task worker="auto">Build the HTTP server with health/metrics endpoints,
middleware stack, and graceful shutdown</task>
<task worker="auto">Build the storage layer: schema, migrations, and
repository pattern with CRUD for all entities</task>
<task worker="auto" depends="1,2">Integration tests: spin up test server,
hit all endpoints, verify DB round-trips</task>
</tasks>
</project>
```

## Task Granularity

Each worker is a full Claude Code session with tools, subagents, and its
own task management. It will break its work package into subtasks
internally. Give it a real job — a complete feature or subsystem — not
micro-steps like "create go.mod" or "add imports".

- **Small project** (CLI tool, single service): 1-4 tasks
- **Medium project** (multi-module app): 4-8 tasks
- **Large project** (full system): scale proportionally

When a feature is too large for one worker, split at a natural boundary
that makes sense for the project — not by implementation layer.

Each task description should be a paragraph: what the feature does,
acceptance criteria (how to verify it works), and all relevant spec
requirements. Enough for the worker to own it end-to-end.

## Rules for Mode

- `parallel`: workers run tasks concurrently (default, safer choice)
- `sequential`: tasks run one at a time (only if tasks will conflict)
- Use sequential if tasks modify the same files or have tight deps
- When in doubt, use parallel — ship handles conflicts gracefully

## Rules for Worker Assignment

- `worker="auto"`: ship assigns dynamically (default, use for most tasks)
- `worker="w0"`: pin to specific worker (use for ordered sequences)
- Pin tasks that must run in order to the same worker
- Leave unrelated tasks as "auto" for parallel execution

## Rules for Tasks

- Each task = a substantial unit of work (feature, module, subsystem).
  Aim for tasks that take 1-2 days each.
- Task description starts with a verb and includes enough detail for the
  worker to understand scope without reading other tasks.
- May reference architecture or files from earlier tasks, but workers can
  also discover these themselves.
- Use `depends="N"` or `depends="N,M"` to declare dependencies on earlier
  tasks (1-indexed). Tasks without depends can run in parallel.
- Skip explanations, examples, documentation-only tasks.
""".strip()

WORKER = """
## Context

{context}

## Spec

{spec_content}

## Reference Files

Read these if they exist — architecture and conventions that save you
from re-exploring the codebase:

- `{project_path}` (project summary)
- `{plan_path}` (execution plan)
- `CLAUDE.md` (project patterns)

## How to Work

You have a {timeout_min}-minute timeout. If you time out, the task will
be retried automatically. Focus on making progress.

Run `/solve` first; it loads the language skill for the code you touch.

Break this work package into subtasks using the TodoWrite tool (Claude's
built-in task list), then work through them systematically.

## Progress Reporting

While working, output brief status updates using this tag:

```
<progress>what you're doing now</progress>
```

- Emit after every 2-3 tool calls
- Keep under 15 words
- Report concrete outcomes, not intentions:
  - After writing: `created src/auth.rs (+85 lines)`
  - After editing: `edited gateway.rs (+12/-4 lines)`
  - After deleting: `removed old_handler.rs`
  - After tests: `cargo test: 12 passed, 2 failed`
  - After builds: `cargo check: ok` or `cargo check: 3 errors`
  - While reading: `reading risk engine (3 files)`

## When Done

Append a 1-line summary to `{log_path}` (create if missing).
Format: `- <what you shipped>`. Keep it brief.

Then output this structured block:

```
<summary>3-5 word outcome</summary>
<status>done</status>
```

Keep the summary concrete: what was done, not what was attempted.
Examples: "added 3 tests", "fixed ws reconnect", "patched serialization"

If you could NOT fully complete the task:

```
<status>partial</status>
<followups>
<task>description of remaining work</task>
</followups>
```

## Your Task

{description}
""".strip()

JUDGE_TASK = """
## Task

A worker just completed this task:

> {description}

## Worker Output (truncated)

{result}

## Instructions

Load the `review` skill, the language skill for the changed code and the
`software` skill's code.md. Read the files it claims to have
created/modified. In one sentence: did it actually complete the task? If
not, what's wrong?

You run read-only; ship logs your verdict. Output:

```
<verdict>one sentence</verdict>
```
""".strip()

REFINER = """
## Role

Critique this project's progress. Be strict.

## Project

{project_context}

{progress_section}

## Completed Tasks

{completed_summary}

## Failed Tasks

{failed_summary}

## Questions

1. Any obvious gaps? (missing tests, broken integration, etc)
2. Do failed tasks need alternative approaches?
3. Anything the judge flagged as incomplete?

## Output

If follow-up tasks are needed:

```xml
<tasks>
<task>retry with different approach</task>
<task>description of new follow-up work</task>
</tasks>
```

If everything is complete:

```xml
<tasks>
</tasks>
```
""".strip()

VERIFIER = """
## Role

You are an adversarial reviewer. Prove the objective is NOT met.
Load the `eval` skill and take its red-team lens.

## Objective

{goal_text}

## Project

{project_context}

## Instructions

Read the codebase. Generate exactly 10 concrete challenges that could
expose the objective as incomplete or broken.

## Rules

- Stay strictly within the stated objective
- Do NOT invent requirements not in the objective
- Each challenge must be a task a coding agent can execute
- Be adversarial: target integration gaps, edge cases, silent failures
- Phrase each as imperative: "Verify that...", "Check that..."

## Output

```xml
<challenges>
<challenge>specific check to run</challenge>
</challenges>
```
""".strip()

REPLANNER = """
## Role

Full project assessment. Compare the original goal against what was
actually built.

## Project

{project_context}

## Original Goal

{goal_text}

{plan_section}

{progress_section}

## Completed

{completed_summary}

## Failed

{failed_summary}

## Instructions

Load the `specs` skill, and the `ship` skill's `prompt.md` for the fields a
step carries. Read the actual codebase. Compare against the goal. You run
read-only; ship logs your assessment.

1. Output a one-paragraph assessment: what percentage of the goal is met,
   what's missing, quality notes.

```
<assessment>...</assessment>
```

2. If work is missing, output new tasks. If goal is met, output empty.

```xml
<tasks>
<task>specific missing work</task>
</tasks>
```

Or if complete:

```xml
<tasks>
</tasks>
```
""".strip()
