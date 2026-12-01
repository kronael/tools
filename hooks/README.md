# Kronael Hooks

Lifecycle hooks: keyword routing, language-skill nudges, LOCAL.md injection,
unsafe-command blocks, a GitHub text gate, a message length check for brief
mode, Markdown formatting, commit/diary stop checks and a session memory nudge.
Scripts install to `~/.claude/hooks/`.

Claude wiring (events, matchers, timeouts) is `../settings-recommended.json`;
its `hooks` block is merged into `~/.claude/settings.json` by the install
step. Codex wiring is `../codex-hooks.json`; it installs to
`~/.codex/hooks.json` and calls `codex_hook.py` before delegating to the same
hook scripts.

Codex 0.163 fires `UserPromptSubmit` and `SubagentStart` the way Claude Code does,
so `prompt_nudge.py` serves both harnesses and a Codex worker, native or
`codex exec`, receives the `/solve` nudge. A new or changed command hook in
`hooks.json` runs only after the owner trusts it in `/hooks`; until then Codex
skips it without a message.

`statusline.py` is the status-line command `settings-recommended.json` sets:
model, context use, and the 5-hour and weekly limits in whole percent.

`skill_frontmatter_lint.py` also lives in `hooks/` and runs on demand, not from
a lifecycle event: from `make skills-frontmatter` and pre-commit. The spec
linter is the standalone [speclint](../speclint/) command. Its README owns
installation and consumer pre-commit integration; the lifecycle is in
`../skills/specs/format.md` § Before commit.

## The hooks

### prompt_nudge.py (UserPromptSubmit + SubagentStart)

Exact-matches prompt keywords and emits `hookSpecificOutput.additionalContext`
telling Claude to invoke the matching skill. That field is the one
UserPromptSubmit output the model reads; `systemMessage` renders in the
transcript for the user and never reaches the model. Routes are `SKILL_KEYWORDS` in
the source. A leading workflow command keeps its workflow. Explicit dispatch
and model requests and `second opinion` reach `/dispatch`. Provider
requests reach `/codex` or `/claude`. Both harnesses use
the same routes. Codex translates installed skill names to `@name`; it never
replaces a requested fresh worker with the current session. The original prompt
retains model and effort overrides for the selected skill. The word `learn`
has no keyword route. `memory_nudge.py` requests its memory pass; the model
must invoke the skill.

While `~/.claude/settings.json` selects the caveman style, every prompt also
gets one line, `CAVEMAN_NUDGE`: reply by the `caveman` skill, and load the
skill when its rules are not in context. The line holds no rule; the skill
does. Under Claude Code, a second line names the faults of the previous reply
(over the word or character cap, a table wider than 80 columns) with their
fixes. It runs before the reply, so nothing is sent twice. Codex gets the same
line while the bridged style file exists, independent of Claude's selected
style. A project's own `outputStyle` setting is not read.

It also nudges `/solve` at the three points where a new task starts that a
hook can see. The first non-empty prompt of a session (triage + diary/memory
load before acting); a prompt that already invokes `/solve` suppresses it. A
prompt after `IDLE_MINUTES` (30) without one, unless it is already routed — a
keyword route, `commit`, a slash command, or the summary a resumed session
opens with: measured over twelve sessions, a prompt after that pause was a new
task twice as often as a continuation, while no opener word or length
separates the two, so there is deliberately no per-prompt nudge. Both read the
session-keyed stamp `solve-nudge-{session_id}` in `~/.claude/state`
(`lib/state.py`): its presence marks the first prompt, its mtime the previous
one. And `SubagentStart`, where the brief is a new task by construction: the
nudge lands before the subagent's first prompt, except for the harness's own
agents (`HARNESS_AGENTS`: `Explore`, `Plan`, …), which follow no skill.

Apart from the caveman line, a prompt with no nudge and no route gets no
output: the wisdom file and the output style reach the model without this
hook, and `SKILL_KEYWORDS` holds skill
names and words that mean one skill only, never a plain verb such as `fix` or
`test`. Meta prompts (hook/agent debugging) get only the caveman line, so the hook does not
interfere with its own maintenance.

### pretool_nudge.py (PreToolUse)

