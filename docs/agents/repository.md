# Set up a repository for agents

An agent works alone for hours, so the repository itself has to say what it
must not break and prove what it did. Five parts do that, for one project or
for many projects in one repository:

1. **Rules** — an `AGENTS.md` in the root and one in each project, with
   `CLAUDE.md` as a symlink beside each. The root holds what is true
   everywhere: the checks, how to add a project, what needs the owner's word.
   A project holds only its own rules.
2. **Core** — the part whose change merges only when the owner has accepted
   the pull request that carries it. Name it by path.
3. **One set of checks** — one pre-commit, one Ruff and one uv configuration in
   the root. An agent meets the same rules in every directory.
4. **The same targets everywhere** — `make prepare right test integration
   image` in each project. One workflow file runs all but `image` for
   the whole repository: call [ci.yml](../../.github/workflows/ci.yml).
5. **A security check** — one script for secrets, loose pins, young packages
   and the built image. CI and the host that runs the images call the same one.
   [seccheck](../../seccheck/) covers secrets, workflows and advisories.

Core is what every other part builds on: deployment and host setup, the
runtime, stored data and its migrations, shared libraries. Write it as a
table, with the way to extend the project without touching it:

```markdown
## Core and extension points

A change here merges only when the owner has accepted its pull request. One
that other parts feel goes in a pull request of its own, merged first.

| Core | Where |
|---|---|
| How the services run on the host | `ansible/` |
| The job queue and its tables | `runtime/`, `migrations/` |

An extension needs no approval: a new source module, a page, a report.
When an extension does not fit, stop and propose the core change.
```

Keep core small. An agent waits for the owner at every core change, so a list
that names half the repository stops the work it should protect.
