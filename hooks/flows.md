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

`kvs.py` — `Store`, `get` and `set` on the [kvs](../kvs/) CLI for the project
of a `cwd` and one session; `set` always carries an expiry and takes a
compare-and-set condition. It runs `kvs` from `PATH`, else
`~/.local/bin/kvs`, with `-s` when the hook payload names a session; without
one kvs takes its own default, `$CLAUDE_CODE_SESSION_ID`. Each call has one
second (`TIMEOUT_S`). The first call kvs does not answer — no binary, a
timeout, an error exit — sets the store's `failed`, and every later call
returns `None` at once: a stuck kvs costs a hook one timeout, a read then
finds no key and `set` answers `None`, apart from the `False` of a condition
that did not hold. `stop.py` imports it.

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

## Grant flow (PermissionRequest + PostToolUse)

`answer_request` handles `PermissionRequest` and `add_grant` handles
`PostToolUse` in `pretool_nudge.py`:

1. A prompt is due for a Bash call: a settings `ask` rule or this hook's own ask raised it.
2. `call_grant` names the class of the call. The whole text must match one of these forms, each
   after at most `cd <dir> &&` and `timeout <n>`, and before at most `2>&1` and `| tail -<n>` or
   `| head -<n>`. The values are literal: no `$`, backtick, brace or `<`.

   | Form | Class |
   |---|---|
   | `rip -g`, `rig p -g` or `rig push -g` with `<src>:refs/heads/<head>` refspecs only | `LAND` when one head is `master` or `main`, else `PR` |
   | `gh api -X PUT repos/<repo>/pulls/<n>/merge` | `LAND` when the base is `master` or `main`, else `PR`; none when the one `gh` read of it fails or takes over `READ_TIMEOUT_S` |
   | `gh api -X PUT repos/<repo>/pulls/<n>/merge-async` | `LAND` always, without reading the base (merges every open PR below it down to the default head) |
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

The settings `ask` rules stay the gate, and a grant only answers a prompt they raise: a command
no rule asks about, such as a force push to a dated head, runs as before. After a failed hook,
without kvs, and for every other command, an approving review, `git push`, `rip <branch>` (it
pushes all tags), `gh pr merge` and GraphQL included, a due prompt shows. The grant is no security
boundary: hook, store and agent are one Unix user, and the block on `kvs … set|incr … grant-`
stops the plain spelling only. Only Claude Code sends
`PermissionRequest`; Codex, agy and pi ask as before. A default head named other than `master` or
`main` counts as PR work, and no settings rule guards it. A call that fails sends no PostToolUse,
so it starts no grant; behind `| tail` a refused push does not fail.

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

**Input:** original hook payload; env `CLAUDE_CODE_SESSION_ID`; state in
[kvs](../kvs/), the session's `stop-calls` counter.
**Output:** `pretool_nudge.py`'s Markdown note or grant line when it has one, else
`stop.py`'s advisory `hookSpecificOutput` on the first tool call of each 10
minutes and on every 100th, otherwise silent. Always exits 0 — never blocks
a tool call.

**Flow:**
1. A payload naming a `.md` file goes through `pretool_nudge.py` first; a note
   from it is the call's whole output, since two JSON documents on stdout
   parse as none.
2. Outside a git repo, stop.
3. `kvs incr stop-calls -t 600`, under `timeout 1`: one atomic count per call.
   kvs scopes it to the project and to the session in
   `CLAUDE_CODE_SESSION_ID`, which Claude Code sets for its hooks and
   `codex_hook.py`, `agy_hook.py` and `pi-claude-hooks` set for the hooks they
   run. The key lives 600 s from its first count, so the first call after it
   expires reads 1. A kvs that is missing, slow or failing, or a system
   without `timeout`, ends the script here: no periodic check.
4. On a count of 1 or a multiple of 100, pipe the original payload to
   `stop.py`, which reads the `PostToolUse` event from it, so the diary
   nudge also shows mid-session as advisory context. Of calls running at once
   one gets each count, so one reaches `stop.py`.

