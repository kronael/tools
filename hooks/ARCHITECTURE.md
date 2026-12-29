# Hooks Architecture

## Overview

```
User Prompt ──> UserPromptSubmit ──> prompt_nudge.py (keyword → command/agent;
                                                      /solve on a new task;
                                                      caveman skill line)
                                 ──> local.py        (LOCAL.md on first prompt)
                                 ──> memory_nudge.py (session memory, once/session)

Subagent ──> SubagentStart ──> prompt_nudge.py (/solve for the brief)

Tool call ──> PreToolUse  ──> pretool_nudge.py   (shell guards / settings rules / GitHub gates / file nudges)
                          ──> caveman.py         (SendUserMessage: caveman line ceiling)
          ──> PermissionRequest ──> pretool_nudge.py (answers a due prompt from a live grant)
          ──> PostToolUse ──> post_tool_nudge.sh (rumdl fmt on a written .md via
                                                  pretool_nudge.py; periodic
                                                  diary nudge)

Claude stops ──> Stop ──> stop.py       (diary block; away block)

Compaction ──> PreCompact ──> local.py        (LOCAL.md)
                          ──> reclaude.py     (RECLAUDE.md + preservation note)
                              both print a systemMessage, which Claude discards
                              (BUGS.md HOOKS-PRECOMPACT-HAS-NO-CONTEXT-CHANNEL)

Compaction complete ──► SessionStart (compact) ──► memory_nudge.py (recall + memory pass request)
```

Claude event/matcher wiring is owned by `../settings-recommended.json`.
Codex uses `../codex-hooks.json` through `codex_hook.py`. Pi reads the Claude
settings through `pi-claude-hooks`. Antigravity uses `agy-hooks.json` through
`agy_hook.py`.

## Components

### lib/ (shared modules, not hooks)