Maps the touched file to a language skill by extension/filename
(`EXT_SKILLS` and `skill_for` in the source: `.rs` → `/rs`,
`Dockerfile` → `/ops`, ...) and emits a "follow X conventions" context
nudge, once per session+file; for a code skill (`CODE_SKILLS`) the nudge
adds "Read ~/.claude/skills/software/code.md first." An instruction file —
`SKILL.md`, `CLAUDE.md`, `AGENTS.md`, a `.md` under a `skills/` directory —
maps to `/wisdom`, and a shell command that names one gets that nudge once per
session. It also blocks the
unsafe shell commands `UNSAFE_COMMAND_PATTERNS` in `pretool_nudge.py` names,
and Codex `resume` commands inside Codex. Independent workers, auth checks and
help commands are permitted. A push to `master` or `main`, a PR merge, an
approving review or `gh release create` is NEVER blocked here: the permission
prompt is its gate. The settings `ask` rules prompt for a push whose command
names `refs/heads/master`, `refs/heads/main` or the word ` master`/` main`
(`git push`, `rip`, `rig`); other pushes are allowed. They also cover the CLI
merge, approval and release, and this hook asks for an approving review or
merge in any other `gh` form (REST, GraphQL).

It also refuses a `gh` command that posts GitHub text whose body fails
`gh_text_lint.py`: `gh pr create`/`edit`, `gh issue create`/`edit`, `gh pr
comment`, `gh issue comment`, `gh pr review`, and a `gh api` call on
`pulls/<N>` or `issues/<N>` that carries a body or on `/reviews`, `/comments`
or `/replies`. Each gh invocation in a call is checked, with its `cd` applied
and its backslash-newline continuations joined, and a heredoc's content is
never read as a command. The body comes from
`--body-file`, `-F <file>`, `-F body=@<file>`, `--input` JSON, a heredoc, or
the inline `--body` (literal or `$(cat <path>)`); a path it cannot read (a
shell variable, a missing or undecodable file), stdin, unparsable JSON and a
required body that is absent (`--fill`, `--web`) are refused too, and an
exception inside the lint refuses rather than allows. A review submit — `gh pr
review`, `gh api` on `/reviews/<id>/events`, a `/reviews` POST whose `--input`
JSON or `-f`/`-F` field carries `event`, or the `submitPullRequestReview`
mutation — is refused unless the newest message the user typed contains
`SUBMIT REVIEW`; the hook reads it from the tail of the payload's
`transcript_path`, skipping tool results, hook feedback (`isMeta`), task
notifications (`origin.kind`) and a subagent's thread (`isSidechain`). No
transcript — Codex, a payload without the field — refuses too: the user
submits by hand. Posting the review without `event` stays PENDING and needs
no ask. The lint is WISDOM § Git
made checkable: `🤖 ` before the first word and the robot nowhere else, none
of the harness footer, the `**TL;DR:**` opening paragraph capped at 400 chars
and the PR body at 1,000 in all. Supporting Markdown is allowed; `pr-draft`
owns the judgment about useful context. Comments have a 240-char cap; issues
have a 3,000-char cap. Marketing words and shortened hashes fail. By hand: `python3
~/.claude/hooks/gh_text_lint.py pr|issue|comment <file>`, with `--draft` and
`--title` for a PR; `pr-draft`, `gh-issue` and `gh-comment` run it as their
completion criterion.

Claude wiring includes file tools and `Bash`. Codex wiring includes file tools,
`apply_patch`, and `exec_command`.

On a PostToolUse payload (fed by `post_tool_nudge.sh`) it instead reflows the
Markdown file a `Write`, `Edit` or `MultiEdit` touched: when the file's
repository — the nearest `.git`, a worktree's `.git` file included — has a root
`.rumdl.toml`, it runs the repository's `node_modules/.bin/rumdl`, else `rumdl`
on PATH, as `rumdl fmt` from that root, so the config's `exclude` patterns
apply. Silent when rumdl ran: Claude Code itself tells the agent a hook changed
the file, and an Edit whose `old_string` spans a reflowed line fails instead of
applying to stale text. One line when rumdl is missing, exits non-zero or
times out, and a timed-out run leaves the file as the tool wrote it. A
repository without `.rumdl.toml`, a file outside any repository and a clone
nested in an opted-in tree are never touched; Codex's `apply_patch` is not a
write it formats. `software/code.md` § Layout and formatting owns the rule a
repository adopts.

### caveman.py (PreToolUse)

Holds a brief-mode reply to the caveman ceiling before the user reads it. In
brief mode the user reads only `SendUserMessage` calls; plain assistant text
stays in the detail view. `"CLAUDE_CODE_BRIEF": "1"` in the `env` of
`~/.claude/settings.json` turns brief mode on, and `settings-recommended.json`
sets it. `claude --brief` and `"defaultView": "chat"` work only on an account
that has Claude Code's `tengu_kairos_brief` gate. The hook counts the words and characters of the call's
`message` outside code fences, a link by its text. The ceiling is the hard
ceiling of `../skills/caveman/SKILL.md` § Budget, 50 words, and the hook's
own 400 characters, plus 20% slack for the agent's own miscount. A longer
message is denied with one line, `caveman: 61 words, limit 60. Shorten it. Override
only on the user's ask: first line "override <key>" allows up to 180 words once.`,
and Claude Code does not deliver a
denied message, so the user reads one copy.

