# Architecture

## Repo shape

```
.claude-plugin/             marketplace.json + plugin.json
.agents/plugins/            repo-local Codex marketplace metadata
plugins/kronael/            thin Codex plugin with one sync skill
kronael/sync/               the only plugin-exposed skill — sync procedure
skills/                     bundle — skills (languages, workflow, domain)
agents/                     bundle — model/effort bindings
hooks/                      bundle — lifecycle hook scripts
output-styles/              bundle — response output style (caveman), a pointer at the caveman skill
settings-recommended.json   user-side settings to merge into ~/.claude/settings.json
codex-hooks.json            Codex hook wiring, copied to ~/.codex/hooks.json
arizuko.yml                 arizuko package manifest (kronael-tools)
codex/AGENTS.md             Kronael block merged into ~/.codex/AGENTS.md
codex/config.toml           Codex keys a sync merges into ~/.codex/config.toml
RECLAUDE.md                 installed as ~/.claude/RECLAUDE.md; reclaude.py reads it at PreCompact, whose output Claude discards (BUGS.md HOOKS-PRECOMPACT-HAS-NO-CONTEXT-CHANNEL)
AGENTS.md                   repo conventions for Codex and Claude Code; CLAUDE.md links to it
COOKBOOK.md                 daily git recipes (detached HEAD with rig)
BUGS.md                     open issues
NOTICE                      upstream attribution
docs/                       research notes behind individual skills
skills/astgrep/check.py      lint runner and fixture harness (make lints)
.github/                    the CI workflow, which other repositories call; Dependabot
sgconfig.yml                ast-grep config listing the skill lint rule dirs
udfix/, kvs/, rig/, ...   standalone CLI tools (each independent; inventory in README.md)
```

## Sync paths, one source

The `skills/`, `agents/`, `hooks/` and `output-styles/` directories at repo
root are the bundle. Every sync path puts them into `~/.claude/`. The bundle
ships no slash command; sync owns `~/.claude/commands/` and rebuilds it from
the keep-list.

**Claude plugin path** — Claude Code's marketplace clones this repo into its
plugin cache. `/kronael:sync` syncs the bundle into `~/.claude/` from CWD
when it holds the repo's assets, else from the cached `${CLAUDE_PLUGIN_ROOT}`.

**Claude manual path** — User clones the repo themselves, opens Claude Code at
the root, says "sync". Source is `cwd`; the rest of the procedure is
identical. On every path, merge-back writes live edits into the clone the
sync runs from; a plugin-cache or marketplace snapshot cannot take them.