A payload whose top-level `agent_id` is set is a subagent's call: the script
exits before the count, so the parent's next call keeps the slot. Only a
payload that contains the text `agent_id` pays the Python start-up for that
check.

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

**Input:** JSON with `cwd`, `session_id`, `stop_hook_active`, `agent_id`,
`background_tasks` and hook event identity
(`hook_event`/`hook_event_name`/`hookEventName`, read via `lib/state.py`);
env `SHIP_ROLE`, `CLAUDE_EVAL`.
**Output:** `{"decision": "block", "reason": "..."}` on real Stop,
advisory `hookSpecificOutput.additionalContext` on PostToolUse, or silent.

**Flow:**
1. With `CLAUDE_EVAL` set, or `SHIP_ROLE` set and not starting with
   `worker`, exit silently before any git call and before the event split,
   so PostToolUse is silent too. The `ship` CLI sets `SHIP_ROLE` per
   `claude` child (`validator`, `spec-check`, `planner`, `replanner`,
   `reviewer`, `verifier`, `worker-<id>`); only workers build and commit.
2. With `stop_hook_active` set, skip the nudges — this prevents recursion.
   The away block (step 8) still applies. With
   `agent_id` set the hook runs inside a subagent and exits silently: its
   parent session owns the commit and the diary. Claude Code sets `agent_id`
   on a subagent's tool events, and `agy_hook.py` sets it for a conversation
   whose `rootConversationId` is another one. Codex's tool events of a
   subagent carry the parent's `session_id` and the subagent's `agent_id`.
3. `PostToolUse` reaches the hook through `post_tool_nudge.sh`, which decides
   how often. It counts no call whose payload names an `agent_id`, so a
   subagent never spends its parent's periodic check.
4. Outside a repo, stop. Each nudge below carries a state, the fact it
   reports (**State**, below).
   For a `worker` role only, check `git status --porcelain -uno`; if dirty, the commit nudge shows the
   stat of `git diff --stat HEAD`, staged changes included, and its state is
   the checkout's top directory, the status, the staged patch and the
   unstaged patch, so any other edit, a restaged file or the same edit in
   another worktree is a new state. Git output that is not UTF-8, `color.ui`,
   `diff.relative`, an external diff driver and a textconv filter change
   nothing; a failed `git diff` is the nudge instead, like a failed status. A failed `git status` inside a repo is the
   nudge instead, its stderr the state — an unreadable tree is reported,
   never read as clean. The tree is not checked while the payload's
   `background_tasks` lists a `subagent`, `workflow` or `teammate`: Claude
   Code's Stop names the session's work still in flight there, the dirt is
   that agent's, and its result starts a new turn whose Stop checks the tree.
   A background `shell` defers nothing.
5. Resolve the diary file (`main_tree`, `diary_file`, below) and check for
   today's `YYYYMMDD.md` (UTC). Missing or >1h stale → a diary nudge whose
   state is the missing file's path or the entry's write time. The directory
   need not exist; a repo without one is nudged to start it.
6. `rollups_due` checks the last completed ISO week and last calendar month;
   its lines are one nudge, and its state is the lines. A missing week with daily
   entries receives `/compact-memories diary week <YYYY-WNN>`.
   The month owns weeks whose Monday falls in that month, including all seven
   days of each week. Missing completed weeks with daily entries receive exact
   period nudges in chronological order. The missing month receives
   `/compact-memories diary month <YYYY-MM>` only after its final assigned week
   ends at UTC midnight, every assigned week with daily entries has a summary,
   and at least one weekly summary exists. Existing rollups are skipped;
   the hook does not scan historical periods or refresh existing files.
7. Real Stop claims each nudge and blocks with the ones it won. Periodic
   PostToolUse emits, as advisory context, the nudges whose state no Stop of
   the session has reported, and writes nothing: a Stop still blocks on what
   an advisory mentioned.
