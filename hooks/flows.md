# Hook flows

Input, output and state for the shared hook scripts.
[Hook wiring and command checks](ARCHITECTURE.md).

## lib/ (shared modules, not hooks)

`state.py` — per-session throttle stamp paths, the state root, and
`hook_event(data)`, which reads the event key across all three spellings.

`local.py`, `memory_nudge.py`, `prompt_nudge.py`, `pretool_nudge.py`,
`reclaude.py`, `caveman.py`, `stop.py` and `agy_hook.py` import it as
`lib.state`, resolved from the hook script's own directory (`sys.path[0]`), so
an install that omits the directory tracebacks on every prompt, tool call and
stop.

## codex_hook.py (Codex adapter)

**Input:** Codex hook JSON, which may use Codex field names; env `KRONAEL_CODEX_HOOK_DEBUG` forwards the target's stderr.
**Output:** delegated hook stdout.

**Flow:**
1. Normalize payload fields to the Claude hook shape:
   `cwd`, `session_id`, `hook_event`, `prompt`, `tool_name`, `tool_input`.
2. Dispatch to one installed target hook under `~/.claude/hooks/`.
3. Translate Claude output for Codex: strip Claude-only `ok`, promote
   `systemMessage` to `hookSpecificOutput.additionalContext` for prompt/tool
   hooks, and rewrite Kronael nudge refs from `/skill` to `@skill`.
4. For Codex `PreCompact`, suppress context-only `systemMessage` output because
   Codex only accepts block decisions for that event; forward
   `decision:block` if a hook emits one.
5. Forward Stop `decision:block` output after the same nudge-ref rewrite, so
   diary nudges work in both runtimes.

This keeps the business logic in one hook implementation while allowing Codex
and Claude to use different lifecycle wiring.

## prompt_nudge.py (UserPromptSubmit + SubagentStart)

