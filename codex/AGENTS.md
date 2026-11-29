<!-- kronael:start -->
# Kronael

- ALWAYS read `~/.claude/CLAUDE.md` when it exists, unless
  `# Development Wisdom` follows in this block: a sync puts the file's text there.
- Before reading or editing a file, ALWAYS check from the project root through
  its directory for a closer `AGENTS.md` and read it first: Codex loads only
  the ones from the project root to the start directory.
- ALWAYS read a `CLAUDE.md` or `.claude/CLAUDE.md` on that path too, unless it
  is a symlink to the `AGENTS.md` beside it: Codex loads `CLAUDE.md` only in a
  directory with no `AGENTS.md`, and never `.claude/CLAUDE.md`.

## Work record

Plans live in Claude Code's default `~/.claude/plans/`; the ship record and
critiques in the project's record dir under `~/.claude/projects/`, which
`ship` § Work record names. NEVER create `.claude/plans/`, `.ship/`, a
`plansDirectory` setting or an ignore line for them in a repository. ALWAYS
reuse the active change's record where it is.

## Response style

ALWAYS apply the Response Style section in `~/.claude/CLAUDE.md`. While
`~/.claude/output-styles/caveman.md` exists, ALWAYS load the `caveman` skill
before the first chat reply. The skill is the source of the caveman response
rules for both agents.
<!-- kronael:end -->
