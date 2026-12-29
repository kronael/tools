# Ship CLI executor

Read only when the owner explicitly chooses the `ship` command-line tool.
It executes Stage 4 of the same owner brief and plan. The main agent still
owns refinement, final acceptance, delivery approvals and close-out.

Source: [ship](https://github.com/kronael/tools/tree/master/ship) in the tools repository.

## Check the available executor

ALWAYS inspect the installed `ship -h` and relevant source before choosing
flags. Match its worker, timeout, turn and override controls to the accepted
brief. The CLI documents `-n` for worker count, `-t` for task
timeout, `-m` for turns and `-p` for instructions passed to its agents.
Installed help is the authority for the invocation.

ALWAYS check the driver's editing isolation, commits, repair behavior and
external actions against WISDOM and the owner limits before launch. Use one
worker for a shared tree. Parallel workers need detached isolation under
`worktree`. Driver defaults are not the owner's agreed limits. If the
executor cannot honor a required boundary, present that incompatibility
as a decision rather than launching it and hoping instructions suffice.

`ship` runs `claude -p` for every role, so the launching shell needs a
login of its own: `claude auth status` must print `"loggedIn": true`. A
Claude Code session does not pass its login to the commands it runs — a
session started with `CLAUDE_CODE_OAUTH_TOKEN` shows `"loggedIn": false`
in its Bash tool, and every role fails with "Not logged in". The default
fix is the owner running `claude auth login` once outside the session.
With the owner's explicit OK in this session, a scratchpad wrapper may
instead read the token from `/proc/$CLAUDE_PID/environ`, export it and
`exec "$@"`. NEVER echo, log or commit the token.

`ship` takes three model flags: `--model` (env `MODEL`, default `sonnet`) for
workers, `--plan-model` (`PLAN_MODEL`, default `fable`) for planner and
replanner, `--review-model` (`REVIEW_MODEL`, default `opus`) for validator,
spec-change check, reviewer and verifier. Effort and permission mode are fixed
per role in `ship/config.py`: workers `high` with `bypassPermissions`, every
other role `xhigh` in `plan` mode. ALWAYS report the fixed efforts before
choosing this executor, and pass the models `dispatch` selects; NEVER claim
its defaults implement the routing policy. An explicit owner exception may
authorize a bounded run.
`-1` (`--step`) stops after one task, exit 0 when it completed and 1 when it
failed, with one worker unless `-n` is given and no reviewer call. ALWAYS
launch with `-1`, read the step's diff and run the gates before the next
launch (`BUGS.md` SHIP-INTO-TOOLS-AS-STEP-RUNNER). A usage limit or a lost
login exits 75 with the state kept; the next launch continues the task.
`ship -k <spec>` runs only the spec validator, which proves the
login and the spec. The validator runs in `plan` mode, and ship fails any
plan-mode call that changes the worktree outside its own state; a run writes
ship's state under `DATA_DIR` and its trace log, which the CLI hard-codes
under the working directory's `.ship/` (`BUGS.md` SHIP-CLI-TRACE-LOG-IN-TREE).

If the CLI is absent, report the requirement. Installation is a separate
owner choice. ALWAYS keep this skill as the owner-facing controller.

## Supply the accepted work

ALWAYS pass exactly one `.md` path — the work record or its cited spec.
The CLI keeps its state in `DATA_DIR`, default `.ship/<spec slug>` under the
working directory, and wipes it on `-f`, on stale state and on a changed
spec. ALWAYS launch it with `DATA_DIR=<record dir>/cli/<plan name>`
(`SKILL.md` § Work record names the record dir): the default lands in the
tree, one shared dir lets a wipe for one change erase another, and the
record dir itself must never be `DATA_DIR`. Ensure the file
carries concrete deliverables, owned paths, acceptance checks, gates,
exclusions and worker boundaries.

The validator rejects a file that leaves out the language and runtime, the
inputs and outputs, the scope, the constraints or how each deliverable is
accepted, and each rejection costs a run. ALWAYS close all of these before
the launch.

Pass the owner boundaries, including that public actions stay with the main
agent, through the supported instruction override.

ALWAYS preserve a matching run's state on resume. Read the task status and
code before selecting remaining work. NEVER pass a force-reset flag merely
to get a fresh run. A changed spec needs reconciliation with completed
commits and the accepted plan.

## Accept the result through the same gates

Run the driver with a captured process handle and output. Use runtime
notifications for its completion, and `runtime.md` for stalls and waits.
Inspect partial results before retrying a terminal failed run.

Accept its output through Stage 4's diff and gate checks in `SKILL.md`,
reconciling detached worker outputs through `worktree`. Its progress and
judge verdicts count as worker reports. Record the accepted steps and
evidence in the work record.

When Stage 4 passes, return to Stage 5 in `SKILL.md`. The CLI completing
never skips `refine`, selected hammer checks, final behavior verification,
or the requested delivery boundary.
