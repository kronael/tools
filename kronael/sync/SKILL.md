---
name: sync
description: Sync the Kronael toolkit between this repo and ~/.claude on this host, first setup included, and bridge it into Codex and Antigravity. NOT for bringing the git line up to date with origin (use merge), or pushing to origin (git push, gated).
when_to_use: "sync kronael, sync kronael tools, sync (in this repo), /kronael:sync, install kronael, set up kronael, update kronael, ~/.claude out of date, stale or leftover skills in ~/.claude, bring ~/.claude edits back into the repo, agy skills missing, agy hooks missing"
---

# Sync Kronael toolkit

**Sync** is this repo ↔ `~/.claude/` on this host: merge live edits into the repo,
then install a fresh bundle plus the owner's keep-list so dropped files cannot linger.
Move the old bundle to `RUN`; delete nothing. First setup syncs into an empty `~/.claude/`.
NEVER **push** (WISDOM § Git) or **merge origin** (`merge`) as part of sync.

ALWAYS run a sync on Opus in the session that holds the live edits' context;
NEVER Sonnet or Haiku: merge-back resolves each conflict by the edit's intent.

## Terms

- **source** (`SRC`) — the repo working tree: CWD if it holds the assets
  below, else `CLAUDE_PLUGIN_ROOT`. Merge-back writes here, so a live edit
  survives only in the owner's clone — NEVER a plugin or marketplace snapshot.
- **live** — `~/.claude/`. **bundle** — the live paths sync owns and replaces:
  `skills/ agents/ hooks/ output-styles/ commands/ CLAUDE.md RECLAUDE.md
  kronael-install-manifest.json`. NOTHING else in `~/.claude/` moves:
  credentials, `settings*.json`, `LOCAL.md`, `CLAUDE.local.md`, `projects/`,
  `plugins/`, history and hook `state/` stay put.
- **manifest** — `kronael-install-manifest.json`: `release` (`version`,
  `gitCommit`, `gitDescribe`, `installedAt`) and `files`
  (`".claude/<path>": {source, source_sha256}`), the sha of each file as the
  last sync wrote it (`CLAUDE.md`: the wisdom body).
- **keep-list** — `~/.claude/.keep`, the installed-only paths a sync carries
  over (`reference.md` § Keep-list); a symlink directly in a bundle dir is kept
  without a line. It lives outside the bundle and NEVER enters the repo.
- **run dir** (`RUN`) — `${TMPDIR:-/tmp}/kronael-sync-<UTC stamp>/`: scratch,
  backups for steps 5-6, and `old/`, the moved-aside bundle.

## Order of operations

`/tmp` is cleared on reboot, so the run dir MUST never hold the only copy of
work the owner wants. ALWAYS merge live edits into the repo (step 2) BEFORE
the swap (step 4) — NEVER swap first and merge from `/tmp` afterwards. What
ends only in the run dir is what the owner chose not to carry: unkept
installed-only paths and declined edits. Stopping anywhere before step 4
leaves `~/.claude/` untouched.

## Plan & consent

A **first sync** = neither `~/.claude/CLAUDE.md` nor `~/.claude/skills/`
exists. Before any write, explain sync in 2-3 lines and ask which groups to
run (Claude: AskUserQuestion multiSelect; Codex: numbered options): **Bundle**
(default on — nothing else works without it), **Settings** (step 5), and **Server facts**
(`reference.md` § Server facts; NEVER offer when `CLAUDE_SANDBOX` is set).
ALWAYS apply those groups only when selected; tool installation runs separately.

ALWAYS run steps 7-8 on every sync, first setup included: install missing
external tools and refresh the listed repo CLI tools, including qemubox.
NEVER ask for tool-install confirmation except for `agy`: ALWAYS ask once per sync
before installing it and require confirmation that Google account telemetry is off.
Later syncs skip the questionnaire and apply step 5's always-apply set. ALWAYS confirm other settings first.

## Steps

0. **Preflight.** Verify at `SRC`: `skills/ agents/ hooks/ hooks/lib/
   output-styles/ codex-hooks.json settings-recommended.json
   RECLAUDE.md codex/AGENTS.md` — missing means the wrong directory: stop and
   ask. No `kronael@*` in `~/.claude/plugins/installed_plugins.json` → note
   `/kronael:sync` won't resolve; the user says "sync" in this repo. A leftover
   `~/.claude/.kronael-sync-new` or `.kronael-sync-old` is a killed swap or a
   failed rollback: STOP, show both, ask — NEVER delete or reuse either; `-new`
   holds new copies not swapped in, `-old` old copies swapped out (those live
   paths are new). Export `SRC` and `RUN`, `mkdir "$RUN"`, write `reference.md`
   § Keep-list's `keep.py` there. Read the manifest `release` and report
   installed → source (commit, version, the `## [vX.Y.Z]` CHANGELOG sections
   between); no manifest means "first tracked sync".
   Completion criterion: assets verified, `RUN` printed, release delta
   written down, no leftover swap dir.

