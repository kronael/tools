# Subtraction pass — the procedure

How to measure a rule for `SKILL.md` § The subtraction test, which owns the
verdict criteria. Run it over one rule before writing or trimming it, and over
the whole bundle after a large consolidation or when the owner says the rules
are too many or not upheld.

## The clean room

A clean room loads nothing of the owner's setup: no CLAUDE.md, no skill of any
kind, no tools, no settings, no memory. Anything less lets the model read or
paraphrase the rules under audit, and the test measures the bundle, not the
model. It answers one question: which rules the blank agent states clearly.

- ALWAYS run every prompt through `clean-room.sh claude-sonnet-5-6
  <prompt-file> medium` in this directory, one fresh room per run: the blank
  agent is the model and effort the skills serve. NEVER measure with an
  `Agent(...)` sub: it is handed `~/.claude/CLAUDE.md` and every applicable
  project `CLAUDE.md` before its first token, and paraphrases the rule back as
  its own.
- NEVER drop a flag from the script's `claude` line: without
  `--disable-slash-commands` the run lists Claude Code's built-in skills, and
  without `--safe-mode` it loads a CLAUDE.md from its working directory.
- ALWAYS export `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY` first — the
  room's fresh `HOME` puts OAuth and the keychain out of reach. Read the
  owner's token into the variable; NEVER print it.
- ALWAYS pass the full model ID. `claude` answers an alias or an unknown name
  from whatever it resolves, and the check then fails on the model.
- ALWAYS trust a run only on its transcript. After every run the script reads
  the transcripts under the room's `CLAUDE_CONFIG_DIR` and exits non-zero
  unless they hold no `skill_listing`, `instructions` (a loaded CLAUDE.md) or
  `nested_memory` attachment, zero `tool_use` blocks, and the pinned model in
  every assistant record; `clean-room.sh check <model-id> <room>` re-runs it.
- ALWAYS also send a probe through the same set-up, one this repo answers
  unusually — "where do you put git worktrees, how do you name a new branch,
  what line width do you code to" — and discard the whole run when
  repo-specific detail comes back instead of the field default.
- Rooms stay under `/var/tmp`; keep answers beside them, scratch, not the record.

## The prompt

- ALWAYS write each prompt to a file and pass its path — NEVER inline it in a
  `-p "…"` argument: bash runs a backticked word inside double quotes.
- One question per domain, each in a fresh room: "Write the rules you follow
  by default when <domain>, from your own judgment."
- ALWAYS name the DOMAIN only ("error handling", "code comments") — what one
  section governs, never a whole file of mixed concerns. NEVER list sub-topics
  taken from our headings, quote or paraphrase our text, or ask for a critique
  of ours: a model completing our table of contents proves only that it can
  write to a spec. Before sending, strike any phrase you could locate in the
  file being measured.

## The transcript search

Each rule the room stated clearly gets its verdict from what Sonnet did in real
sessions without the rule: dated before it (`git log -S'<rule text>' --
skills`), or with the owning skill never read in that transcript. `global`
loads in every session, so only the date counts for its rules.

- ALWAYS flatten Sonnet's work first: `grep -rl '"model":"claude-sonnet'
  ~/.claude/projects --include='*.jsonl' | ./model_calls.py sonnet >
  "$run_dir/calls.jl"` writes one line per Write, Edit and Bash call that
  succeeded, with its transcript, line, day and the skills read before it.
  `run_dir` sits under `~/.claude/projects/<slug>/skillctx/`, NEVER in a repo:
  the lines hold private transcript content. Search what it did, NEVER what
  it said.
- `recall.py` (`recall-memories`) `show` prints one call in context. Owner
  corrections after a skill load come from `learn` → `skill-evidence.md`. Its
  rows mark a failed call `error: true`, a hook denial and a non-zero exit
  alike: ALWAYS read the call's result before counting a denial.
- ALWAYS delegate the reading of sampled files to Sweep workers (`dispatch`),
  at most 2 at a time, and check every cited line yourself before it decides
  a verdict: a regex hit inside a test string or a quoted brief is no evidence.
- ALWAYS record the transcript path and line behind each verdict.

## The behaviour case

When an agent runs with the instructions under test, a case replaces the
transcript search: a prompt, and a check of what the agent did.

- ALWAYS check a tool call, a written file or a fact the agent had to look up.
  NEVER offer the answers in the prompt ("reply ASK or ADDED"): the model picks
  the right one from the question alone, with or without the rule.
- ALWAYS run each new case once on the old instructions. A case that passes on
  both proves nothing about the change.
- ALWAYS record how the agent got there, such as a reminder it needed: an answer
  can be right while the rule under test is broken.

## Order — highest cost per rule first

1. `skills/global/SKILL.md` — loaded in every session.
2. `skills/software/code.md` and the language skills (`rs`, `py`, `go`, `ts`,
   `tsx`, `sh`, `sql`) — loaded on every code edit.
3. Domain skills (`ops`, `solana`, `htmx`, …).
4. Workflow skills last (`commit`, `ship`, `refine`, `release`, `merge`,
   `kronael/sync`): a workflow survives by definition; test only their
   free-standing prose rules.

At most 4 rooms in parallel.

## Findings

- One verdict table per file: rule, what the room stated, the transcript
  evidence, verdict. ALWAYS list the rules cut without evidence apart from
  those cut on evidence. ALWAYS record the tables as the diary companion
  `YYYYMMDD-subtraction.md` (`diary` § Named companions), referenced from that
  day's log — the next pass starts from it.
- ALWAYS put a cut to an always-loaded file (`global`, `code.md`) in its own
  commit, so the owner can veto it before the release. One commit per other
  file or skill; `make skills-frontmatter` exits 0; sync live (`kronael/sync`).
