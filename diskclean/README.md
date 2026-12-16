# diskclean

diskclean removes rebuildable caches and build output on Linux. It removes each
eligible directory as it finds it, without a prompt, preview or size calculation.

```sh
diskclean [-1|-2] [-k kind,...] [-d AGE] [dir...]
diskclean -d 8w -k node_modules,target ~/projects
diskclean -2 -k prunes
diskclean -k list
```

Level 1 (the default) searches the given roots, or `~` if none are given.
Level 2 also cleans global caches and runs installed tools’ prune commands.
The last level flag wins. `-k` limits both levels to the named kinds.
`-d` accepts up to 11 digits and a unit of `d`, `w`, `m` (30 days) or
`y` (365 days). A bare number means days. The default is 30 days for `-1`
and zero for the entire `-2` run. Use `-h` or `--help` for usage.

Each removal prints the age, kind and path. Each skip prints one line, for
example `skip: app/node_modules (used within 30d)`. Each level reports its
removal count. A missing root, partial walk, failed check, removal or prune
leaves the remaining work eligible. If no root resolves, the run ends.
Exit status is 0, including on interruption. Bad usage exits 2.

## Which directories qualify?

| Level | Kind | Required evidence |
|---|---|---|
| 1 | `node_modules` | `package.json` beside the directory |
| 1 | `target` | `Cargo.toml` beside it and `CACHEDIR.TAG` inside |
| 1 | `pnpm-store` | `.pnpm-store/v<number>/files` directory |
| 1 | `next` | `package.json` beside and inside `.next` |
| 1 | `venv` | `pyvenv.cfg` in `.venv` or `venv` |
| 1 | `pycache` | Every entry in `__pycache__` is a regular, non-symlink `.pyc` file, and at least one exists |
| 1 | `toolcache` | Standard `CACHEDIR.TAG` signature in `.pytest_cache`, `.ruff_cache` or `.mypy_cache` |
| 1 | `gomod` | `pkg/mod/cache/download` directory and an enclosing `go.mod` in the scan root |
| 1 | `worktree` | Linked Git worktree that passes the checks below |
| 2 | `rustup` | Numbered toolchain under `RUSTUP_HOME/toolchains` with `bin/rustc` |
| 2 | `platform-tools` | `solana/v<number>.<number>/platform-tools` directory under the cache home |
| 2 | `pipenv` | Both `.project` and `pyvenv.cfg` in an environment under `~/.local/share/virtualenvs` |
| 2 | `browsers` | Playwright installation or dependencies marker file in `ms-playwright/*`, or a `chrome` or `chrome-headless-shell` directory in `puppeteer`, under the cache home |

The cache home defaults to `~/.cache` and respects `XDG_CACHE_HOME`. Rustup
defaults to `~/.rustup`. Active, default, linked and pinned toolchains stay.
The discovery walk reads `rust-toolchain` and `rust-toolchain.toml` pins.
An incomplete scan, unreadable pin or failed toolchain list keeps every
numbered toolchain. Rustup gets a temporary `CARGO_HOME` for its list and
uninstall commands. The newest Solana platform-tools and any version linked
from rustup stay.

## What protects project data?

- diskclean resolves roots before searching. A root ending in a newline or
  inside an excluded directory is a usage error. Discovery excludes hidden
  directories directly under `~`, mount points below each root (including
  bind mounts), and `.git`, `.claude`, `.codex`, `.agents`, `.diary`, `specs`,
  `plans` and `docs` at any depth.
- Both levels preserve roots and their ancestors, symlinks, mount points,
  directories containing mounts or nested checkouts, and caches containing
  Git-tracked files. Unreadable mount or Git information keeps the cache.
  Level 1 also keeps caches whose project is `~`.
- A Rust `target` keeps its direct `deploy` entry, which can contain keys.
  A cache or worktree holding a deeper `target/deploy` stays intact.
- Project age includes enclosing Git activity (index, HEAD, HEAD reflog and
  FETCH_HEAD, excluding the home repository) and file changes outside cache
  directories. Cache age also includes modification times and, where the
  mount records them, file access times except on proof markers
  `CACHEDIR.TAG` and `.project`. Level 1 checks two levels inside a cache.
  Level 2 checks every level. An orphaned pipenv uses its own age.
- A linked worktree and its caches also use the newest file change anywhere
  in that worktree outside `.git`, including ignored files. Worktrees are
  considered after their caches. A kept child, local change, untracked file,
  hidden index entry (`assume-unchanged` or `skip-worktree`), or HEAD outside
  all remote-tracking refs keeps the worktree. Fetch first for current refs.
  Each ignored entry must be a directory with its kind’s proof or, for an
  unknown kind, a `CACHEDIR.TAG`. Git removes eligible worktrees without force.

## Level 2 prunes

`-2 -k prunes` runs the following commands when installed. They act on the
tool’s global cache regardless of the scan roots or age limit.

```text
pnpm store prune             bun pm cache rm
uv cache prune               pip cache purge
pre-commit gc                yay -Sc --noconfirm
go clean -cache              go clean -modcache
docker image prune -a -f     docker builder prune -f
qemubox prune
```

Docker can remove any image unused by a container. Volumes stay.
The qemubox prune removes unused base sets and stops VMs idle for over four
hours. The VMs stay, and pruned images need a rebuild.

`make install` installs to `~/.local/bin`. `make test` runs the fixture suite.
