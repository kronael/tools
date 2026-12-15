# diskclean

Free disk space on a development host. diskclean removes each build output or
cache dir that a tool can build again as it finds it, without asking, and
prints it. It has no dry run and does not measure sizes. It has two levels. A
tool that is not installed is skipped.

```
diskclean [-1] [-2] [-k kind,...] [-d AGE] [dir...]
```

| Option | Meaning |
|--------|---------|
| `-1` | Level 1, the default. |
| `-2` | Level 2. It runs level 1 first. The last of `-1` and `-2` wins. |
| `-k kinds` | Only these kinds, as a comma list. `-k list` prints the kinds table. |
| `-d AGE` | Minimum age, e.g. `30d`, `8w`, `6m`, `1y`. Up to 11 digits. A bare number is days. |
| `-h`, `--help` | Print the usage text. |

`dir...` are the roots for level 1. With no `dir`, diskclean scans `~`. It
resolves each root with `realpath`. A root name ending in a newline is a usage
error. Discovery skips every mount point below a root, including same-device
bind mounts, using `/proc/self/mountinfo`. Level 2 also protects the roots
when cleaning global dirs and collects Rust pins during level 1 discovery.
A level 2 kind in `-k` does nothing without `-2`.

## Level 1 removes build output inside projects

Level 1 walks the roots. It removes a dir only when its kind has a proof that
the dir is rebuildable. See [the kinds table](#every-kind-has-a-proof). After
each removal it prints one row with the age of the dir's last use, its kind and
its path. At the end it prints the count and the reasons it kept other dirs.

A `target` dir keeps its direct `deploy` entry because it can hold program
keypairs. If a cache holds a nested `target/deploy`, diskclean keeps the whole cache.

A linked `worktree` goes through `git worktree remove`, so git also drops its
registration. The main worktree stays. Both Git status checks request all
untracked files. Any untracked file, tracked change, or index entry marked
`assume-unchanged` or `skip-worktree` keeps the worktree.
If the scan kept a candidate inside the worktree, it keeps the worktree too.
Each ignored cache dir must pass its kind's proof. Any other ignored dir needs
`CACHEDIR.TAG`. An ignored file or a dir that fails its check keeps the worktree
as `ignored files`.
A worktree with ignored `target/deploy` artifacts is also kept, including a
nested crate's artifacts or artifacts inside an ignored cache directory.
The proof uses the remote-tracking refs as they are, so fetch first. The last
use of a worktree is the newest of its Git activity and the modification times
of all regular files outside `.git`, including files in ignored caches. Each
cache inside a linked worktree must pass this worktree-wide age check before
removal. Only worktrees that pass the age check need the ignored-content check.

## Level 2 removes global toolchains, caches and images

Level 2 runs level 1, then does the same for the global dirs of kinds `rustup`,
`platform-tools`, `pipenv` and `browsers`.

Then it runs all the tool prunes:

- `pnpm store prune`, `bun pm cache rm`, `uv cache prune`, `pip cache purge`,
  `pre-commit gc` and `yay -Sc --noconfirm`.
- `go clean -cache` and `go clean -modcache`.
- `docker image prune -a -f`, which removes every image that no container
  uses, and `docker builder prune -f`.
- `qemubox prune` removes base sets no VM uses and stops running VMs that sit
  idle for over four hours. It removes no VM; `qemubox rm --stopped <hours>`
  does.

diskclean removes no docker volume: a volume can hold the only copy of a
database.

The prunes run only at level 2. They act on each tool's own cache and ignore
the roots. The qemubox images need a rebuild after this.

## Every kind has a proof

`diskclean -k list` prints the kinds. A dir becomes a candidate only when its
proof holds.

| Level | Kind | Dir | Proof |
|-------|------|-----|-------|
| 1 | `node_modules` | `node_modules` | `package.json` beside it |
| 1 | `target` | `target` | `Cargo.toml` beside it and `CACHEDIR.TAG` inside; `deploy` stays |
| 1 | `pnpm-store` | `.pnpm-store` | a `v<number>/files` dir inside |
| 1 | `next` | `.next` | `package.json` beside it and inside it |
| 1 | `venv` | `.venv`, `venv` | `pyvenv.cfg` inside |
| 1 | `pycache` | `__pycache__` | at least one entry, all regular `.pyc` files |
| 1 | `toolcache` | `.pytest_cache`, `.ruff_cache`, `.mypy_cache` | `CACHEDIR.TAG` with the standard signature on its first line |
| 1 | `gomod` | `pkg/mod` | `cache/download` inside and a `go.mod` in the project |
| 1 | `worktree` | a linked git worktree, found by its `.git` file | a clean tree, a HEAD that a remote-tracking ref contains, and only rebuildable ignored dirs |
| 2 | `rustup` | numbered toolchains, such as `1.82.0-x86_64-unknown-linux-gnu`, in the rustup home | `bin/rustc` inside |
| 2 | `platform-tools` | Solana `v<number>.<number>` dirs in the cache home | `platform-tools` inside |
| 2 | `pipenv` | each dir in `~/.local/share/virtualenvs` | `pyvenv.cfg` and `.project` inside |
| 2 | `browsers` | `ms-playwright`, `puppeteer` in the cache home | a regular `INSTALLATION_COMPLETE` or `DEPENDENCIES_VALIDATED` file in a Playwright browser dir, or a `chrome` or `chrome-headless-shell` dir for puppeteer |
| 2 | `prunes` | the commands above | the vendor command decides |

A `pipenv` virtualenv whose project dir is gone shows its own measured age.
For example, an env last used 400 days ago shows `400d` with the note `(project gone)`.

## What diskclean never touches

The discovery walk skips these dirs at any depth: `.git`, `.claude`, `.codex`,
`.agents`, `.diary`, `specs`, `plans` and `docs`. It never searches hidden dirs
directly under `~`, because tool installs such as `~/.bun` keep their own
`node_modules` there. A root inside any of them is an error.

A dir with a proof is still kept, with a reason in the `kept:` line, when it is:

- a scan root or a dir that holds one, compared by canonical path at both levels,
- a symlink, a mount point, a dir that holds a mount, or a dir that holds
  `.git` (for a worktree, a `.git` below its own),
- a dir whose mount information diskclean cannot read, or a cache in a Git
  work tree where Git reports tracked files or cannot read the index. A cache
  also stays if an ancestor has a `.git` and Git cannot resolve the work tree,
- inside a project that is `~` itself,
- a `target` with no `CACHEDIR.TAG`,
- a rustup toolchain that is the default or active, that a `rust-toolchain` or
  `rust-toolchain.toml` file under the roots pins, or whose pins or toolchain
  list diskclean cannot read. TOML channels accept single or double quotes.
  A pin file with no readable channel keeps every numbered toolchain.
  Only the level 2 rustup commands get a temporary, empty `CARGO_HOME`.
  A missing `rustup` also keeps the toolchain.
  Stable, nightly and linked toolchains do not match the numbered
  name, so they never appear,
- the newest Solana platform-tools, or one that a rustup toolchain links to,
- a dir that find cannot read,
- used within the age limit.

diskclean removes each eligible cache as the walk finds it. It evaluates
linked worktrees after the walk finishes.

## Age stages the removal

The last use of a candidate is the newest of these times, never later than now:

- the git activity of the repo that holds the project, below `~` (`.git/index`,
  `HEAD`, `logs/HEAD`, `FETCH_HEAD`).
  When that activity is within the age limit, diskclean keeps the dir and reads
  nothing more,
- the newest file change in the project outside `.git` and candidate dirs.
  A regular file named `target` or another cache name counts as activity,
- the modification time of the dir and of what is inside it,
- the read time of those files, when the mount records read times. Level 1
  prints `atime recorded: no` when a root's mount uses `noatime`.

Level 1 measures cache activity two levels deep. Level 2 looks at the whole dir.

The default age limit is 30 days at level 1 and 0 at level 2, so `-2` removes
level 1 dirs of any age. Use `-d` to change it.

## Examples

```sh
diskclean ~/projects ~/sandbox       # level 1 on two roots, 30 day limit
diskclean -d 8w -k node_modules,target ~/projects
diskclean -2                         # level 1, level 2 and the prunes
diskclean -2 -k prunes               # only the tool prunes
diskclean -k list                    # the kinds table
```

Exit status is 0 on success, 1 for a partial scan, failed removal, failed prune
or interruption, and 2 on bad usage. A failed discovery walk reports a partial
scan. After a prune fails, diskclean runs the remaining prunes.
An interrupted run prints how many dirs it removed.

## Commands

```
make install   # → ~/.local/bin/diskclean
make test      # bash -n, then test.sh on temp dirs with every tool stubbed
```

The tests record discovery walks and exercise the qemubox guest's boot-time
`fs.file-max` write against a temporary file.
