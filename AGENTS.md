# AGENTS.md

> Skill routing, the map of where things live, and the safety NEVER list live
> in the global wisdom file installed at `~/.claude/CLAUDE.md` (sourced from
> `skills/global/SKILL.md`); each rule lives in the skill that owns it
> (`commit`, `software`, `ops`, …). This file is **repo-specific only**.

## What this repo is

The **kronael toolkit** — three things in one repo:

1. **Standalone CLI tools**, one directory each. Fully independent: own
   Makefile or PEP 723 inline-deps script, own README, no imports between
   them. The tool inventory lives in `README.md` — when adding a tool, add
   its row there.
2. **A Claude Code bundle** (`skills/`, `agents/`, `hooks/`, `output-styles/`,
   `settings-recommended.json`, `RECLAUDE.md`) distributed as a
   plugin and deployed into a user's `~/.claude/` by a sync step.
3. **A thin Codex sync bridge** (`plugins/kronael/` plus
   `.agents/plugins/`) exposing one Codex skill that runs the same sync
   procedure without duplicating bundle assets.

The bundle is Claude Code *configuration*: it runs in the user's sessions
after a sync, not here.

## Commands

```sh
make test          # the skill lints, PROJECTS and the skill script tests in Makefile's test target
make integration   # also prepare, build, right: that target in each project that has it
make test-<dir>    # one project, e.g. make test-udfix
make clean         # project cleans + __pycache__ sweep; uninstalls bhctl dispatch gloww qemubox rig seccheck socksium
make lints         # prove co-located ast-grep lint rules against fixtures
make skills-frontmatter-fix  # auto-fix loose SKILL.md YAML
```

- **Hooks** (`hooks/`): `make -C hooks test` runs pytest over the explicit
  `TEST_FILES` list in `hooks/Makefile`, never the directory. A new
  `test_*.py` does not run until it is added to that list — the suite passes
  while silently skipping it. `reclaude.py` carries no tests.
- **CLI tools**: each has its own Makefile — `cd <tool> && make install`
  (installs to `~/.local/bin`). `qemubox` also has `make image`.
- **Python scripts** (`tw-fetch`, `tg-fetch`, `dc-fetch`): `uv run main.py`
  (PEP 723 inline deps, no separate install).
- **CI**: other repositories call `.github/workflows/ci.yml`
  (`skills/software/ci.md` § The workflow file). ALWAYS keep it free of anything
  only this repo needs: a check goes behind a make target. ALWAYS pin an action to a commit SHA with its
  version in a comment; `actionlint` and `zizmor` check the files.
- **Lint**: pre-commit runs the skill lint, ast-grep `py-no-module-path`,
  ruff + ruff-format, actionlint and json/yaml/toml checks.
  `ruff.toml` is the config. Pre-commit reformats on first run — retry the
  commit if it does.

## Architecture: sync paths, one source

The sync paths (Claude plugin, manual, Codex bridge) and why a sync step
exists: `ARCHITECTURE.md` § Sync paths, one source and § Why hybrid.
`kronael/sync/SKILL.md` is the **single source of truth** for the procedure;
its scripts live in `kronael/sync/reference.md`; when you change sync
behavior, change those files and keep the Codex sync skill
in step. NEVER duplicate the bundle under Codex-specific directories.

Critical sync rules (full table: `ARCHITECTURE.md#sync-strategies`):

- **NEVER copy skills into `~/.claude/skills/` by hand**: a hand copy over
  the old bundle keeps every file the source dropped and loses live edits
  not yet merged into the repo. Run `kronael/sync/reference.md` § Swap.
- `skills/global/` becomes the wisdom file (→ `~/.claude/CLAUDE.md`),
  **not** a skill — shipping it both ways would duplicate always-loaded
  content.

## The bundle

- **Skills** (`skills/<name>/SKILL.md`) are reached by explicit dispatch
  (`/solve`); the `pretool_nudge` hook names one by file extension. Index:
  `skills/README.md`.
- **Agents** (`agents/*.md`) — native model/effort bindings;
  `skills/AGENTS.md` § Agent definitions owns them.
- **Hooks** (`hooks/*.py`, `hooks/*.sh`) wire lifecycle events. Wiring is
  defined in `settings-recommended.json`; per-hook data flow in
  `hooks/flows.md`.

## Repo-specific conventions

- **Skill naming**: creative-output generators live under the `skills/create/`
  **router** (one preloaded `SKILL.md`, cold data files per mode); engineering
  runbooks under `skills/software/`. NEVER add new `create-*` dirs. The router
  convention — flat vs router, naming law, edit procedure — is owned by
  `skills/AGENTS.md`. Only port skills that work **locally** — no paid APIs,
  no cloud accounts, no required external apps (local CLI/lib deps like
  ffmpeg, manim, pyfiglet are fine).
- **At most 200 lines**: `AGENTS.md` files, `README.md`, `ARCHITECTURE.md`
  and `COOKBOOK.md`; `SKILL.md` bodies follow `skills/AGENTS.md` § Length
  cap. Overflow moves to linked sibling files loaded on demand; a cold
  sibling data file has no cap. Skill and `AGENTS.md` content uses
  **ALWAYS/NEVER** statements and targets non-obvious patterns LLMs miss — not
  generic advice.
- **No `CLAUDE.md` link inside `skills/`**: a sync installs that tree and
  refuses a symlink in the live bundle (`kronael/sync/reference.md` § Classify).
- **This repo is public; bots read every push within hours.** NEVER put a
  local path, a secret or a concrete private name in anything a push
  publishes — source, an example, a test fixture, `CHANGELOG.md`, a commit
  or tag message: a project, repo, session, service, host, domain, product
  feature or metric. ALWAYS invent the example and state provenance
  generically. Private names and local paths live in `~/.claude/LOCAL.md`
  (auto-injected by the `local` hook), which is never committed.
