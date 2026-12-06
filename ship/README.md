# ship

Unattended harness for coding agents: planner-worker-judge on the command line. `ship` takes a
spec and runs the `claude` CLI until the spec is built. Python 3.14+. The
[ship skill](../skills/ship/cli.md) says when an agent runs it.

## Install

`cd ship && make install` from a tools clone installs the `ship` command with uv. Kronael sync
uses this target. A run needs a `claude` CLI with its own login. A run also needs the `codex`
binary on `PATH`, with or without `-x`.

## Run

```sh
ship spec.md               # one spec file
ship specs                 # every *.md file in a directory
ship "add a health check"  # the goal as text
ship -1 spec.md            # one task, then stop: exit 0 completed, exit 1 failed
ship -k spec.md            # check the spec only: exit 0 accepted, exit 1 rejected
ship -h                    # all flags
```

A run starts one `claude -p` process for each role call:

1. The validator accepts the spec, or writes its gaps to `REJECTION.md` and stops the run.
2. The planner splits the spec into tasks, and ship writes its plan to `PLAN.md`.
3. The workers build the tasks, up to four at a time by default.
4. The judge retries a failed task up to 10 times.
5. When no task is left, the replanner compares the result with the spec and adds missing tasks.
6. The verifier then writes challenges, and the workers run up to two of them as tasks in each
   round. Three rounds without a failed challenge end the run.

With `-x`, a `codex` review adds tasks before step 5.

Each role runs on the model of its tier, at the effort and permission mode that the role table in
`config.py` fixes: the workers at effort `high` with `bypassPermissions`, every other role at
`xhigh` in `plan` mode, where a change to the worktree outside ship's own state fails the call.

A usage limit, a spend cap or a lost login stops the run with exit 75 and keeps the state; the next
launch continues. A limit during planning still exits 1. `-1` runs one worker unless `-n` is given
and makes no reviewer call.

## State and configuration

`ship` keeps its state in `DATA_DIR`. The default is `.ship/<spec name>` under the working
directory for one `.md` argument, and `.ship` for any other input. A second run with the same
spec continues: it puts the running and the failed tasks back in the queue. After a spec change,
`ship` asks the model if the completed tasks still hold. If they do not, `ship` deletes the state
and plans again. `-f` deletes the state.

| Variable | Flag | Default |
|---|---|---|
| `NUM_WORKERS` | `-n` | 4 |
| `TASK_TIMEOUT` | `-t` | 2400 seconds for one task |
| `MAX_TURNS` | `-m` | 50 turns for one task |
| `MODEL` | `--model` | `sonnet`, for the workers |
| `PLAN_MODEL` | `--plan-model` | `fable`, for the planner and the replanner |
| `REVIEW_MODEL` | `--review-model` | `opus`, for the validator, the spec-change check, the reviewer and the verifier |
| `TIMEOUT_SCALE` | `--timeout-scale` | 1, a factor on the fixed role timeouts |
| `DATA_DIR` | | as above |
| `LOG_DIR` | | `log` under `DATA_DIR` |

A flag overrides the environment. The environment overrides a `.env` file in the working
directory.

## Hook contract

Each `claude` process gets its role in `SHIP_ROLE`: `validator`, `spec-check`, `planner`,
`replanner`, `reviewer`, `verifier` or `worker-<id>`. The Stop hook of this repository reads the
variable: [hooks/README.md](../hooks/README.md).

## Limits

[BUGS.md](../BUGS.md#ship) lists the open defects and the decisions that wait for the owner.

## Development

| Command | Purpose |
|---|---|
| `make test` | Run the unit tests. A mock replaces every `claude` process. |
| `make install` | Install the command with uv |
| `make clean` | Delete the test cache and the `.ship` directory that the tests write here |
