# kvs

A key-value store on one SQLite file for scripts and hooks that run as separate
processes and need shared memory: counters, flags, last-seen values, locks.
Every write is one short transaction in WAL mode, so many processes can write at
once and no update is lost.

## Install

```
make install          # builds dist/kvs and installs $PREFIX/kvs (default ~/.local/bin/kvs)
go run github.com/kronael/tools/kvs@latest --help
```

Needs a Go toolchain; the SQLite driver is pure Go (`modernc.org/sqlite`).

## Scopes

A key lives under a **project** and a **session**.

- **project** — the current directory's main git tree (the first entry of `git worktree
  list`), or the directory itself outside git, slugged the way Claude Code slugs it: every
  character that is not a letter or digit becomes `-`. `-p DIR` picks another directory; `-g`
  selects the global scope shared by every project.
- **session** — `-s ID`, else `$CLAUDE_CODE_SESSION_ID`, else none: the key is project-wide.
  Claude Code sets that variable in its shell and hook processes, so a command run inside a
  session lands in that session; `-s ''` selects the project-wide keys there.

A hook passes the `session_id` from its input as `-s`. Codex, agy and pi do not set the
variable; the bundle's hook adapters set it for the hooks they run, and a shell command in
those harnesses names the session with `-s`. A human runs `kvs ls` in the project and sees its
project-wide keys.

## Commands

```
kvs get KEY                      print the value; exit 1 when absent
kvs set KEY VALUE [-t S] [-i OLD]  write; VALUE "-" reads stdin
kvs incr KEY [N] [-t S]          add N (default 1) to an integer, print the result
kvs del KEY...                   remove keys
kvs ls [PREFIX]                  "key<TAB>value" lines of the scope
kvs sessions                     sessions of the project: "session<TAB>keys<TAB>last write"
kvs lock NAME [-c N] [-n] -- CMD ARGS...   run CMD while holding one of N slots of the lock NAME
```

- `-t`, `--ttl S` — expiry is the current Unix second plus S. The lifetime can be almost
  one second shorter than S. `incr -t` arms the expiry when it creates the key, so
  `incr calls -t 600` counts calls inside a 10-minute window.
- `-i`, `--if OLD` — compare-and-set: write only when the current value equals OLD; an empty OLD
  means "only when absent". Exit 1 when the condition fails.
- `incr` on an absent or expired key starts at 0. A value that is not an integer is an error.
- `lock` takes an OS file lock (`flock(2)`) on the first free of `<dir>/locks/<project>/NAME`,
  `NAME\2` to `NAME\N`, runs CMD, and releases the slot when CMD exits, also when either process dies.
  `-c N` gives the lock up to N holders (default 1); callers that name different N share the
  lower slots. It exits with CMD's exit code. Without `-n` it waits for a free slot; with `-n`
  a lock whose slots are all held exits 75. `flock(1)` does the same for one path you name;
  `kvs lock` names the lock, counts its holders and scopes it to the project. A SIGTERM, SIGINT or SIGHUP to `kvs`
  goes on to CMD and the slot stays held until CMD ends; after a SIGKILL of `kvs` alone the slot
  is free while CMD still runs. The slot files stay; they are empty.

Options: `-p DIR` (project directory), `-s ID` (session), `-g` (global scope), `-h` (help).

## Storage

One database: `$KVS_DIR/kvs.db`, where `KVS_DIR` defaults to `$XDG_STATE_HOME/kvs`
(`~/.local/state/kvs`). Lock files live beside it under `locks/`. One file for every project
keeps cross-project queries (`kvs -g ls`, `kvs sessions` per project) in one place and leaves one
WAL to checkpoint; the write rate of hooks is far below what one SQLite file serves.

Database commands wait up to 5 seconds for a file lock on `kvs.db.lock` during initialization.
This serializes WAL setup. Writes use SQLite's write lock with a 5-second busy timeout.

Expired keys read as absent and are purged on the next write. Values are text; a script that
needs structure stores JSON.

## Exit codes

- 0 — done
- 1 — key absent, or the `--if` condition failed
- 2 — usage error
- 3 — database or lock error
- 75 — `lock`: every slot is held (with `-n`)
- otherwise — the exit code of the command `lock` ran

## Test

```
make test
```

The suite builds a temporary binary and runs it from many processes at once: parallel `incr` on one
key loses no update, and parallel `lock` never has two holders.