Each denial names a random one-time key. A resend whose first line is
`override <key>` passes up to three times the ceiling, and the hook removes
that line from the delivered message. A resend over that is denied with a
second key, which passes at any length: the two steps of
`../skills/caveman/SKILL.md` § Override. A key covers the next
`SendUserMessage` call only: that call spends it, whatever it carries. An `override` line with any other key is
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
Markdown reflow above); a note from it is the call's only output. Then counts
tool calls in the current repo's git dir; every 100 calls or 10 minutes
re-runs `stop.py`'s commit/diary check mid-session using the original hook
payload. Non-blocking, always exits 0.

### codex_hook.py (Codex adapter)

Normalizes Codex hook payloads into the Claude-style fields the existing hooks
expect (`cwd`, `session_id`, `hook_event`, `prompt`, `tool_name`,
`tool_input`) and delegates to the target hook. Codex should call this wrapper;
do not wire Codex directly to the Claude scripts unless their payload contract
is intentionally changed.

The adapter also translates Claude hook output for Codex: it strips Claude-only
`ok`, promotes `systemMessage` into `hookSpecificOutput.additionalContext` for
prompt/tool hooks, and rewrites Kronael nudge references from `/skill` to
`@skill`. Codex `PreCompact` does not accept context injection JSON, so the
adapter suppresses context-only `systemMessage` output for that event and only
forwards explicit `decision: block` responses.

### local.py (UserPromptSubmit + PreCompact)

Injects `~/.claude/LOCAL.md` (and `$cwd/LOCAL.md` if present) on the
first prompt of a session and on pre-compaction; every later prompt is
silent. State: the session-keyed stamp `local-{session_id}` in `~/.claude/state` (`lib/state.py`).

### reclaude.py (PreCompact)

Injects `~/.claude/RECLAUDE.md` before compaction, with a note
instructing the model to preserve the wisdom across the compact.

### stop.py (Stop)

Real `Stop` emits top-level `decision: "block"` if `git status --porcelain
-uno` shows uncommitted changes ("Run /commit"; Codex sees `@commit`) or
today's diary entry is missing or >1h stale ("Run /diary"; Codex sees
`@diary`). Each nudge repeats at most every 10 minutes (`NUDGE_INTERVAL`),
on its own stamp in the git dir, until the tree is committed or today's
entry exists and is under an hour old. When called from
periodic `PostToolUse`, the same checks emit advisory
`hookSpecificOutput.additionalContext` and never block a tool call.

Today's entry is `~/.claude/projects/<slug>/diary/YYYYMMDD.md` (UTC date),
keyed on the repo's main worktree — the first entry of `git worktree list`,
so every linked worktree reads the same file (rule: `../skills/diary/SKILL.md`
§ Where it lives; detail: ARCHITECTURE.md). A diary inside the repo does not
count.

A `git status` that fails inside a repo blocks with its stderr — the tree is
reported as unreadable rather than assumed clean.

Under the [`ship` CLI](../ship/), each
`claude` process it starts carries its role in `SHIP_ROLE`. A worker
(`worker-<id>`) gets both nudges — the commit nudge is what makes it commit.
Any other non-empty role (validator, spec-check, planner, replanner,
reviewer, verifier) judges rather than builds, and the hook exits silently
for it, on Stop and PostToolUse alike.

The hook reports a missing or stale diary entry and never writes a header —
run `/diary` deliberately when a session is worth recording. Pure script, no
LLM call, NEVER pushes.

### memory_nudge.py (SessionStart compact + UserPromptSubmit)

Requests `/learn`'s memory pass against the recorded session transcript after
compaction, and once per session at a prompt: the fourth, or an earlier one at
least 30 minutes after the session's first. Every `UserPromptSubmit`
event counts as a prompt, a message queued mid-turn and a background
subagent's report included. The request asks for the pass before that turn's
work and for the turn to end on the answer to the user. The request covers
qualifying durable memory only. It does not authorize skill or lint edits or
prove that learn ran. Codex does not wire this hook.
Delivery, timing and state: [memory nudge flow](ARCHITECTURE.md#memory_nudgepy-sessionstart-compact--userpromptsubmit).

## Tests

```bash
make test        # from hooks/; make test-all is the verbose run
```

Runs the Makefile's `TEST_FILES` through `uvx --with pyyaml pytest` when
`uvx` is on PATH, since the frontmatter-lint test imports `yaml`; otherwise
through the first `pytest` on PATH (else `~/.local/bin/pytest`), which needs
PyYAML for that file. TEST.md has the manual smoke tests.

See ARCHITECTURE.md for each hook's input, output and flow.
