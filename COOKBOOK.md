# Cookbook

Daily recipes for `rig + qemubox + kronael`. Detached HEAD by
default — drop the clutter, make git do what you want.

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

The `rig` recipes below are the human's hand tool. An agent follows
WISDOM § Git: no force-push, no squash of a pushed commit, and a push only
when asked, by SHA, through `rip -g` — the `gh` token over HTTPS, with the
SSH remote left as it is ([rig/README.md](rig/README.md)).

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

## Ship from spec end-to-end

Combine `rig + qemubox + /ship`:

```bash
rco feature                # checkout starting point
qemubox .                  # enter VM (current dir mounted)
# inside qemubox:
/ship                      # plan → build → judge from specs/
exit
rip feature                # push from host
```

`qemubox` shares `~/.claude` read-write, so the guest agent can update
skills and memory. The VM keeps its own kernel, system Python and caches.
See [qemubox security posture](qemubox/README.md#security-posture) for the shared credentials and host access.

## Polish before PR

```bash
/refine                    # review by context, settle claims, commit
/pr-draft                  # draft PR description
rip feature                # push
```

`/refine` runs in the main thread. It builds and tests, cuts the
change into contexts and sends one read-only subagent per context.
It then checks every finding again itself. Subagents that load the
`improve` skill apply the fixes, one that loads the `readme` skill
updates the docs, and the pass commits `refa: Apply refinements`.

## End of session

The Stop hook nudges you when there are uncommitted changes or no
diary entry for today.

```bash
/commit                    # cohesive type(scope): commit
/diary                     # append `## HH:MM` to the day's diary file
```

Commits are local-only — no automatic push. `rip` is
explicit, always.

## Bash shortcuts

`rig install` creates `rco`, `gco`, `rip`, `rif`, `rir`, `rim`,
and the git aliases (`gif`, `gib`, and others); `rig aliases`
lists them all.
Add the install directory to PATH.

```bash
rco -h                     # per-command help
```

## An SSH key that lands in a box

Pin one key to a box in `~/.ssh/authorized_keys`. Every login with that key
starts in the VM, so a broken session stays off the host:

```
command="qemubox -U -n jail bash",restrict,pty ssh-ed25519 AAAA... jail-key
```

`-U` injects no host config or credentials and turns the network off. `-v`
mounts from the account's `~/.qemuboxrc` still apply under `-U`, writable ones
included: give the jail account an rc file with none. An
idle VM costs almost no CPU; it holds its RAM until it powers off after the
last session. A trusted key uses `command="bash -ic 'cd ~/src && exec qemubox mzsh'"`:
`-i` loads the agent tokens an interactive `~/.bashrc` exports.

## See also

- [rig/README.md](rig/README.md) — full flag reference
- [qemubox/reference.md](qemubox/reference.md) — VM config and mounts
- [skills/README.md](skills/README.md) — skill rationale and workflow diagram
