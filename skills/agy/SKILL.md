---
name: agy
description: Run a selected Gemini model through the Antigravity CLI (`agy -p`). NOT for task selection or second-opinion framing (use dispatch).
when_to_use: "agy, ask agy, use agy, antigravity, Gemini worker, agy model catalog, agy auth, agy sign-in, Gemini Helium, Gemini Neon, Gemini Carbon"
user-invocable: true
---

# agy

This runbook executes a selected agy route. ALWAYS obtain the task, model and
effort from `dispatch` before launching. NEVER infer the selection from this
skill's name or the local configuration default.

## 1. Check the CLI and sign-in

ALWAYS check `agy --version` and `agy --help` before relying on flags. The
owner signs in with a Google account plan through an interactive `agy` run;
the sign-in is cached on disk. NEVER set `modelProvider` or `GEMINI_API_KEY`
for a worker: `"modelProvider": "gemini"` switches agy to the API-key backend
and off the plan sign-in, and `GEMINI_API_KEY` alone has no effect.

ALWAYS run `agy models` first. Exit 0 with the account's model IDs means
signed in; exit 1 with `Please sign in` means not signed in. A print-mode run
without a sign-in prints an OAuth URL and waits. On failure ALWAYS report that
agy is not signed in and leave the interactive sign-in to the user. NEVER read
or print credentials.

Completion criterion: `agy models` exits 0 and lists model IDs.

## 2. Select and preflight the model

`dispatch` gives a model and an effort, for example `gemini-helium` and `low`.
The catalog ID that `agy models` lists and `--model` takes is
`<model>-<effort>`, for example `gemini-helium-low`. ALWAYS pass that ID and
NEVER pass `--effort`: a suffixed ID beside a different `--effort` fails with
`conflicts with --effort`. The Orchestrator IDs carry no effort.

ALWAYS preflight the selection; it makes no model request:

```bash
dispatch '<helium|neon|carbon>' -p /effort --model '<model>-<effort>' --output-format json </dev/null
```

The launcher holds a slot of the session's worker limit (`dispatch` § Capacity). Exit 75 means every slot of the group is taken and the worker did not start: ALWAYS wait for a worker to end or tell the user.

Exit 0 with `.status` `SUCCESS` and `.command.data.current` equal to the
effort means the catalog offers the ID. An unknown ID exits 1 with `.status`
`ERROR`, and `.error` lists the available models. On a failure ALWAYS report
the exact selection and the error; NEVER substitute a model or effort.

Completion criterion: the preflight exits 0 for the exact selected ID.

## 3. Launch

ALWAYS start a fresh print-mode worker in the designated directory. ALWAYS
follow `worktree` for editing isolation and `dispatch` for the brief, capacity
and launch report.

```bash
dispatch '<helium|neon|carbon>' '<worker directory>' -p '<brief per dispatch>' \
  --model '<model>-<effort>' \
  --output-format json --print-timeout '<duration>' </dev/null
```

Tools run without permission prompts: sync and the qemubox guest set
`"toolPermission": "always-proceed"` in `~/.gemini/antigravity-cli/settings.json`,
so a launch needs no permission flag. The bundle's shared deny and ask rules
still reach agy through its hook: a result that reports
`tool call denied by pre-tool hook` is that policy. ALWAYS report it; NEVER
work around it.

ALWAYS use the shell tool's background mechanism for asynchronous work and
retain its handle.

Completion criterion: the launch pins model, effort and cwd and returns a
handle or result.

## 4. Read the result

ALWAYS check the exit code and JSON `.status`. On `SUCCESS` with exit zero,
ALWAYS read `.response` and verify the evidence. On `ERROR`, ALWAYS report
`.error`. Exit 3 means the print timeout expired. NEVER treat a timeout as a
completed result. ALWAYS stop only this run's process by its recorded PID.

Completion criterion: verified evidence supports the result, or the failure
is reported.
