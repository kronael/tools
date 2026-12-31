# rig cookbook

Daily git recipes with `rig`, on a detached HEAD. Each command and flag:
[README](README.md).

## Why detached HEAD

Local branches are the wrong default. They drift, accumulate, need
tracking config, and pile up as stale refs. Detached HEAD is the
honest state: you have a commit, the remote has a branch, push when
ready. Reflog keeps everything for 30 days
(`gc.reflogExpireUnreachable`) — no work is ever lost.

Mental model: **you commit to a SHA, not a branch**. The branch is
just a label that lives upstream.

For PR work in a worktree,
`git worktree add --detach <repo-root>/.<name> origin/<branch>` —
detached HEAD in the main tree and in every worktree, the worktree a
hidden dir inside the repo root (WISDOM § Git, installed as
`~/.claude/CLAUDE.md`).

The recipes are for a human's hands. An agent pushes by SHA through `rip -g`,
under the rules of WISDOM § Git: the
[`gh` token over HTTPS](README.md#push-and-fetch-with-the-gh-token-rip--g-rif--g),
with the SSH remote left as it is.

## Start work on a feature

```bash
rco feature           # fetch + checkout origin/feature, detached
# … edit, commit …
rip feature           # push HEAD to origin/feature
```

`rco` (rig checkout) takes a fuzzy pattern; `?` forces fzf.

```bash
rco apm               # best match for "apm"
rco ?                 # interactive
rco -z apm            # offline (no fetch)
```

## Push without thinking about which branch

In detached HEAD, `rip` walks first-parent ancestry to find the
branch this commit belongs to. Stops at merge commits.

```bash
rip                   # auto-detect branch from ancestry
rip my-branch         # explicit target
rip -n                # dry-run
rip my-branch -f      # force-push (flags forwarded)
```

When detection is ambiguous (merge commit), `rip` falls back to fzf.

## Rebase before push (clean history)

```bash
rco feature           # checkout feature
# … work, commit …
rir main              # interactive rebase on origin/main
rip feature           # push the rebased history
```

`rir` always fetches main first unless `-z`. The rebase is `-i` so
you can squash, reorder, drop fixups.

## Merge upstream into your feature

```bash
rco feature           # on the feature
rim main              # fetch + merge origin/main
rip feature           # push merged result
```

`rco main` selects `origin/main` even when a local `main` exists.
Use `gco refs/heads/main` to detach at that local branch explicitly.

## Recover work after "I lost my commit"

You didn't lose it. Detached HEAD commits stay in the reflog for 30
days (`gc.reflogExpireUnreachable`).

```bash
git reflog            # find the SHA
git checkout <sha>    # back on it
rip my-branch         # push it
```

Reflog beats branch hygiene every time.

## Multi-commit feature

```bash
rco feature                # start
# … commit A …
# … commit B …
# … commit C …
rir main                   # squash A+B in interactive editor
rip feature -f             # force-push the cleaner history
```

Force-push to your own feature branch is fine. Force-push to main is
a wisdom violation — `rip` doesn't stop you, but don't.

## Switch contexts mid-flight

You're on `feature-a` with uncommitted work. Boss asks for a fix on
`hotfix`.

```bash
git stash                  # park current changes
rco hotfix                 # detached on hotfix
# … fix, commit …
rip hotfix                 # ship the fix
rco feature-a              # back to your feature
git stash pop              # resume
```

No branch creation, no tracking, no merge mess.

## Let an agent build it in a box

```bash
rco feature                # checkout starting point
qemubox .                  # enter the VM, current dir mounted
/ship                      # plan → build → judge from specs/
/refine                    # review by context, settle claims, commit
/pr-draft                  # draft the PR description
/diary                     # record the session
exit
rip feature                # push from the host
```

The slash commands run in the agent session inside the VM. What the VM shares
with the host:
[qemubox security posture](../qemubox/README.md#security-posture).