[Input, output and flow](flows.md#lib-shared-modules-not-hooks).

### codex_hook.py (Codex adapter)

[Input, output and flow](flows.md#codex_hookpy-codex-adapter).

### agy_hook.py (Antigravity adapter)

`agy_hook.py` normalizes Antigravity CLI events to the shared hook payload.
It uses `conversationId` for session state. It maps the `CommandLine` argument
of `run_command` to a Bash command and reads file paths from `Path`,
`TargetFile` or `AbsolutePath`. The matchers live in [agy-hooks.json](agy-hooks.json).
The map includes Gemini API file tools, whose hook payloads are unverified.

```text
PreInvocation  ─► local.py + prompt_nudge.py + memory_nudge.py on invocation zero ─► injectSteps
PreToolUse     ─► pretool_nudge.py ────────────────────────────► deny / force_ask
PostToolUse    ─► post_tool_nudge.sh
Tool context   ─► pending text by conversation ─► next PreInvocation ─► injectSteps
Stop           ─► stop.py on NO_TOOL_CALL ─────────────────────► continue on block
```

A conversation whose `rootConversationId` is another one is a subagent: its
payloads carry `agent_id`, so `stop.py` is silent for it, and its invocation zero
runs only `prompt_nudge.py`, as `SubagentStart`. A top-level invocation zero runs
`local.py`, `prompt_nudge.py` and `memory_nudge.py` in that order. An invocation zero whose
`lastUserInput` equals the conversation's previous one is a subagent reply waking
the parent, not a prompt: the adapter skips it, remembering the last prompt in
`agy-prompt-<conversationId>` under the state directory.

`PreInvocation` drains pending text and sends it as a system message in
`injectSteps`. The Stop adapter treats a nonzero `executionNum` or a true
`continuationActive` as an active continuation to prevent repeated nudges.
The [compaction gap](../BUGS.md#hooks) limits what the bridge can restore.

`PreToolUse` translates a block to `deny`. An ask defaults to `force_ask`,
except when the adapter cannot identify the agy process, which counts as
skipping and returns `deny`. A failed `pretool_nudge.py` run (launch error,
timeout, nonzero exit, or stdout that is not a JSON object) is also a `deny`;
empty stdout with exit 0 stays silent, and the other events fail open.
It searches `/proc` for the agy ancestor and checks `--dangerously-skip-permissions`.
When it finds the process, it also reads `toolPermission` from `--settings` or
`~/.gemini/antigravity-cli/settings.json`. If it detects the skip flag,
`always-proceed` or `proceed-in-sandbox`, it returns `deny` for an ask.
Sync and the qemubox guest set `always-proceed`, so a bridged agy receives
`deny` for every ask.
The `proceed-in-sandbox` runtime behavior is unverified.

### prompt_nudge.py (UserPromptSubmit + SubagentStart)

[Input, output and flow](flows.md#prompt_nudgepy-userpromptsubmit--subagentstart).

### pretool_nudge.py (PreToolUse; PostToolUse via post_tool_nudge.sh)

**Input:** JSON with `tool_name`, `tool_input` (`file_path`, `notebook_path`,
`command`, `cmd`, or `apply_patch` patch text), `session_id`,
`transcript_path`, and the event (`hook_event_name`, read via
`lib/state.py`).
**Output:** `{"decision": "block", "reason": "..."}`,
`hookSpecificOutput.permissionDecision` with its reason,
`hookSpecificOutput.additionalContext`, or silent.

**PostToolUse flow** (`format_markdown`):
1. Not a `Write`/`Edit`/`MultiEdit` of an existing `.md` → silent.
2. Walk up from the file to the first directory holding `.git` (a worktree's
   `.git` file included); none, or no `.rumdl.toml` there → silent: the
   repository did not opt in, and a nested clone never inherits a config.
3. Run `<root>/node_modules/.bin/rumdl`, else `rumdl` on PATH, as
   `rumdl fmt -- <path relative to root>` from the root, so the config's
   `exclude` applies; `RUMDL_TIMEOUT_S` caps the run.
4. Exit 0 → silent (Claude Code reports a file a hook changed, and an Edit
   whose `old_string` spans a reflowed line fails rather than applying to stale
   text). Non-zero exit → one line with rumdl's first output line; no binary,
   a timeout or an OS error → one line, and a timed-out run gets the written
   bytes back.

**Grant flow** (`answer_request` on PermissionRequest, `add_grant` on PostToolUse):
1. A prompt is due for a Bash call: a settings `ask` rule or this hook's own ask raised it.
2. `call_grant` names the class of the call. The whole text must match one of these forms, each
   after at most `cd <dir> &&` and `timeout <n>`, and before at most `2>&1` and `| tail -<n>` or
   `| head -<n>`. The values are literal: no `$`, backtick, brace or `<`.

   | Form | Class |
   |---|---|
   | `rip -g`, `rig p -g` or `rig push -g` with `<src>:refs/heads/<head>` refspecs only | `LAND` when one head is `master` or `main`, else `PR` |
   | `gh api -X PUT repos/<repo>/pulls/<n>/merge` | `LAND` when the base is `master` or `main`, else `PR`; none when the one `gh` read of it fails or takes over `READ_TIMEOUT_S` |
   | `gh api repos/<repo>/pulls/<n>/reviews[/<id>/events]` with the event `COMMENT` or `REQUEST_CHANGES` | `PR` |
   | `gh pr create` with the flags of `PR_CREATE` | `PR` |

   `<repo>` is the slug of `origin` in the call's directory, or `{owner}/{repo}`.
3. No class → silent, the prompt shows. A live `grant-<class>` key → `decision.behavior: allow`
   and one `systemMessage`. Else the hook writes `grant-asked-<digest of the command>` = class
   and the prompt shows.
4. On PostToolUse, a call whose mark exists turns the mark to `used` with compare-and-set and
   writes `grant-<class>`: `until <local time>`, 86400 s for `pr`, 600 s for `land`.

| Key | Scope | Value and expiry |
|---|---|---|
| `grant-pr`, `grant-land` | session, project of the call's directory | `until YYYY-MM-DD HH:MM`; 86400 s and 600 s |
| `grant-asked-<16 hex>` | the same | the class, one day; `used` for one second once a grant was written |

The settings `ask` rules stay the gate: a failed hook, a missing kvs and every other command,
an approving review, `git push`, `rip <branch>` (it pushes all tags), `gh pr merge` and GraphQL
included, end in the prompt. The grant is no security boundary: hook, store and agent are one Unix user, and the block
on `kvs … set|incr … grant-` stops the plain spelling only. Only Claude Code sends
`PermissionRequest`; Codex, agy and pi ask as before. A default head named other than `master` or
`main` counts as PR work, and no settings rule guards it. A call that fails sends no PostToolUse,
so it starts no grant; behind `| tail` a refused push does not fail.

**PreToolUse flow:**
0. `load_repo_rules` runs after the guards pass and adds to the output. The
   directories a call works in are its `cwd`, each `cd` and `git -C` target of
   a shell command (resolved in order; a `$VAR` or backtick argument is
   skipped) and the directory of a file path. Each directory walks up to the
   first `.git`; a root not yet in the session cache injects its `AGENTS.md`,
   else `CLAUDE.md`, once as `additionalContext`. Payloads without a harness
   tag skip the first repository. Codex and agy can inject it. Skipped:
   `~/.claude/CLAUDE.md`, and a file whose bytes were already injected (a
   worktree of an injected repository). A file over `RULES_MAX_BYTES` becomes
   a one-line pointer. Any error → no output. Injected rules remain verbatim
   (`codex_hook` skips the `/skill` rewrite for them).
1. For shell tools, `unsafe_command_reason` applies the shell guards.
   Codex calls also reject recursive `codex resume` or `codex exec resume`.
   The command checks run in order, outside the file-nudge cache.

   1. `settings_decision` reads `Bash(<glob>)` entries from
      `permissions.deny` and `permissions.ask` in `~/.claude/settings.json`.
      It splits on unquoted shell separators and ignores heredoc bodies.
      A deny match blocks the call. An ask match waits for
      the GitHub checks. Missing or invalid settings supply no rules.
      Claude Code enforces these rules itself, so the check runs only for
      Codex, agy and pi (`PI_CLAUDE_HOOKS=1`); a second check would prompt twice.
   2. `gh_text_lint.command_reason` blocks a post if its body fails lint,
      cannot be read, or is required but absent.
   3. `command_action` asks for a review approval, PR merge or review submit.
      `ARIZUKO_GH_WRITE=1` skips this action prompt for an arizuko guest with
      the folder's `gh:write` grant. It does not skip settings rules.
   4. A settings ask that reaches this step uses the same `ask_output` as the
      action check. Claude Code receives a native ask. Codex receives deny
      with the pending command. Pi's extension asks with a UI and blocks
      without one. The agy adapter maps ask as described above.

   A command that passes the checks and names an instruction file gets a
   `/wisdom` nudge once per session.
2. For file tools, extract `file_path`, `notebook_path`, or explicit
   `apply_patch` file headers.
3. Map path to a skill: special filenames first (an instruction file →
   `/wisdom`, `pyproject.toml` → `/py`, `Makefile` → `/mk`,
   `Dockerfile`/compose/workflows → `/ops`), then extension via
   `EXT_SKILLS` (`.rs` → `/rs`, `.html` → `/htmx`, ...).
4. Dedupe per session+file via the stamp `extnudge-{session_id}` in
   `~/.claude/state` (`lib/state.py`) so each nudge fires once.
5. Emit "Editing/reading <file> — follow <skill> conventions.", plus
   " Read ~/.claude/skills/software/code.md first." when the skill is in
   `CODE_SKILLS`.
Codex sees `<skill>` as `@py`, `@go`, etc.

The action check covers visible supported `gh` commands. It does not enforce
GitHub branch protection or cover arbitrary scripts, aliases, curl, browsers or
all MCP tools. Disabled, untrusted, failing or timed-out hooks cannot protect a
call. A configured interactive host must still demonstrate its prompt behavior.
The installed hook and its active wiring determine which guard runs; an edited
source file does not prove that the runtime uses it.

[Native tool approval](flows.md#native-tool-approval) is separate from hook
output.

### gh_text_lint.py (library + CLI)

[Input, output and flow](flows.md#gh_text_lintpy-library--cli).

### caveman.py (PreToolUse on SendUserMessage)

[Input, output and flow](flows.md#cavemanpy-pretooluse-on-sendusermessage).

### post_tool_nudge.sh (PostToolUse)

[Input, output and flow](flows.md#post_tool_nudgesh-posttooluse).

### local.py (UserPromptSubmit + PreCompact)

[Input, output and flow](flows.md#localpy-userpromptsubmit--precompact).

### reclaude.py (PreCompact)

[Input, output and flow](flows.md#reclaudepy-precompact).

### stop.py (Stop)

[Input, output and flow](flows.md#stoppy-stop).

### memory_nudge.py (SessionStart compact + UserPromptSubmit)

[Input, output and flow](flows.md#memory_nudgepy-sessionstart-compact--userpromptsubmit).

[Error handling and extension points](flows.md#error-handling).