8. On a Claude Code `Stop` only (no `harness` in the payload, no
   `PI_CLAUDE_HOOKS` in the environment), read `away-{session_id}` (`<prompt time> <blocks>`,
   written by `prompt_nudge.py`). With a prompt at least `AWAY_AFTER` (900 s)
   old, fewer than `AWAY_BLOCKS` (1) blocks and a `pending` or `in_progress`
   task in `~/.claude/tasks/<session_id>/*.json` (the directory
   `CLAUDE_CODE_TASK_LIST_ID` names, when set; a file that is not a JSON
   object is skipped), store the new count and add
   the away message, with the minutes away and each open task's `subject`, to
   the reason. A count that cannot be stored blocks nothing. The cap counts
   these blocks only, never tool calls. Without a recorded prompt or an open
   task the step is silent.
Pure script, no LLM call. NEVER pushes. The hook reports a missing or stale
diary; it never writes a diary header.

**State:** keys in [kvs](../kvs/) through `lib/kvs.py`, under the project of
`cwd` (the main tree, so every worktree of a repo shares them).

| Key | Scope | Value and expiry |
|---|---|---|
| `stop-commit`, `stop-diary`, `stop-rollup` | session | `1` while the nudge fired within `NUDGE_INTERVAL` |
| `<key>-seen` | session | SHA-256 of the state last reported; one day (`RECORD_TTL`) |
| `stop-calls` | session | `post_tool_nudge.sh`'s tool-call count; 600 s from its first count |

Only a Stop claims. A claim (`claim`) succeeds when the state differs from
`<key>-seen` and `kvs set <key> 1 -t 600 -i ''` writes. So a nudge whose facts did not change
is not repeated — a tree the session cannot commit, an entry it chose not to
write — until the day's memory of it expires; a changed one waits out the
interval; and of several hooks running at once exactly one gets the nudge,
since the write lands only on an absent key.

The session is the payload's `session_id`: Claude Code's and pi's own,
Codex's through `codex_hook.py`, agy's `conversationId` through
`agy_hook.py`. A session's nudge therefore neither silences nor re-fires
another session's in the same repo. A payload without one leaves the session
to kvs, which reads `CLAUDE_CODE_SESSION_ID`; a Codex or agy event without an
id gets its adapter's `codex` or `agy`, one shared session per project.
`kvs sessions` in the repo lists the sessions holding keys,
`kvs -s <session_id> ls stop-` their state.

With `kvs` missing or failing nothing is remembered: every Stop that has a
nudge emits it, and the periodic `PostToolUse` check never runs. A hook run
in which any kvs call failed, a single write included, ends its message with
a line naming kvs. When the throttle write succeeds and the state write after
it fails, the throttle still holds the nudge back for `NUDGE_INTERVAL`. The
periodic check passes `-s` from `CLAUDE_CODE_SESSION_ID` itself, so a kvs
older than that variable still counts per session, and it runs nothing when
kvs answers anything but a count or outlives its one second plus a one-second
kill grace.

**Limits:** the hook cannot tell whose edits dirty a tree that several
sessions share (BUGS.md STOP-COMMIT-NUDGE-BLAMES-OTHER-WRITERS), and it does
not know that a commit fails, for a broken signing key say: it reports that
tree once and again when it changes. A `PostToolUse` payload has no
`background_tasks`, so the periodic context can name a tree a background
agent is still editing; it is context only, and the Stop after that agent's
result still carries the block.

**Not this hook:** Claude Code's `/goal` is a Stop hook of its own, a prompt a
small model judges against the transcript after every turn. Its feedback also
opens `Stop hook feedback:`, followed by `[<the goal condition>]: <the
verdict's reason>`, and a turn's `stop_hook_summary` lists it with the
condition as its command. Nothing here sees, throttles or silences it: while
the condition reads as unmet it blocks every Stop, until Claude Code ends the
turn after 8 blocks in a row without a tool call
(`CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`), with the goal still set. `/goal clear`
removes it; a condition with a bound (`or stop after 20 turns`) ends on its
own. [Session goals](https://code.claude.com/docs/en/goal).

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
