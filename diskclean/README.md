# diskclean

diskclean deletes rebuildable caches and build output as it finds them, with no
prompt or preview.

```sh
diskclean [-1|-2] [-k kind,...] [-d AGE] [dir...]
diskclean -d 8w -k node_modules,target ~/projects
diskclean -2 -k prunes
diskclean -k list
```

- `-1` (default): search the roots, or `~`, for caches inside projects.
- `-2`: level 1, then global toolchains and tool caches, then the prunes.
  The last level flag wins.
- `-k`: only these kinds. `-k list` prints them. `-2 -k prunes` runs only the prunes.
- `-d AGE`: keep anything used within AGE: a number plus `d`, `w`, `m` (30 days)
  or `y` (365 days); bare means days. Default 3 days at `-1`, 0 at `-2`. A limit
  of 0 skips every age check.

A removal prints its kind and path. Anything missing, unreadable, unprovable or
failing prints `skip: <path> (<reason>)`, such as
`skip: app/node_modules (used within 3d)`, and the run goes on. One `N removed`
line precedes the prunes. Exit status is 0, or 2 for bad usage: unknown option,
missing option argument, bad age, unknown kind, or a root inside an excluded dir.

## Kinds

| Level | Kind | Required evidence |
|---|---|---|
| 1 | `node_modules` | `package.json` beside it |
| 1 | `target` | `Cargo.toml` beside it, `CACHEDIR.TAG` inside; `deploy` is kept |
| 1 | `pnpm-store` | `.pnpm-store/v<N>/files` |
| 1 | `next` | `package.json` beside and inside `.next` |
| 1 | `venv` | `pyvenv.cfg` in `.venv` or `venv` |
| 1 | `pycache` | every entry is a regular `.pyc` file (an empty dir qualifies) |
| 1 | `toolcache` | pytest, ruff or mypy cache with the standard `CACHEDIR.TAG` |
| 1 | `gomod` | `pkg/mod/cache/download`, and `go.mod` in the GOPATH dir or its parent |
| 1 | `mutants` | a `*.py.meta` file inside (mutmut's per-file results) |
| 1 | `worktree` | linked git worktree, subject to the rules below |
| 1 | `docker` | `docker info` answers as the running user |
| 2 | `rustup` | numbered toolchain with `bin/rustc` under `~/.rustup` or `RUSTUP_HOME` |
| 2 | `platform-tools` | `v<N>.<N>/platform-tools` under `<cache home>/solana` |
| 2 | `pipenv` | `pyvenv.cfg` and `.project` in `~/.local/share/virtualenvs/*` |
| 2 | `browsers` | Playwright (`ms-playwright`) install marker, or Puppeteer `chrome` dir |

The cache home is `~/.cache` or `XDG_CACHE_HOME`. A rustup toolchain stays if
`rustup toolchain list` marks it default or active; if the list fails, none is
removed. The newest platform-tools version stays.

## What protects data

- Never candidates: `.git`, `.claude`, `.codex`, `.agents`, `.diary`, `specs`,
  `plans` and `docs` at any depth, and hidden directories directly under `~`. The
  walk does not cross filesystems. An unreadable mount table ends the run with
  one skip line.
- A candidate stays when it is a symlink, is or holds a root, a mount, a nested
  `.git` or a kept directory, belongs to a project that is `~`, or holds tracked
  files of its checkout. A checkout git cannot read keeps it.
- `target/deploy` stays; a deeper `target/deploy` keeps the whole candidate.
- Age, when the limit is above 0: the enclosing checkout's git activity (not the
  home repo's), file changes in the project outside cache dirs, then the cache's
  own modification times at every depth and, where the mount records them,
  access times. Any recent one keeps it. For a worktree, file changes count
  everywhere in it outside `.git`, ignored files included.
- A `mutants` dir counts only its own times: the project's git activity and
  files do not keep it.
- A worktree goes after its caches, by `git worktree remove` without force. It
  stays if HEAD is on no remote branch (fetch first), it has local or untracked
  changes, or an ignored entry is not a proven cache dir of a known kind.

## Docker

After the `N removed` line diskclean prunes the daemon of the current Docker context,
whatever the roots. Level 1 runs `docker image prune -a -f` for unused images created
before the age limit that carry no `org.opencontainers.image.revision` label, so a
stopped service's labelled image stays, and `docker builder prune -f` for build cache
unused for the age limit. Level 2 drops the label rule and adds `-a` to the builder
prune; an explicit `-d` still limits both. This
needs a daemon the running user can reach, as root or in the `docker` group; otherwise
it prints `skip: docker (no daemon access)`. Images a container uses stay; volumes are
never touched.

## Level 2 prunes

`-2` runs these when installed (else `not installed`), whatever the roots or `-d`:

```text
pnpm store prune    bun pm cache rm      uv cache prune       pip cache purge
pre-commit gc       yay -Sc --noconfirm  go clean -cache      go clean -modcache
qemubox prune
```

`docker image prune -a` removes every image no container uses; volumes stay.
`qemubox prune` stops idle VMs and reclaims unused bases (see qemubox).

`make install` installs to `~/.local/bin`; `make test` runs the fixture suite.