**State:** on a typed prompt, `away-{session_id}` in `~/.claude/state` takes
`<now> 0` for [stop.py](#stoppy-stop). Task notifications, messages from
other agents or sessions and automatic session summaries leave it alone.
Both hooks lock the stamp for the full reset or count update.

**Input:** JSON with `prompt` field; on `SubagentStart`, `agent_type` and the
parent's `session_id` instead.
**Output:** `{"hookSpecificOutput": {"hookEventName": "<event>",
"additionalContext": "..."}}` or silent exit. `additionalContext` reaches the
model; `systemMessage` reaches only the user.

**Flow:**
0. On `SubagentStart`, emit `SUBAGENT_NUDGE` (run `/solve` on the brief) and
   stop; silent for `HARNESS_AGENTS`. The parent's first-prompt stamp is not
   touched.
1. Skip meta prompts (hook/agent debugging) to avoid self-interference;
   they get only `CAVEMAN_NUDGE`.
2. On the first non-empty prompt of a session, prepend `SOLVE_NUDGE` (run
   `/solve` to triage before acting), unless the prompt already invokes
   `/solve`. On a later prompt, prepend `IDLE_NUDGE` when `IDLE_MINUTES` have
   passed since the previous prompt and `is_routed` is false — no keyword
   route, no `commit`, no slash command, not a resumed session's summary.
   Every later prompt restamps the gap, routed or not. Other continuations
   stay silent.
3. Preserve a leading workflow command. Route explicit dispatch and opinion
   requests to `/dispatch`, retaining the original override text.
4. Route explicit model requests to `/dispatch`, and provider requests to
   `/codex`, `/claude` or `/agy`. Bare model-like
   words and paths do not select a model; the hook never chooses effort.
5. Tokenise prompt and exact-match words against `SKILL_KEYWORDS` — skill
   names and words that mean one skill only, never a plain verb. A trailing
   `s` singular/plural alias is allowed; edit-distance matching is not.
6. Emit the first exact route as `info: Invoke /<skill>.`.
7. Append `CAVEMAN_NUDGE` to every prompt while `~/.claude/settings.json`
   selects the caveman style, or under Codex or agy when the style file exists.
   It names the `caveman` skill and tells the model to load it when its rules
   are not in context; the rules stay in the skill. On a screen other than
   `terminal` it also names the screen and its ceiling. A prompt with no nudge,
   no route and another style gets no output.

**State:** the session-keyed stamp `solve-nudge-{session_id}` in
`~/.claude/state` (`lib/state.py`): its presence marks that a session's first
prompt has been seen, its mtime is the previous prompt's time. An unwritable
state dir falls back to silence, never a per-prompt nudge.

**Routes:** `SKILL_KEYWORDS` dict in the source.
Codex sees matched Kronael routes as `@skill` instead of `/skill`.

## gh_text_lint.py (library + CLI)

**Input:** a text kind (`pr`, `issue`, `comment`) and the text, or a shell
command plus its `cwd`.
**Output:** `lint` returns `Problem(line, text)` records; `command_reason`
returns the block reason for a posting command, or None; the CLI prints
`<file>:<line>: <problem>` lines and exits 1, or `ok: <kind> <chars> chars`.

The rules are WISDOM § Git and the posting skill's shape rules, kept
to what a program can check. `mark_heredocs` replaces each heredoc's content
with a marker. The shell scan inspects executable command substitutions in
unquoted heredocs, including tab-stripping heredocs. Quoted or escaped
delimiters suppress expansion. Escaped substitution markers and plain command
prose remain literal. The scan also recognizes executable brace groups and
respects shell escapes and quoted command text. Backslash-newline
continuations are joined, and `find_posts` locates visible gh
invocations that post. Each one is checked over its own slice of the
command with the `cd` calls before it applied to `cwd`. `read_bodies` finds
the text a slice posts in `--input` JSON (file or heredoc), `--body-file`,
`-F <file>`, `-F body=@<file>`, a heredoc, or the inline `--body` (literal or
`$(cat <path>)`); a `$VAR` path, stdin, a missing or undecodable file,
unparsable JSON or a command substitution is an OSError the gate reports, and
any other exception becomes the block reason. `github_action` recognises review
submissions, approvals and merges in CLI, REST and GraphQL forms; ambiguous
relevant input is refused. GraphQL inspection is bounded: block-string bodies
and unresolved body values are refused. `command_action` checks each visible
invocation, including command substitutions. Imported by `pretool_nudge.py`;
run by hand from `pr-draft` (with `--draft` and `--title`), `gh-issue` and
`gh-comment`.

## caveman.py (PreToolUse on SendUserMessage)

**Input:** JSON with `tool_name`, `tool_input.message` and `session_id`;
`~/.claude/settings.json` `outputStyle`.
**Output:** `hookSpecificOutput.permissionDecision` `deny`,
`hookSpecificOutput.updatedInput` with the key line removed from `message`, or
silent. The deny reason names the first measured size over its cap, with the
cap and a one-time key. The size is a word count, a non-empty line count or
the column width of a table.

`SendUserMessage` is the brief-mode reply tool: with `CLAUDE_CODE_BRIEF` `1`
in the settings `env`, its `message` is the only text the user reads. A
PreToolUse denial stops the call before delivery, and the model writes the
shorter message itself. A Stop hook sees a reply after the terminal shows it,
so a block there adds a second copy. A `MessageDisplay` hook can replace the
lines on screen, but the model does not learn which lines the user read.
`fault(message, lift, cap)` names the first size over its cap, the word count
before the line count before the table width; the deny reason quotes it.

`SCREENS` maps each screen to the word and line ceiling of
`../skills/caveman/SKILL.md` § Budget; `screen()` reads `CAVEMAN_SCREEN` and
takes `DEFAULT_SCREEN` (`terminal`) for an unset or unknown name. `LIFT` is the
factor of its Override rule.
`test_cap_matches_the_skill` in `test_caveman.py` asserts that the skill
states each screen's ceiling, `LIFT`, the rule
that a second ask removes the budget, and the resend line `override with
<key>` that `OVERRIDE` builds, and that the agent may resend a reply
somewhat over the ceiling under the key. `SLACK` adds 20% to the cap for the
agent's own word miscount; the line cap has none.
`caveman_selected(home)`, whether `~/.claude/settings.json` selects the
caveman output style, lives here too; `prompt_nudge.py` imports it.

**Flow:**
1. Silent for any other tool, a missing `message`, an `outputStyle` other
   than `caveman`, or an unusable state directory.
2. Read the key and its lift in the per-session stamp
   `caveman-key-{session_id}` in `~/.claude/state` (`lib/state.py`) and remove
   the stamp, so a key covers one call. When the first line of `message` is
   `override with <key>` with that key, the call's answer is `updatedInput`, its
   input with that line, any key line of an earlier denial under it and the
   blank lines after them removed from `message`, and the key's lift
   multiplies the cap.
3. Drop fenced code and link targets, then count words and non-empty lines
   and measure each pipe
   table by its drawn width, the widest cell of each column plus borders. At
   or under the cap and `COLUMNS` (80), or under a key with no ceiling: pass.
   A key lifts the cap and also the table width.
4. Over the cap or `COLUMNS`: write a new key (`secrets.token_hex(4)`) and its lift to the
   stamp and deny. The first key lifts the cap `LIFT` times; a message over
   that under the first key gets a second key with no ceiling. The reason is
   one line, `Too long: <size>, limit <cap>. Cut it, or resend with this first
   line: override with <key>`: the measured size, the cap, and the key line
   the caveman Override rule allows.
   A key that cannot be stored means no denial.

The hook cannot tell the fact, action and explanation tiers apart, so it holds
only the ceiling; the other tiers stay with the skill. It measures one call:
it cannot see that several calls belong to one reply. Outside brief mode no
hook measures a reply. Codex does not wire it:
`SendUserMessage` and `outputStyle` belong to Claude Code. Codex's
[hook events](https://learn.chatgpt.com/docs/hooks) offer no hook that runs
before a reply is shown; `Stop` requests continuation after a reply. The
`caveman` skill, named by `codex/AGENTS.md` and the prompt reminder, supplies
Codex's reply budget.

## post_tool_nudge.sh (PostToolUse)

**Input:** original hook payload; state in the current repo's git dir
(`post_tool_nudge`, ts + count).
**Output:** `pretool_nudge.py`'s Markdown note when it has one, else
`stop.py`'s advisory `hookSpecificOutput` every 100 tool calls or 10 minutes,
otherwise silent. Always exits 0 — never blocks a tool call.

**Flow:**
1. A payload naming a `.md` file goes through `pretool_nudge.py` first; a note
   from it is the call's whole output, since two JSON documents on stdout
   parse as none.
2. Increment the call counter.
3. At 100 calls or 600 s, reset state and pipe the original payload to
   `stop.py`, which reads the `PostToolUse` event from it, so the diary
   nudge also fires mid-session as advisory context.

## local.py (UserPromptSubmit + PreCompact)

**Input:** JSON with `prompt`, `session_id`, `cwd`, and hook event identity
(`hook_event`/`hook_event_name`/`hookEventName`, read via `lib/state.py`).
**Output:** on UserPromptSubmit `{"hookSpecificOutput": {"hookEventName":
"UserPromptSubmit", "additionalContext": "<content>"}}`; on PreCompact
`{"ok": true, "systemMessage": "<content>"}`; or silent.
Codex runs this through `codex_hook.py`; PreCompact context output is
suppressed there to avoid invalid Codex hook JSON.

**Flow:**
1. First prompt per session (tracked via the `local-{sid}` stamp in `~/.claude/state`)
   or `PreCompact` event → inject `~/.claude/LOCAL.md` and `$cwd/LOCAL.md`
   contents; on `PreCompact` the output is a `systemMessage`, which Claude
   discards (BUGS.md HOOKS-PRECOMPACT-HAS-NO-CONTEXT-CHANNEL). Every later
   prompt is silent.

## reclaude.py (PreCompact)

**Input:** JSON with hook event identity
(`hook_event`/`hook_event_name`/`hookEventName`, read via `lib/state.py`).
**Output:** `{"ok": true, "systemMessage": "<RECLAUDE.md>"}` or silent.
Codex runs this through `codex_hook.py`; PreCompact context output is
suppressed there to avoid invalid Codex hook JSON.

**Flow:**
1. Reads `~/.claude/RECLAUDE.md`; silent exit if missing.
2. On `PreCompact`, prints the content with an appended preservation note
   as a `systemMessage`, which Claude discards (BUGS.md
   HOOKS-PRECOMPACT-HAS-NO-CONTEXT-CHANNEL).

The script also has a continue/recap-keyword trigger path, but the
recommended wiring runs it on `PreCompact` only — the keyword path is
unwired.

## stop.py (Stop)

**Input:** JSON with `cwd`, `session_id`, `stop_hook_active` and hook event
identity (`hook_event`/`hook_event_name`/`hookEventName`, read via
`lib/state.py`); env `SHIP_ROLE`, `CLAUDE_EVAL`.
**Output:** `{"decision": "block", "reason": "..."}` on real Stop,
advisory `hookSpecificOutput.additionalContext` on PostToolUse, or silent.

**Flow:**
1. With `CLAUDE_EVAL` set, or `SHIP_ROLE` set and not starting with
   `worker`, exit silently before any git call and before the event split,
   so PostToolUse is silent too. The `ship` CLI sets `SHIP_ROLE` per
   `claude` child (`validator`, `spec-check`, `planner`, `replanner`,
   `reviewer`, `verifier`, `worker-<id>`); only workers build and commit.
2. With `stop_hook_active` set, skip the commit and diary nudges — this
   prevents recursion. The away block (step 6) still applies.
3. For a `worker` role only, check `git status --porcelain -uno`; if dirty and the stamp is missing or
   at least `NUDGE_INTERVAL` (600 s) old, append a commit nudge with
   `git diff --stat` and re-stamp. A failed `git status` inside a repo
   appends its stderr instead, unthrottled — an unreadable tree is reported,
   never read as clean.
4. Resolve the diary file (`main_tree`, `diary_file`, below) and check for
   today's `YYYYMMDD.md` (UTC). Missing or >1h stale → append a diary nudge
   when the `claude-diary-nudge` stamp is missing or at least `NUDGE_INTERVAL`
   old, and re-stamp. The directory need not exist; a repo without one is
   nudged to start it. The same stamp covers `rollups_due`, which checks the
   last completed ISO week and last calendar month. A missing week with daily
   entries receives `/compact-memories diary week <YYYY-WNN>`.
   The month owns weeks whose Monday falls in that month, including all seven
   days of each week. Missing completed weeks with daily entries receive exact
   period nudges in chronological order. The missing month receives
   `/compact-memories diary month <YYYY-MM>` only after its final assigned week
   ends at UTC midnight, every assigned week with daily entries has a summary,
   and at least one weekly summary exists. Existing rollups are skipped;
   the hook does not scan historical periods or refresh existing files.
5. Real Stop blocks with the combined message and stops there. Periodic
   PostToolUse emits the same message as advisory context only.
6. On `Stop` only, read `away-{session_id}` (`<prompt time> <blocks>`,
   written by `prompt_nudge.py`). With a prompt at least `AWAY_AFTER` (900 s)
   old, fewer than `AWAY_BLOCKS` (1) blocks and a `pending` or `in_progress`
   task in `~/.claude/tasks/<session_id>/*.json`, store the new count and add
   the away message, with the minutes away and each open task's `subject`, to
   the reason. A count that cannot be stored blocks nothing. The cap counts
   these blocks only, never tool calls. Without a recorded prompt or an open
   task the step is silent.
Pure script, no LLM call. NEVER pushes. The hook reports a missing or stale
diary; it never writes a diary header. State:
`<git-dir>/claude-commit-nudge` and `<git-dir>/claude-diary-nudge` (one
throttle stamp per nudge).

**Diary file:** `~/.claude/projects/<slug>/diary/YYYYMMDD.md`, never inside
the repo. `<slug>` is the first entry of `git worktree list --porcelain`
(the main tree) with every non-alphanumeric character replaced by `-`, so
every worktree of a repo reads the same file. Git lists the git dir, not the
checkout, for a submodule or a `--separate-git-dir` repo; the slug follows
that path, and `../skills/diary/SKILL.md` § Where it lives names the same
tree. Change both together. Outside a repo the hook checks nothing.

## memory_nudge.py (SessionStart compact + UserPromptSubmit)

**Input:** JSON with `session_id`, `source`, and hook event identity
(`hook_event`/`hook_event_name`/`hookEventName`, read via `lib/state.py`).
The recommended `SessionStart` matcher is `compact`.
**Output:** `hookSpecificOutput.additionalContext`, with `hookEventName`
set to `SessionStart` or `UserPromptSubmit`. Silent, with no state written,
on any other event or on `SessionStart` with another source.

The prompt requests `/learn`'s memory pass against the recorded session
transcript, run first, before the work the turn asks for. It requests the
shared evidence check, qualifying durable memory, and a report of what
qualified or that nothing qualified, then the requested work, and that the
turn end on the answer to the user. It does not invoke the skill or lint
pass. Emitting the request does not prove that the model runs learn or saves
memory. The count covers every `UserPromptSubmit` event: Claude Code also
fires it for a message queued mid-turn and for events nobody typed, such as a
background subagent's report, a session-scoped scheduled task or a message from
another session
([UserPromptSubmit](https://code.claude.com/docs/en/hooks#userpromptsubmit)
lists them), so the count can reach 4 before the user has typed four prompts,
and the request can land while workers still run. The request arrives with a
prompt, so it cannot follow a session's last turn: a session that ends before
its fourth prompt and before a prompt 30 minutes in, and never compacts, gets
no request.

`SessionStart` supplies context after compaction. Claude discards
`PreCompact.systemMessage`, so the memory nudge uses the supported
`additionalContext` field. Event contracts:
[SessionStart](https://code.claude.com/docs/en/hooks#sessionstart),
[PreCompact](https://code.claude.com/docs/en/hooks#precompact).

**Flow:**
1. On `SessionStart` with `source: compact`, emit after each manual or auto
   compaction. This text first asks for `/recall-memories` on the session's own
   transcript (`recall.py digest <session_id>`) to restore the in-progress
   plan and its step statuses and the details the summary dropped, then for
   the memory pass. Write the session's `done` marker to suppress later prompt
   nudges. An existing marker does not suppress another compact event.
2. On `UserPromptSubmit`: silent if the `done` marker exists. Otherwise read
   the `start` file (`started_ts count`); the first prompt just records
   `now 1` and stays silent. Each later prompt increments the count. Emit when
   either 30 minutes pass since the first prompt (`SESSION_THRESHOLD`) or the
   count reaches 4 (`PROMPT_COUNT_THRESHOLD`), the session's fourth
   `UserPromptSubmit` event. Mark `done` to keep this path once per session.

**State:** `memory-nudge-{start,done}-{session_id}` in `~/.claude/state`
(`lib/state.py`), keyed by session rather than `cwd`. The marker records
emission, not delivery or completion of learn: a prompt that another hook
blocks, or that the user interrupts during the check, takes the request with
it. Pure script, no LLM call. Never blocks or pushes.

The Codex adapter has a `memory_nudge` target, and `codex-hooks.json` wires it
on `UserPromptSubmit` and on `SessionStart` with matcher `^compact$`; the adapter
rewrites `/learn` and `/recall-memories` to `@learn` and `@recall-memories`.
The agy adapter runs it on a top-level conversation's invocation zero, after
`local.py` and `prompt_nudge.py`, so only the prompt path exists there: agy has
no compaction event, and a subagent's invocation zero does not run it.

## Error Handling

`pretool_nudge.py` runs `main()` in `run()`: an unexpected exception prints one
stderr line and exits 1, which Claude Code shows as a non-blocking error and the
agy adapter turns into a deny. The
other Python hooks catch `json.JSONDecodeError`, `EOFError` and `ValueError` on
the payload and exit 0. `stop.py` lets an OS error escape: a `cwd` that does
not exist raises `FileNotFoundError` from its first `git` call and exits 1,
which Claude Code shows and does not treat as blocking. `post_tool_nudge.sh`
always exits 0, and a rumdl run that fails or times out becomes a context
note rather than an exit code.

## Native tool approval

Native tool approval is separate from hook output. Submit an authorized command
through the native execution tool within the active session restrictions. Use
its approval request when supported and permitted; do not add a chat gate or
change permission settings. `approval_policy=never` prevents approval requests,
not all normal command execution. A missing dialog alone does not establish a
refusal. Report the actual tool result; success does not prove a fresh human
approval. A hook or tool denial remains binding. In Codex, `PermissionRequest`
handles a request that already exists; it cannot create one from `PreToolUse`.
See the [Codex hook contract](https://learn.chatgpt.com/docs/hooks#pretooluse).

## Extension Points

**Add a new keyword route** — edit `SKILL_KEYWORDS` in `prompt_nudge.py`.

**Add a new stop nudge** — append to the `parts` list in `stop.py`. Keep
checks cheap (no network, no LLM) and guard with a path/directory probe
so the hook stays silent in projects that don't use the feature.

**Add a new injected file** — model it on `local.py`'s first-prompt branch
and `memory_nudge.py`'s `SessionStart compact` branch.