**Codex bridge path** — Codex installs the thin plugin from
`plugins/kronael/.codex-plugin/plugin.json` via
`.agents/plugins/marketplace.json`. The only Codex skill is
`plugins/kronael/skills/kronael-sync/SKILL.md`; it finds a source root
(where: that skill's § Source Root), runs `kronael/sync/SKILL.md` from it
and syncs the bundle into `~/.claude/`. It does not duplicate the bundle
into the plugin cache.

What the bridge writes for Codex — global guidance, config, skills, hooks —
is [`kronael/sync/reference.md` § Codex bridge](kronael/sync/reference.md#codex-bridge-step-6).
Its Kronael block lives in `~/.codex/AGENTS.md`, never in the wisdom file,
because a sync merges live edits to the wisdom file into source.

Sync also links guidance and skills for pi and Google's Antigravity CLI (`agy`).
[External tool wiring](kronael/sync/reference.md#external-tool-commands-step-7) covers both bridges.
The procedure is documented in
[`kronael/sync/SKILL.md`](kronael/sync/SKILL.md) — the single source of
truth for all paths.

## arizuko package

`arizuko.yml` makes the repo the arizuko package `kronael-tools`:
`arizuko package add github.com/kronael/tools`. arizuko installs core first,
then this package, so a skill or hook here replaces core's copy of the same
name, and `package sync` prints each replacement. The guest reads the same
files at the same native paths, `~/.claude/skills/<name>` and
`~/.claude/hooks/<name>`, mounted read-only.

The `install` step runs on the arizuko host and keeps what works in a chat
agent's guest:

- Skills: all of `skills/` except `diary`, `solve`, `recall-memories` and
  `compact-memories`, whose core versions read arizuko's memory layout
  (`~/diary`, `~/episodes`, `~/facts`), and `global`, `owner`, `emacs` and
  `server-init`, which serve host sessions.
- Hooks: `prompt_nudge.py` and `pretool_nudge.py` with `gh_text_lint.py`,
  `caveman.py` (imported, unwired), `codex_hook.py` and `lib/`. The step writes their entries from
  `settings-recommended.json` to `.claude/settings.json` and from
  `codex-hooks.json` to `.codex/hooks.json`, with `~/` expanded to the guest
  user's home directory: a guest hook command gets no shell. `stop.py` blocks
  a Stop on a host diary, `memory_nudge.py` requests a host memory pass, and
  `local.py` and `reclaude.py` read files the guest lacks.
- `speclint`: built with uv into the package, at `/usr/local/bin/speclint`.
- No manual: the root `CLAUDE.md` holds this repo's conventions, so the step
  removes it from the package.

## Why hybrid (plugin + sync step)

A pure-plugin design would register skills/agents/hooks via
`plugin.json` and skip the copy step. The hybrid design exists for
three reasons that pure-plugin doesn't provide:

**1. Live is a working copy, and its edits come home.** Three sides:
**source** (this repo), **live** (`~/.claude/` on a host — the running
bundle), and **upstream** (the `origin` remote). The user customizes skills,
fixes bugs in hooks and adds personal patterns in live. The next sync merges
those edits into their clone, where they can be committed and PR'd upstream,
then rebuilds live from the clone. A pure-plugin install is read-only — every
edit is overwritten on update. Sync reconciles source ↔ live; push reaches
upstream, and live never assumes it matches upstream.

**2. LLM-coordinated merges, not blind overrides.** The sync step is an LLM
following a procedure (`kronael/sync/SKILL.md`), not a blind `cp -r`. It
merges live edits three-way, surfaces conflicts, keeps local paths and
secrets out of the public repo (into `LOCAL.md`), asks before overwriting
relaxed settings, carries the owner's private skills across by the keep-list
rule (org overlays install as plugins, § Org overlays), and never touches
`settings.local.json` or `CLAUDE.local.md`. A pure-plugin update can't do
any of that — it just replaces files.

**3. Nothing stale accumulates.** Each sync rebuilds the bundle from source
plus the installed-only paths the keep-list rule keeps, and moves the old
bundle to `/tmp`, so a file the source renamed or dropped cannot keep
loading next to its replacement.

The plugin system distributes the bundle and detects updates; the sync
step merges.

## Sync strategies

| Target | Strategy |
|---|---|
| `skills/`, `agents/`, `hooks/`, `output-styles/`, `commands/` | Live edits merge three-way into source first; then rebuilt from source plus the installed-only paths that `kronael/sync/reference.md` § Keep-list keeps; the old copy moves to `/tmp` |
| `~/.claude/CLAUDE.md` | Same, against the `skills/global/SKILL.md` body |
| `~/.codex/AGENTS.md` | Rebuild the Kronael block from `codex/AGENTS.md` and `~/.claude/CLAUDE.md` (markers only) |
| `~/.claude/settings.json` | Merge from `settings-recommended.json` (diff, ask; the always-apply keys of `kronael/sync/reference.md` § Settings skip the ask) |
| `~/.claude/settings.local.json`, `CLAUDE.local.md` | NEVER touch |
| `~/.claude/LOCAL.md` | Receives only the private hunks a merge keeps out of source |

The old bundle and backups of `settings.json`, `~/.claude.json` and the
`~/.codex/` guidance, config and hook files go to a run dir under `/tmp`,
which the OS clears on reboot.

## Runtime flow

```
1. Claude Code starts in a project
2. Loads ~/.claude/CLAUDE.md (global wisdom)
3. Loads ./CLAUDE.md, a link to ./AGENTS.md (project conventions)
4. Hooks fire on SessionStart / UserPromptSubmit / SubagentStart / PreToolUse / PostToolUse / Stop / PreCompact
5. Skills load on invocation (skills/AGENTS.md § Flat skills vs router skills)
6. `dispatch` prefers native launches and defaults to Codex for documentation, review and audit
```

## Components

**Skills** load on invocation
([`skills/AGENTS.md` § Flat skills vs router skills](skills/AGENTS.md#flat-skills-vs-router-skills))
and provide workflow slash commands. The `global` skill becomes `~/.claude/CLAUDE.md`. Index,
rationale, and workflow diagram: [`skills/README.md`](skills/README.md).
[`recall-memories`](skills/recall-memories/agy.md) also reads Antigravity transcripts.

**Agents** are native model/effort bindings;
[`skills/AGENTS.md` § Agent definitions](skills/AGENTS.md#agent-definitions)
owns them.

**Hooks** share script implementations across Claude Code, Codex, pi and
Antigravity. Per-harness wiring: [`hooks/README.md`](hooks/README.md),
[`hooks/ARCHITECTURE.md`](hooks/ARCHITECTURE.md). Per-hook data flow:
[`hooks/flows.md`](hooks/flows.md).

## Org overlays

Org-specific skills live in separate repos and install as Claude Code
plugins. The org repo ships `.claude-plugin/marketplace.json`. ALWAYS add the
marketplace from its git or GitHub source, NEVER from a local path:

```
claude plugin marketplace add <owner>/<org-repo>
claude plugin install <plugin>@<marketplace>
```

Claude Code copies a plugin from a git or GitHub marketplace into
`~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`. A plugin from a
marketplace added by local path loads in place from the checkout, and a box
that does not mount the checkout misses it. The sync never touches
`~/.claude/plugins`, and qemubox mounts it read-only, so the copied skills
load on the host and in the VMs, with one limit:

- `qemubox -U` mounts no host config and no plugins.

Codex never loads a Claude plugin. It reads skills from `~/.agents/skills`,
which the Codex bridge links to `~/.claude/skills`, and installs its own
plugins (`README.md` § Codex sync bridge).

A skill copied into `~/.claude/skills` survives a sync only by a keep-list
line. A symlinked one is kept without a line, but a box resolves a skill link
only when it also mounts the link's target.
[The keep-list rule](kronael/sync/reference.md#keep-list-steps-0-1-3-4) in
`kronael/sync/reference.md` owns the sync side. Overlays never enter this repo
without the owner's yes.
