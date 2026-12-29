# CLI Style

ALWAYS read `code.md` before the first edit — it owns naming, comments,
design and the boring-code rules.

## Arguments

- ALWAYS use short flags for common options, with long aliases: `-c/--config`, `-v/--verbose`, `-h/--help`.
- Repeat flag for multiples: `-e ex1 -e ex2` or comma: `--hosts=h1,h2`
- Positional: required `<identity>`, optional `[branch]`
- ALWAYS default to one service instance; select another with `-i/--instance`, never a required positional argument.

## Config Precedence

CLI flags > env vars > config files > defaults. Fail fast on invalid config.
The config file and API-keys positions: `code.md` § House conventions.

## Exit Codes

- 0: success, 1: failure or findings, 2: wrong arguments or config

## Output

- stdout: results, stderr: errors
- NEVER add `--json` or `--quiet` before a script reads the output
- Error messages MUST be actionable (show got + fix)
- ALWAYS show a human, while parallel or minutes-long work runs, how much is done and what each
  worker does now: silence until the end cannot tell slow from stuck. NEVER in `--json` or `--quiet`.

## Modes

- ALWAYS give a tool that prompts a `--yes`
- ALWAYS give a tool that sends, trades, deploys or deletes in bulk a `--dry-run`

## Installation

Two methods: `make link` (dev, symlink debug binary) and `make install` (system, install release binary).

## Performance

- NEVER import heavy deps at top of entrypoint for an interactive CLI — lazy-import inside the subcommand. Measure with `hyperfine '<tool> --help'`.

## Pitfalls

- NEVER write secrets to logs
- ALWAYS document env vars in --help
