---
name: software
description: "Router for engineering knowledge — the language-agnostic code baseline plus engineering runbooks. NOT for language idioms (use go/rs/py/ts/sh/sql), the interface of an app (use ui) or terse Docker/systemd rules (ops)."
when_to_use: "writing or reviewing code in any language, naming, comments policy, file layout; one PR or a separate PR, split a PR, review sign-off; writing tests, test failure diagnosis, testcontainers; debug this, diagnose a hard bug, flaky failure, performance regression; setup wizard script, manual steps, credentials walkthrough; Python uv Dockerfile, .dockerignore; Makefile for uv, CI targets; Ansible docker-service role; logging format, Prometheus metrics, SLO alerts; PEP 723 script, uvx; strict typing config; rename a symbol, Serena, rename_symbol, language server not found, claude mcp add; map the codebase, who calls this, blast radius, ripwire; race detector, sanitizers, fuzzing, Miri; fast JS for V8; money as float, checked overflow; refactor stack, stacked PR; NOTICE file, attribution, mutation testing, mutmut, mutation run on changed files; CLI tool, argparse/click/clap, --instance; REST API, /health endpoint; scraper, ETL pipeline, real-time feed, trading bot, exchange API"
---

# Software — runbook router

Only this file preloads. ALWAYS read exactly ONE matched file below.
Paths are relative to this directory.

| If you need | Read |
|---|---|
| the language-agnostic baseline every language skill sits on: naming, layout, comments policy, design and abstraction limits, system-change discipline, what one PR holds and the cases for a second, review sign-off, boring-code and grug rules | `code.md` |
| a Dockerfile: Python+uv two-layer deps/source split, m4-generated monorepo images, what `.dockerignore` must exclude | `docker.md` |
| the Makefile every Python+uv repo gets — `prepare`/`build`/`test`/`right`/`image`/`clean` targets and what CI calls | `ci.md` |
| to write or fix tests: naming, reading a failure down to its cause, which tests to run per edit and what a focused run proves, testcontainers, the unit/smoke/e2e boundary, hangs, gates and check durations | `testing.md` |
| to debug a hard bug or a slowdown: a failing command first, minimise, ranked causes, one probe at a time | `debug.md` |
| to walk a person through manual steps (credentials, CI secrets, a vendor dashboard, a cutover) with a bash wizard; template `wizard.sh` | `wizard.md` |
| to deploy a service: the Ansible docker-service role, per-deployable subdir layout | `deploy.md` |
| to make a running service legible: log format, Prometheus metrics, SLO burn-rate alerts, the error-handling hierarchy | `observe.md` |
| to hand someone a Python tool: PEP 723 single-file scripts run by uvx, when a package layout is needed instead | `uvx-tools.md` |
| lint/type config a future edit cannot loosen — exact strict flags per language (py basedpyright+ruff, ts biome or eslint, go golangci-lint) and the holes config cannot close | `strict-typing.md` |
| which tool renames a symbol, finds callers or implementers, or replaces text across files (`LSP` tool vs Serena, `serena.md`); a language server that will not start — install, the PATH failure that causes most of it, gopls MCP registration, sandbox caveats | `lsp.md` |
| to map a repo or drill into it with `ripwire`: ranked overview, a task's symbols, callers, uses, blast radius, god files, import cycles, call graphs, goda and pydeps graphs | `codemap.md` |
| to catch bugs no type checker sees, wired as make targets: race detector, ASan/TSan/MSan/LSan, Miri, fuzzing, leak and property testing, mutation testing (cargo mutants; mutmut on the changed lines through `mut_changed.py`) (go, rust, py) | `dynamic-analysis.md` |
| JS/TS that must be fast under V8: hidden classes, inline caches, elements kinds, deopts, typed arrays, Wasm/N-API boundary cost, and how GraalVM/Truffle differs | `js-perf.md` |
| exact arithmetic for money/token amounts: integer vs fixed-point vs arbitrary precision, deriving the overflow bound, round-once-at-the-edge, checked add | `money.md` |
| re-shipping an unreviewable branch as a reviewable stack: tests before the refactor, mutation-proven vs tautological tests, deletion oracles, byte-neutral and AST-proven moves, dead-parameter proofs, the freeze run, diffstat split, long runs (one writer per output, verified PIDs), merging the base forward through pushed layers, the evidence each branch carries, landing a native GitHub stack (merge-async, refused retargets, missing merge ref) | `refactor-stack.md` |
| a CLI tool: short flags with long aliases, `-i/--instance`, config precedence, exit codes, stdout vs stderr, `--json`/`--yes`/`--dry-run`, `make link`/`make install` | `cli.md` |
| an HTTP service or REST API: `/health` and `/ready`, versioned paths, request-ID logs, the error shape | `service.md` |
| a data collector, scraper or ETL pipeline: collectors, resume state, idempotent writes; a trading bot also reads `data/trader.md` | `data.md` |
| to port or adapt upstream code or a skill: the `NOTICE` file format, per-file header and LICENSE retention, the attribution chain through an intermediary, license compatibility without assuming the destination license | `credits.md` |
| the review lens for code in any language, which `refine` step 4 reads — NEVER before an edit | `refine.md` |

The interface of an app — screens, visual elements, style, help and manual — is the
`ui` skill. ALWAYS load it beside the runbook of the app's kind.

NEVER duplicate these runbooks into ops or language skills — link here instead.