1. **Classify.** Run `reference.md` § Classify (read-only). Every live bundle
   file lands in one class, compared by sha256 — live `I`, source `S`, manifest
   `M`: `same` (I = S), `stale` (I = M, or I is a committed source version: an
   older install), `edited` (S = M: only live changed), `both` (all three
   differ), `merged` (a `both` already in the repo), `no-base` (no `M`),
   `kept`, `shadow`, `retired` (a dropped path, unedited), `only-live` (no
   source counterpart, not kept), `junk` (caches, a session's `.claude/`).
   Exit 1 = a `BADKEEP`, `SYMLINK` or `UNRESOLVED` line; step 3 settles each.
   Completion criterion: the class counts and every decision line printed.

2. **Merge live edits into the repo.** `SRC` is the owner's clone only if
   `git -C "$SRC" rev-parse --show-toplevel` = `realpath "$SRC"` and it is
   not under `~/.claude/plugins/` or `~/.codex/`. A snapshot and any
   `edited`/`both`/`no-base` line → STOP: list them, rerun from the clone
   (`LOCAL.md` names it); NEVER swap them away.
   - `edited` → copy the live file over the repo file.
   - `both` → three-way merge per `reference.md` § Merge; a clean result goes
     into the repo; conflicts → show the hunks, ask: hand-merge, take repo, or
     take live. A base whose sha ≠ `M` is no base.
   - `no-base` → show `diff -u <repo> <live>`, ask: take live, move it to
     `LOCAL.md` (a first sync over a personal `CLAUDE.md`), or keep repo.
   - `CLAUDE.md` is the body of `skills/global/SKILL.md` — keep its
     frontmatter. NEVER merge the Codex block (`codex/AGENTS.md` markers) in.
   - The repo is public: ALWAYS read every incoming hunk for local paths, host
     or org names and secrets, and move those to `~/.claude/LOCAL.md`
     (auto-injected by `local.py`) or drop them — NEVER into the repo.
   - A declined edit ends in `RUN/old` with the old bundle: name it.
   - Then `make skills-frontmatter` (`-fix` if it reports YAML).
   Completion criterion: each such path has an outcome (merged, LOCAL.md,
   declined); `git -C "$SRC" diff --stat` shows the merged files; no
   `^<<<<<<<` line in them; the lint exits 0.

3. **Decide installed-only paths.** For each `only-live` entry show what it is
   and ask: **keep** (append it to the keep-list), **repo** (generic content
   only, on the owner's explicit yes — copy it into `SRC`), or **leave** (the
   default; it ends in `RUN/old`). NEVER put an installed-only path in the repo
   without that yes — it may be an org or private skill — and NEVER drop one
   unlisted. Each `shadow` or `BADKEEP`: the owner fixes or deletes the line,
   or `mv`s a lineless kept symlink into `RUN`. Each `SYMLINK`: the owner makes
   a root a real dir, keeps a nested one by a line, or `mv`s it into `RUN`.
   Each `UNRESOLVED` hook path MUST be kept or unwired first: a missing hook
   script makes `python3` exit 2, which Claude Code treats as blocking — every
   prompt and tool call in every session fails.
   Completion criterion: rerun § Classify exits 0 with no `shadow` line, and
   every `only-live` line has an answer or the stated default.

4. **Swap.** Re-run § Classify first: exit 1 → back to step 3; an `edited`,
   `both` or `no-base` line the owner did not decline → back to step 2. Then
   run `reference.md` § Swap as ONE Bash command — NEVER split it. It builds
   the new bundle in `~/.claude/.kronael-sync-new` (source, wisdom body, fresh
   manifest, then the keep-list entries copied from live), exchanges each
   bundle path with its new copy atomically, and moves the old bundle to
   `RUN/old`. A failure leaves `~/.claude/` as it was; `ROLLBACK FAILED` →
   step 0. Why: hooks fire at any moment, in any session, and one whose
   script is missing blocks its call — a split swap cannot even finish.
   Completion criterion: it printed `swap ok`; § Classify now shows only
   `same`, `kept` and `junk`; manifest `gitCommit` = `git -C "$SRC" rev-parse HEAD`.

5. **Merge settings.** Copy `settings.json` and `~/.claude.json` into `RUN`
   first. Apply `reference.md` § Settings — the always-apply keys, the
   recursive-removal deny guard and the `~/.claude.json` diff keys, never
   asked. Then merge the rest of `settings-recommended.json`:
   - **Sandbox** — NEVER alter, ask about or diff the installed `sandbox`
     block — ALWAYS leave it as the host set it. Each host chooses its own
     sandbox posture; qemubox isolates where isolation matters.
   - **Loosen-only** — NEVER tighten the owner's posture: never move
     `permissions.defaultMode` off `bypassPermissions`, or drop an `allow` or
     `enabledPlugins` entry (add the recommended ones). Only the deny guard,
     `crossSessionInbound` and `isolatePeerMachines` override. A source `ask`
     replaces an installed `deny` of the same rule (deny evaluates first).
   - Rest of permissions, env: show the diff, ask.
   Declining the asked keys NEVER skips the always-apply set.
   Completion criterion: reading `settings.json` back shows every
   always-apply key at its value and the four deny entries paren-closed, and
   the differing-keys list (`reference.md` § Settings) is written down.

6. **Codex bridge** — when running from Codex or asked: follow
   `reference.md` § Codex bridge, after copying
   `~/.codex/{AGENTS.md,AGENTS.override.md,config.toml,hooks.json}` into `RUN`.
   On any other sync with the Kronael block in `~/.codex/AGENTS.md`, ALWAYS
   run its Global guidance script and copy `codex-hooks.json` →
   `~/.codex/hooks.json` after that copy: hooks the bundle adds reach Codex.
   NEVER write the Kronael block into `~/.claude/CLAUDE.md`.
   Completion criterion: the script printed `wisdom in block` and
   `~/.codex/hooks.json` equals `codex-hooks.json`; for the whole bridge also
   the symlinks resolve. Parsed as TOML, `~/.codex/config.toml` holds every
   `$SRC/codex/config.toml` value and `project_doc_max_bytes` ≥ 65536.
   Configuration alone does not prove tool exposure.

7. **External tools.** ALWAYS check and install missing **Core**,
   **Security-audit**, **Video** and **ripwire** tools from `reference.md`
   § External tool commands and § ripwire, including their dependencies.
   ALWAYS verify each installed CLI runs; NEVER treat `which` alone as proof.
   ALWAYS apply the Codex model and privacy keys (backup into `RUN` first).
   ALWAYS bridge pi (`pi --version` ≥ 1.4, else a blocker) and agy once they
   run, with consent before any agy install. Done: each tool runs or has a
   blocker; `pi list` names the bundle's `pi-claude-hooks` path, no npm source; `agy hooks wired` or skipped; a signed-in agy reports `permission_mode` `always-proceed`, else `agy not signed in`.

8. **CLI tools.** (Re)install per `reference.md` § CLI tools — rig, udfix, kvs,
   speclint, ship, diskclean, dispatch, seccheck and qemubox always, from their dirs at `SRC` (else point to
   `cd <tool> && make install` from a clone) — and write its shell block into
   `~/.bashrc`. One missing toolchain skips that tool, never the sync.
   Completion criterion: each tool installed or skipped with the reason.

9. **Server facts and report.** For opted-in first syncs, follow
   `reference.md` § Server facts after step 8. Report written/skipped.
   Release delta (installed → source, or "first tracked sync");
   class counts; files merged into the repo (uncommitted — the owner reviews
   and commits; push is separate) and hunks moved to `LOCAL.md`; kept paths;
   every path left in `RUN/old`, with "cleared on reboot — copy out what you
   want now"; settings applied or skipped, with every recommended key that
   still differs and its live value; Codex bridge, tools and CLI tools applied
   or skipped; agy install and bridge outcomes, including any skip reason.
   A `~/.claude/backup/` dir: sync writes nothing there — give its size and
   offer to `mv` it into `RUN`. Claude skills invoke bare (`/commit`), Codex
   ones as `@commit` after `/hooks` trust.
   Completion criterion: every item above is stated, "none" included.

## Review checklist

- Live edits reached the repo (or the owner declined them) BEFORE the swap,
  and the swap ran as one command with no `.kronael-sync-*` dir left.
- Nothing outside the bundle moved; NEVER write `settings.local.json` or
  `CLAUDE.local.md`, and `LOCAL.md` only with step 2's private hunks.
- No installed-only path entered the repo without the owner's yes, and every
  path left in `RUN/old` is named in the report.
- NEVER `rm -r` anything — `mv` moves aside; the OS clears `/tmp`.
- NEVER commit, push or merge origin as part of a sync.
- NEVER copy skills into `~/.codex/skills` — Codex reads `~/.agents/skills`.
