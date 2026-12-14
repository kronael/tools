# rig reference

## Push and fetch with the gh token

The human pushes over SSH with plain `rip`. An agent session often has no SSH
agent (`Permission denied (publickey)`) while `gh auth status` shows a
token, so `rip -g` runs

```
git -c credential.helper= -c 'credential.helper=!gh auth git-credential' \
    -c url.<url>.insteadOf=<url> -c url.<url>.pushInsteadOf=<url> \
    push --no-follow-tags <url> <refspec>...
```

and `rif -g` the same with `fetch`, where `<url>` is
`https://github.com/<owner>/<repo>.git`. `rip -g` reads owner and repo from
origin's push URL (`git remote get-url --push origin`, so a
`remote.origin.pushurl` wins) and `rif -g` from its fetch URL; either may be
`git@github.com:`, `ssh://git@github.com/`, `ssh://git@github.com:<port>/`,
`ssh://git@ssh.github.com:<port>/`, `https://github.com/` or
`https://<userinfo>@github.com/`, and any other form, `GitHub.com` included,
is refused. The two `url.<url>` rules outmatch a `url.<base>.insteadOf` or
`pushInsteadOf` on a shorter base such as `https://github.com/`, so a rewrite
to SSH in the user's config does not catch the HTTPS URL. Neither command
rewrites `remote.origin.url` or stores the token: clones, remotes and
worktrees stay SSH.

A push refspec is `<src>:refs/heads/<branch>` or `<src>:refs/tags/<tag>`:
one colon, a non-empty source and a non-empty name; only the stated tags
travel. With `-g`, both commands refuse `-f`, `--force`, `--force-with-lease`,
`--force-if-includes`, `--tags`, `--all`, `--mirror`, `-d`, `--delete` and any
other flag but `-n`, `-u` (`--url`) and `-h` (`--help`); `rip -g` also refuses a `+`
refspec, a wildcard, a delete (`:<dst>`) and any other destination. `-u` takes no
refspec. `-g` is read as a leading flag, with `-n` in either order (`rip -n -g`).
rig reads its own flags (`-n`, `-g`, `-h`) only while they lead; after another
argument they pass to git (`rif --depth=1 -n` sends `-n` to `git fetch`). Without
`-g`, `rip` pushes and `rif` fetches through git's own `origin`, and `rif` passes its
other arguments to `git fetch origin`. A token without the `workflow` scope cannot
push a change under `.github/workflows` — GitHub refuses the push; report it
rather than working around it.

## How It Works

Single busybox-style script. `rig aliases` lists every installed symlink,
including `rco`, `gco`, `rip`, `rif`, `rir`, `rim`, and the [git aliases](README.md#git-aliases).
They dispatch via `basename $0`. Checkout, rebase, and merge share a
`cmd_branch_op` helper; push and fetch have their own handlers, and
`rip -g`/`rif -g` share a third (`cmd_gh_op`). Checkout (`rco`), rebase,
and merge fetch by default; `-z` suppresses fetch. `gco` never fetches.
`rig install` owns the symlink list; `make install` delegates to it.

Branch detection (`get_current_branch`):
1. `git symbolic-ref --short HEAD` (attached HEAD)
2. Walk first-parent ancestry, check each commit for a remote ref (detached HEAD)
3. Stop at merge commits (ambiguous parentage)
4. Fail with error if no remote ref found — `cmd_push` falls back to fzf

Branch selection pipeline:
1. Recent branches from reflog (last 50)
2. All branches sorted by commit date
3. Normalize names, keep existing origin branches, and dedupe
4. Pipe to fzf for fuzzy matching
