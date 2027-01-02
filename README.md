# tools

Command-line utilities and Claude Code configuration.

## CLI tools

- [udfix](udfix/) — fix or lint (`--lint`) Unicode box-drawing junction chars in ASCII diagrams (stdin → stdout)
- [kvs](kvs/) — key-value store on one SQLite file for scripts and hooks: get, set, incr, del, ls, sessions and a flock-style `lock`, scoped by project and session
- [qemubox](qemubox/) — run a coding agent in a persistent QEMU VM that shares your project and agent settings. [firebox](qemubox/README.md#firebox) runs Firefox in a throwaway VM
- [bhctl](bhctl/) — bluetooth headphones: hi-fi playback, headset mic, or disconnect
- [diskclean](diskclean/) — free disk space in two levels, removing as it finds (no dry run), with a proof per kind: build dirs inside projects and unused docker images at level 1; toolchains and tool caches at level 2
- [rig](rig/) — ripgit: detached checkout, push, rebase, merge; push and fetch over HTTPS with the `gh` token (`rip -g`, `rif -g`); git aliases (`gco`, `gif`, `gib`, and more)
- [dispatch](dispatch/) — model launchers for any shell: `neon ~/dir` cds there and runs `agy` on that model; one symlink per model (`opus`, `gpt`, `neon`, ...); `dispatch models` prints the table
- [seccheck](seccheck/) — secrets, unsafe workflows and vulnerable dependencies in a git repo, through pinned gitleaks, zizmor and osv-scanner; also a GitHub action
- [tw-fetch](tw-fetch/) — X archiver (cookie auth) plus a keyless post reader
- [tg-fetch](tg-fetch/) — Telegram message and member collectors (telethon, env creds)
- [dc-fetch](dc-fetch/) — Discord channel archiver (discum, `DISCORD_TOKEN` env)
- [gloww](gloww/) — read markdown with glow at the terminal's real width
- [speclint](speclint/) — check spec numbering, status, index agreement and code pointers; run through uvx
- [llm-server](llm-server/README.md) — local OpenAI chat completions for Claude Code and Codex
- [socksium](socksium/) — chromium on a throwaway profile through a SOCKS5 proxy (default port 1080)

Makefile tools (`llm-server`, `udfix`, `kvs`, `rig`, `dispatch`, `seccheck`, `bhctl`, `diskclean`, `qemubox`, `gloww`, `speclint`, `socksium`):
`cd <tool> && make install`. PEP 723 scripts (`tw-fetch`, `tg-fetch`,
`dc-fetch`): `uv run main.py`.

External tools the Claude Code config uses:
[`kronael/sync/reference.md` § External tool commands](kronael/sync/reference.md#external-tool-commands-step-7).

## Claude Code toolkit

**Claude plugin path**:

```
/plugin marketplace add kronael/tools
/plugin install kronael@kronael
/kronael:sync
```

This runs [`kronael/sync/SKILL.md`](kronael/sync/SKILL.md), the single
source of truth for the procedure; re-run it to update. Run it from your
clone: sync merges your `~/.claude/` edits into the clone, then rebuilds
`~/.claude/` from it; a plugin snapshot cannot take edits.
Full rationale: [ARCHITECTURE.md](ARCHITECTURE.md#why-hybrid-plugin--sync-step).

### What's in the bundle

- **Skills** (`skills/`) — load on invocation
  ([skills/AGENTS.md § Flat skills vs router skills](skills/AGENTS.md#flat-skills-vs-router-skills)),
  plus workflow commands (`/commit`, `/ship`, `/refine`,
  `/diary`, ...). The `create` router skill bundles the creative-output
  generators ported from
  [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent/tree/main/skills/creative);
  only ones that run locally are bundled. Index and rationale:
  [skills/README.md](skills/README.md).
- **Agents** (`agents/`) — native model/effort bindings;
  [skills/AGENTS.md § Agent definitions](skills/AGENTS.md#agent-definitions)
  owns them.
- **Hooks** (`hooks/`) — lifecycle scripts for Claude Code, Codex, pi and
  Google's Antigravity CLI, with shared shell ask and deny rules.
  [Hook setup and limits](hooks/README.md).
- **Settings** (`settings-recommended.json`) — hook wiring, permissions,
  sandbox, env, and session retention, merged into `~/.claude/settings.json`.
  The always-apply keys of
  [`kronael/sync/reference.md` § Settings](kronael/sync/reference.md#settings-step-5)
  are applied on every sync without asking.
- **The `global` skill** — development wisdom installed as `~/.claude/CLAUDE.md`.
- **arizuko package** (`arizuko.yml`) — the skills and hooks that work in an
  arizuko agent, installed with `arizuko package add github.com/kronael/tools`;
  see [ARCHITECTURE.md § arizuko package](ARCHITECTURE.md#arizuko-package).

Repo layout: [ARCHITECTURE.md § Repo shape](ARCHITECTURE.md#repo-shape).

## Codex sync bridge

```sh
codex plugin marketplace add kronael/tools
codex plugin add kronael@kronael
```

In a fresh Codex thread, ask `Use @kronael-sync to sync Kronael.` — or, to
repair only the Codex side,
`Use @kronael-sync to bridge CLAUDE.md, .claude/skills, and hooks into Codex.`

The plugin holds one skill,
[`kronael-sync`](plugins/kronael/skills/kronael-sync/SKILL.md). It runs the
same sync from the source root that skill finds, then exposes the installed
bundle to Codex, where skills are invoked as `@skill-name`. Details:
[`kronael/sync/reference.md` § Codex bridge](kronael/sync/reference.md#codex-bridge-step-6).

Troubleshooting:

- `kronael` missing from Codex: `codex plugin marketplace upgrade kronael`,
  then `codex plugin add kronael@kronael`.
- Skills missing in Codex: run the bridge prompt, start a new thread, open `/skills`.
- Global wisdom missing in Codex: run the bridge prompt, check that
  `~/.codex/AGENTS.md` holds the `kronael:start` block, start a new thread.
  `AGENTS.override.md` takes precedence when present.
- Hooks missing in Codex: run the bridge prompt, then in a fresh Codex TUI
  session open `/hooks` and trust the changed command hooks.
- Claude hooks missing after a sync: rerun the sync (`/kronael:sync`, or
  `@kronael-sync` from Codex); it merges hook
  wiring from `settings-recommended.json`.
- Codex says `Skipped loading ... invalid SKILL.md`: run
  `make skills-frontmatter-fix`, re-sync with `@kronael-sync`, start a new thread.

## License

The root [Unlicense](LICENSE) is the default. A tool with its own LICENSE uses
that license for its directory. [llm-server](llm-server/LICENSE) uses MIT.
Third-party notices are in [NOTICE](NOTICE).

## Documentation

| Doc | Purpose |
|-----|---------|
| [AGENTS.md](AGENTS.md) | Repo conventions for Codex and Claude Code; `CLAUDE.md` is a symlink to it |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Repo shape, sync paths, sync strategies, org overlays |
| [rig/cookbook.md](rig/cookbook.md) | Daily git recipes with `rig` on a detached HEAD |
| [docs/agents/repository.md](docs/agents/repository.md) | Set up a repository for agents |
| [skills/README.md](skills/README.md) | Skill rationale, index, and workflow diagram |
| [skills/astgrep/lints.md](skills/astgrep/lints.md) | Adopt the lint packs in a project; refine fallback and rule tests |
| [hooks/README.md](hooks/README.md) | Hook system overview |
| [hooks/ARCHITECTURE.md](hooks/ARCHITECTURE.md) | Hook wiring and the command checks |
| [hooks/flows.md](hooks/flows.md) | Per-hook input, output and state |
| [qemubox/ARCHITECTURE.md](qemubox/ARCHITECTURE.md) | qemubox boot path, boot time budget, gpg forwarding |
| [kronael/sync/SKILL.md](kronael/sync/SKILL.md) | Sync procedure (all paths) |
| [CHANGELOG.md](CHANGELOG.md) | Release history |
| [BUGS.md](BUGS.md) | Open issues |
| [docs/](docs/) | Research notes behind individual skills; the repository guide above |
| [NOTICE](NOTICE), [LICENSE](LICENSE) | Upstream attribution; the Unlicense |
