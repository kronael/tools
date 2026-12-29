# dispatch

Model launchers for any shell. One script, one model table, one symlink per model.

```bash
neon ~/dir             # cd ~/dir, run: agy --model gemini-4-neon-high
opus ~/dir -p hi       # cd ~/dir, run: claude --model claude-opus-5-6 --effort high -p hi
dispatch opus ~/dir    # the same without the symlink
opus --model x         # a --model (or -m for codex) replaces the default options
```

When the first argument is an existing directory, the launcher cds there and
drops it. Every other argument goes to the command.

## Models

`claude`, `codex`, `haiku`, `sonnet`, `opus`, `fable`, `agents`, `gpt`, `mini`,
`spark`, `helium`, `neon`, `carbon`. The table is at the top of `dispatch`.

```bash
$ dispatch models opus
opus	claude	--model claude-opus-5-6 --effort high
$ dispatch models | cut -f1     # every model name
```

## Commands

| Command | Action |
|---------|--------|
| `dispatch <model> [dir] [args...]` | Run the model, as its symlink does; exit 1 for an unknown model |
| `dispatch models [model...]` | One line per model: name, command words, default options, tab-separated; all models without arguments; exit 1 for an unknown model |
| `dispatch install` | Symlink every model beside the script, except a name that is its own command (`claude`, `codex`) and a path something else already holds, so no command is ever replaced |
| `dispatch -h` | Usage; no arguments prints it to stderr and exits 2 |

qemubox reads its aliases through `dispatch models`, so the table exists once.

## Installation

```bash
cd dispatch
make install    # script and symlinks to ~/.local/bin
make clean      # remove them
```

## Tests

`make test` checks syntax and runs `test.sh` against stub commands in a temporary `HOME`.