- **NEVER commit specs, plans, ship records or diary entries** (`specs/`, `plans/`,
  `todos/`, `.ship/`, `.diary/`): they live under `~/.claude/projects/<slug>/`.
- **Testing bundle changes**: re-run `/kronael:sync` (or say "sync") and
  use the result in a real project. There's no unit test for skill behavior.

## Conformance — mandatory, and checked

The bundle is worthless if Claude Code, Codex, pi or agy silently fail to load it.
ALWAYS verify each one.

**Skills match what Claude Code actually reads**
(code.claude.com/docs/en/skills), not what looks reasonable:

- SKILL.md frontmatter uses ONLY recognised keys. An unrecognised key is
  ignored locally and rejected by other Agent Skills consumers, so it is a
  defect, not a harmless extra. Free-form provenance — author, version,
  homepage, upstream tags — goes under `metadata`, whose contents Claude Code
  ignores. Keep those values flat strings: the Agent Skills spec defines
  string keys and values, so a nested map may not travel.
- The DIRECTORY name is the slash command; frontmatter `name` is display only.
  ALWAYS keep them equal so the two never disagree about what a skill is called.
- `description` + `when_to_use` are concatenated into the always-on listing and
  truncated past 1,536 characters, which drops a router's later triggers
  without any error. ALWAYS leave headroom; NEVER write to the limit.
- Only `SKILL.md` loads. Sibling files are cold until something reaches them
  from it — a dispatch row, or a reference in a file a dispatch row already
  named, as `create/` does. A file no such chain reaches is unreachable.

`make skills-frontmatter` enforces the first, second and fourth, warns on
the third, and MUST pass before a commit
touching `skills/`; pre-commit runs the same lint on every `.md` in a commit,
linting the skill that owns a sibling, and CI runs the tree-wide target on
every push to master and every PR against it. The fourth is an error: the lint walks
the chain of names out of `SKILL.md` and reports every `.md` under the skill
that no chain reaches. A written path names a file when it is the file's
path from the skill root, or a trailing part of that path no other file
under the skill shares — so a bare basename counts only while it is unique.
`AGENTS.md` and `CLAUDE.md` are exempt at any depth. The same target scans every `.md` in the
tree, hidden and git-ignored directories aside, for an absolute home path or a credential
shape.

**Bridges work, proven by running them**

- Codex: `codex exec --ephemeral "name one rule from the Kronael block in your
  global guidance, and one skill you can see"`. A correct bridge quotes the
  block and names a skill from `~/.agents/skills`.
- pi, two separate claims. That it RUNS: `pi --version`, which exits before
  loading any guidance, so it proves only the binary starts — it ships a
  `#!/usr/bin/env node` shebang and needs Node 22.19+, and `reference.md` carries
  the bun wrapper for older system nodes. That it is BRIDGED: check
  `~/.pi/agent/AGENTS.md` resolves to `~/.claude/CLAUDE.md`, or ask it for a
  rule from the wisdom file from a neutral directory. That its hooks RUN:
  `pi list` names the bundle's `pi-claude-hooks` path and no npm source, and `/claude-hooks` in a session lists
  the `~/.claude/settings.json` hooks.
- agy RUNS when `agy --version` succeeds. To prove it is BRIDGED, ALWAYS run
  the credential-free `/skills` and `/hooks` probes and the signed-in run in
  `kronael/sync/reference.md` § External tool commands: the reply quotes a
  wisdom rule and names a skill, and `permission_mode` is `always-proceed`.
  The wisdom is linked only through `~/.gemini/AGENTS.md`.

NEVER report a bridge installed on the strength of a symlink existing —
the wiring being right and the tool running are different claims.

## Release

- Finished work lands on `master` straight after `refine` and the release
  below: ALWAYS push the verified fast-forward with `rip -g
  <sha>:refs/heads/master` and name the refspec. NEVER a dated head, a branch
  or a PR here — this repo overrides WISDOM § Git's dated-head default.
- Canonical version = git tag + `CHANGELOG.md`, cut by the `release` skill.
  Its whole-release audit explicitly selects Codex/Astra through `dispatch`;
  `codex` owns the launch mechanics.
- ALWAYS bump `.claude-plugin/plugin.json` `version` to match the new tag in
  the same release. Nothing enforces it, and the drift is invisible: the
  manifest keeps reporting a version the bundle no longer is.
- ALWAYS bump `plugins/kronael/.codex-plugin/plugin.json` `version` too. Codex
  caches plugins by version, so a stale version keeps serving the old bridge
  skill.
- ALWAYS run the leak scan before ANY push to `master` and before tagging,
  over every commit the push or tag publishes: `origin/master..HEAD` after a
  fetch, `<last tag>..HEAD` for a tag. ALWAYS read each commit's added lines,
  `git log -p --cc <range>`, and the bodies, `git log <range> --format=%B` —
  NEVER only `git diff <range>`: a line one commit adds and a later commit or
  a merge drops is absent from the net diff and still published. A hit on an
  ADDED line (`^+`) or in a body blocks the push; in an unpushed commit, fix
  it with `squash`, NEVER with a commit that drops it. Grep both for each
  private name `~/.claude/LOCAL.md` and the project memory hold — hosts,
  domains, instances, tenants, local paths, people — and name that list in
  the reply. Then read both for specifics no list predicts: a host, domain,
  metric, palette, incident or person.
- ALWAYS list every approach extracted or distilled from private work — a
  design, an incident, a measured number — in the release ask; tag only after
  the owner vets each one explicitly. A leak on origin stays public (forks and
  scrapers keep history): fix the tree, NEVER promise a rewrite.
