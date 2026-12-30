---
name: ops
description: DevOps and deployment. Dockerfile, systemd, GitHub Actions, monitoring, Ansible. NOT for app code (use language skill).
when_to_use: "deploy existing app, publish HTML preview, make image, Dockerfile, docker-compose, systemd services, GitHub Actions CI, Ansible playbooks, Ansible handler, flush_handlers, monitoring setup, PID files"
---

# Ops

ALWAYS apply `../software/code.md` § System changes to runtime/deployment edits, including hardening.

## Docker

- ALWAYS multi-stage if intermediate layers >100MB
- ENTRYPOINT for production, CMD for development
- Layer order: base+system deps -> lang deps (Cargo.toml, requirements.txt) -> fetch deps -> copy source -> build
- Cross-compilation: volume mount source, NEVER copy
- ALWAYS set memory limits (2GB typical) and build timeout (30m)
- Multi-stage layers: deps in base, compile in build, runtime only in final. NEVER copy source into the base layer — it breaks the cache on every change
- `sudo docker …` for ad-hoc docker commands: WISDOM § Environment; never `sudo` in a committed script: `sh` skill

## Container hardening

- ALWAYS USER non-root in final stage
- ALWAYS HEALTHCHECK when the container exposes a liveness endpoint

## Configuration

- Three-level: base TOML -> env.toml (`${PREFIX:-/srv}/key/env.toml`) -> env vars
- Secrets in /srv/key/env.toml (NOT committed), chmod 600 for keypairs
- A service that a play deploys takes the one settings file and the secret files
  of § Ansible in place of both

## Storage

- Config: `${PREFIX:-/srv}/key/`, Runtime: `${PREFIX:-/srv}/run/`; the data dir: `../software/code.md` § House conventions

## Anti-Patterns

- Use EWMA (not sliding windows) for window calculations

## Process

- ALWAYS follow the project's deployment instructions; if none exist, ask the user.
- Killing processes: WISDOM § Shell
- PID files for dev only
- Graceful SIGINT/SIGTERM shutdown is the app's: `../software/code.md` § Design

## Ansible

- ALWAYS write a service's config before the task that first starts it, and
  restart it through `notify`. NEVER `meta: flush_handlers` unless a later
  task needs the restarted service.
- ALWAYS write a play as the host's desired state: the play checks what is
  there and creates or corrects only what is missing, so every run converges.
  NEVER add a one-time task for what an older version left behind (purge a
  retired package, delete an old config file, move data) — ALWAYS hand that
  cleanup to the owner as a one-off command in the reply.
- ALWAYS keep a service's settings word for word in one file per unit,
  `cfg/<server>/<unit>.<ext>`, built into its image or copied by the
  `docker-service` role when the image comes from another repository. NEVER
  template the settings, and NEVER write play tasks for one service before
  `docker-service` was extended for all of them.
- A secret the operator places — a password, a token, a certificate and its
  key — is a file in `/srv/key/<unit>/` that the unit's settings name, put
  there with the project's upload command. ALWAYS point the unit at that
  path, a daemon that a role installs included.
- ALWAYS check how the owner runs a play before removing its entry point
  (an on-host `provision`/`ansible-local`, a local inventory): a disabled flag
  in the defaults does not prove the path is unused.

## CI/CD

- A project calls the one CI workflow of the tools repository: `../software/ci.md` § The workflow file
- `make` for build/lint/test/clean: `../software/code.md` § House conventions; the build/temp-dir rule: WISDOM § Environment — explicit targets: `make prepare`, `make image`, `make test`
- ALWAYS debug builds locally (faster, better errors); NEVER run release builds locally, NEVER mix debug/release artifacts

## Runbooks (cold — read on demand)

Deep patterns live in `../software/`; read the one file you need:

| Need | File |
|---|---|
| Python+uv two-layer Dockerfile, m4 monorepo Dockerfiles | `../software/docker.md` |
| Makefile pattern for Python+uv (prepare/build/right/test/integration/image), the one GitHub Actions workflow and how a project calls it | `../software/ci.md` |
| Ansible docker-service role, per-deployable subdir layout | `../software/deploy.md` |
| Logging format, monitoring, SLO/burn-rate alerts, error handling | `../software/observe.md` |
| Distributing Python tools: PEP 723 single-file, uvx, packages | `../software/uvx-tools.md` |
