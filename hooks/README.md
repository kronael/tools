# Kronael Hooks

Lifecycle hooks: keyword routing, language-skill nudges, LOCAL.md injection,
shell permission checks, a GitHub text gate, a message length check for brief
mode, Markdown formatting, a diary check on stop and a session memory nudge.
Scripts install to `~/.claude/hooks/`.

| Harness | Wiring | Check |
|---|---|---|
| Claude Code | Sync merges [recommended settings](../settings-recommended.json) into `~/.claude/settings.json`. | Inspect `/hooks`. |
| Codex | Sync installs [codex-hooks.json](../codex-hooks.json) as `~/.codex/hooks.json`. | Trust new or changed commands in `/hooks`. Codex silently skips untrusted hooks. |
| pi | Sync installs the bundled, patched `pi-claude-hooks/`, which reads only `~/.claude/settings.json`. | `pi list` shows the extension. `/claude-hooks` lists its hooks. |
| Antigravity CLI | Sync merges [agy-hooks.json](agy-hooks.json) into `~/.gemini/config/hooks.json`. | `/hooks` lists the `kronael` group. |

Host sync installs agy only after the user confirms that account data
collection is off. Sync bridges an agy that runs without asking to install it.
A trusted qemubox guest merges the agy hook group at boot if the bundle
supplies it. [Host sync steps](../kronael/sync/reference.md#external-tool-commands-step-7)
· [Guest setup](../qemubox/reference.md#what-crosses-into-the-vm).

`statusline.py` shows the model and percent used for context (`c`) and week (`w`) in Claude Code and agy.
It refreshes Codex (`cx`) and agy’s Gemini pool (`ag`) in the background every five minutes while active.
Claude Code (`cl`) supplies its week on stdin.

`skill_frontmatter_lint.py` also lives in `hooks/` and runs on demand, not from
a lifecycle event: from `make skills-frontmatter` and pre-commit. The spec
linter is the standalone [speclint](../speclint/) command. Its README owns
installation and consumer pre-commit integration; the lifecycle is in
`../skills/specs/format.md` § Before commit.

## The hooks

### prompt_nudge.py (UserPromptSubmit + SubagentStart)

Matches prompt keywords to skills. Model and second-opinion requests reach
`/dispatch`. Provider requests reach `/codex`, `/claude` or `/agy`. Explicit
model and effort overrides stay in the prompt. Codex uses `@skill` in nudges.

The hook nudges `/solve` on a first prompt, an unrouted prompt after the idle
threshold, or a supported subagent event. Pi's extension does not map
`SubagentStart`. The output style controls the caveman reminder. On Codex
and agy, the presence of the bridged style file controls it.
[Prompt nudge flow](flows.md#prompt_nudgepy-userpromptsubmit--subagentstart).

### pretool_nudge.py (PreToolUse)

Suggests a language skill once per session and file. Instruction files map
to `/wisdom`. The hook also runs shell guards and checks GitHub text and
actions. An unreadable, missing or invalid required post body blocks the
command. The GitHub action gate asks for approval on review approval, review
submission or a PR merge. A draft review without a submit event can stay
pending. [GitHub text and action checks](flows.md#gh_text_lintpy-library--cli).

To check a body by hand, run
`python3 ~/.claude/hooks/gh_text_lint.py pr|issue|comment <file>` with one kind.
For a PR, the CLI also accepts `--draft` and `--title`. The PR opening has a
400-character cap and the whole body a 1,000-character cap. A comment has
a 240-character cap and an issue a 3,000-character cap.

Every wired shell call uses the `Bash(<glob>)` ask and deny rules in
`~/.claude/settings.json`. A deny blocks the call. An ask goes to Claude
Code's permission prompt or pi's confirmation UI. Pi blocks if it has no UI.
Codex cannot request approval from this hook, so it blocks and names the
command. Antigravity requests confirmation with `force_ask` or denies the
call if the adapter detects a prompt-skipping mode.
[Command check order](ARCHITECTURE.md#pretool_nudgepy-pretooluse-posttooluse-via-post_tool_nudgesh).

One yes on a permission prompt holds for the session in that repository: 1 day
for PR work, 10 minutes for a push or a PR merge into `master` or `main` and
for an approving review. `kvs ls grant-` lists what holds; the
`kvs -p <dir> del grant-<class>` line the hook printed ends it.
[Grant flow](ARCHITECTURE.md#pretool_nudgepy-pretooluse-posttooluse-via-post_tool_nudgesh).

On PostToolUse, the hook runs `rumdl fmt` after a Markdown write or edit in a
repository with a root `.rumdl.toml`. A nested repository needs its own
config. Codex's `apply_patch` is not a write it formats.

### caveman.py (PreToolUse)

Holds a brief-mode reply to the caveman ceiling before the user reads it. In
brief mode the user reads only `SendUserMessage` calls; plain assistant text
stays in the detail view. `"CLAUDE_CODE_BRIEF": "1"` in the `env` of
`~/.claude/settings.json` turns brief mode on, and `settings-recommended.json`
sets it. `claude --brief` and `"defaultView": "chat"` work only on an account
that has Claude Code's `tengu_kairos_brief` gate. The hook counts the words and non-empty lines of
the call's `message` outside code fences, a link by its text, and measures each table's drawn width.
The ceiling is the hard ceiling of `../skills/caveman/SKILL.md` § Budget for the screen
`CAVEMAN_SCREEN` names: `terminal` (the default) 120 words and 16 lines, `mobile` 50 words and 6
lines. A qemubox session gets the variable through `-e CAVEMAN_SCREEN`, from the command line or
`~/.qemuboxrc`. The words get
20% slack on the words for the agent's own miscount, and 80 columns for a table. A longer message is
denied with one line, `Too long: 61 words, limit 60. Cut it, or resend with this first line:
override with <key>`, and Claude Code does not deliver a denied message, so the user reads one copy.

Each denial names a random one-time key. A resend whose first line is
`override with <key>` passes up to three times the ceiling, and the hook removes
that line from the delivered message. A resend over that is denied with a
second key, which passes at any length: the two steps of
`../skills/caveman/SKILL.md` § Override. A key covers the next
`SendUserMessage` call only: that call spends it, whatever it carries. An `override with` line with any other key is
plain text, measured with the rest of the message.

Silent unless `~/.claude/settings.json` selects `caveman`; a project's own
`outputStyle` setting is not read. Each call is measured alone, so several
calls in one turn each get the ceiling. A session without the
`SendUserMessage` tool never runs the hook; outside brief mode the output
style and `CAVEMAN_NUDGE` are the only pointers at the skill.
`test_caveman.py` pins the cap to the skill. Codex does
not wire it.

### post_tool_nudge.sh (PostToolUse)

Pipes a payload that names a `.md` file through `pretool_nudge.py` first (the
Markdown reflow above); a note from it is the call's only output. Inside a git
repo it then counts the call in kvs and pipes a session's first call of each
10 minutes and every 100th to `stop.py`. Non-blocking, always exits 0.

### codex_hook.py (Codex adapter)

Translates Codex events and hook replies. The adapter rewrites nudge skill
names to `@skill` and drops context-only PreCompact output.
[Codex adapter flow](flows.md#codex_hookpy-codex-adapter).

### agy_hook.py (Antigravity adapter)

Runs prompt nudges, file and shell checks, and stop checks through the
shared scripts. File nudges reach the model at the next invocation.
The adapter wires no compaction event.
[Antigravity adapter flow](ARCHITECTURE.md#agy_hookpy-antigravity-adapter).

### local.py (UserPromptSubmit + PreCompact)

Injects `~/.claude/LOCAL.md` (and `$cwd/LOCAL.md` if present) on the
first prompt of a session; every later prompt is silent. On PreCompact it
prints the same content as a `systemMessage`, which Claude discards
(BUGS.md HOOKS-PRECOMPACT-HAS-NO-CONTEXT-CHANNEL). State: the session-keyed
stamp `local-{session_id}` in `~/.claude/state` (`lib/state.py`).

### reclaude.py (PreCompact)

Prints `~/.claude/RECLAUDE.md` before compaction, with a note instructing
the model to preserve the wisdom, as a `systemMessage`, which Claude
discards (BUGS.md HOOKS-PRECOMPACT-HAS-NO-CONTEXT-CHANNEL).

### stop.py (Stop)

Real `Stop` emits top-level `decision: "block"` if today's diary entry is
missing or >1h stale ("Run /diary"; Codex sees `@diary`). A session hears a
nudge again only when what it reports changed — for the diary, the entry's
write time — and then at most every 10 minutes (`NUDGE_INTERVAL`). The state
lives in [kvs](../kvs/), keyed by the harness's session id
([state](flows.md#stoppy-stop)). From `PostToolUse` the same check emits
advisory `hookSpecificOutput.additionalContext` and never blocks a tool call.

Today's entry is `~/.claude/projects/<slug>/diary/YYYYMMDD.md` (UTC date),
keyed on the repo's main worktree — the first entry of `git worktree list`,
so every linked worktree reads the same file (rule: `../skills/diary/SKILL.md`
§ Where it lives; detail: `flows.md` § stop.py). A diary inside the repo does not
count.

A subagent gets no nudge.

Under the [`ship` CLI](../ship/), each `claude` process carries its role in
`SHIP_ROLE`. A worker (`worker-<id>`) also gets a commit nudge while
`git status --porcelain -uno` shows changes ("Run /commit"): it is what makes
a worker commit. A `git status` that fails there blocks with its stderr, and a
Stop while a background agent of the worker runs gets no commit nudge. Any
other non-empty role (validator, spec-check, planner, replanner, reviewer,
verifier) judges rather than builds, and the hook exits silently for it, on
Stop and PostToolUse alike.

The hook never writes a diary header. Pure script, no LLM call, NEVER pushes.

A Claude Code `Stop` more than 15 minutes after the user's last typed prompt, with a
pending or in-progress task in `~/.claude/tasks/<session_id>/` (or the
`CLAUDE_CODE_TASK_LIST_ID` list), also blocks:
the reason names the away time and the open tasks and asks to continue them per
`/fin`, or say once what only the user can provide. It fires once per
typed prompt, with `stop_hook_active` set too. `prompt_nudge.py` records the
prompt time.

### memory_nudge.py (SessionStart compact + UserPromptSubmit)

Requests `/learn`'s memory pass against the recorded session transcript after
compaction, and once per session at a prompt: the fourth, or an earlier one at
least 30 minutes after the session's first. Every `UserPromptSubmit`
event counts as a prompt, a message queued mid-turn and a background
subagent's report included. The request asks for the pass before that turn's
work and for the turn to end on the answer to the user. The request covers
qualifying durable memory only. It does not authorize skill or lint edits or
prove that learn ran. Codex wires it on `UserPromptSubmit` and on `SessionStart`
with matcher `^compact$`. agy runs it on invocation zero of each top-level
turn (the adapter's prompt path) and never for a subagent: agy has no compaction
event. Pi's `session_compact` also runs the `SessionStart` hooks that match `compact`.
Delivery, timing and state: [memory nudge flow](flows.md#memory_nudgepy-sessionstart-compact--userpromptsubmit).

## Tests

`make test` (from hooks/; `make test-all` is verbose) runs the Makefile's `TEST_FILES` through
`uvx --with pyyaml pytest`, else the first `pytest` on PATH, which then needs PyYAML. The tests
build `../kvs` first, so they need Go. Wiring and command checks: [hook architecture](ARCHITECTURE.md);
each hook's input, output and state: [hook flows](flows.md).
