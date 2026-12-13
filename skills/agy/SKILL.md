---
name: agy
description: Run a selected Gemini model through the Antigravity CLI (`agy -p`). NOT for task selection or second-opinion framing (use dispatch).
when_to_use: "agy, ask agy, use agy, antigravity, Gemini worker, agy model catalog, agy auth"
user-invocable: true
---

# agy

ALWAYS obtain the task, model and effort from `dispatch` before launching.

## 1. Check the CLI and auth

ALWAYS check `agy --version` and `agy --help` for the required flags. ALWAYS
check the exact selected model ID with `agy models` and report an unavailable
ID or unsupported effort. The CLI accepts `low`, `medium`, `high`, `xhigh` and
`max`. The API-key model catalog does not prove account access.

ALWAYS use a cached login from an interactive `agy` run, or use
`--settings '{"modelProvider":"gemini"}'` with `GEMINI_API_KEY` set in the
environment. NEVER read or print credentials. Without auth, `agy` returns an
OAuth URL and fails. ALWAYS report the auth failure and leave interactive
sign-in to the user.

Completion criterion: the installed CLI exposes the required flags and the
model catalog contains the selected ID. A successful call proves access.

## 2. Launch

ALWAYS start a fresh print-mode worker in the designated directory. ALWAYS
follow `worktree` for editing isolation and `dispatch` for the brief, capacity
and launch report.

```bash
cd '<worker directory>' && agy -p '<brief per dispatch>' \
  --model '<selected model ID>' --effort '<selected effort>' \
  --output-format json --print-timeout '<duration>' </dev/null
```

ALWAYS add the session settings flag above for API-key auth. NEVER add
`--dangerously-skip-permissions` unless the owner explicitly asks. ALWAYS use
the shell tool's background mechanism for asynchronous work and retain its
handle.

Completion criterion: the launch pins model, effort and cwd and returns a
handle or result.

## 3. Read the result

ALWAYS check the exit code and JSON `.status`. On `SUCCESS` with exit zero,
ALWAYS read `.response` and verify the evidence. On `ERROR`, ALWAYS report
`.error`. Exit 3 means the print timeout expired. NEVER treat a timeout as a
completed result. ALWAYS stop only this run's process by its recorded PID.

Completion criterion: verified evidence supports the result, or the failure
is reported.
