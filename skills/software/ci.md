# CI / Makefile

## Makefile pattern for Python + uv

Standard targets — names are universal across projects so muscle memory works:

```makefile
name = <project>

.PHONY: prepare build right test integration image clean

prepare:
	uv sync --group dev

build:  # no build step, interpreted python

test:
	uv run python -m pytest tests/

right:
	uvx pyright <pkg> tests

integration:  # tests that need a network, a database or a second runtime

image:
	docker build -t $(name) .

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type d -name .pytest_cache -exec rm -rf {} +
	rm -rf dist build
```

- ALWAYS the target name `right` (not `pyright`) — short, fast to type.
- ALWAYS `uvx <tool>` for type-checkers, NOT `uv run <tool>`. uvx pulls
  the tool independent of dev deps, so `make right` works after a fresh
  checkout without first running `uv sync --group dev`.
- NEVER add a `lint` target. Linting (ruff, etc.) belongs in pre-commit
  — running it from `make` duplicates work and creates a second source
  of truth for which checks must pass.
- Universal target names: `prepare`, `build`, `right`, `test`, `integration`,
  `image`, `clean`. A target with nothing to do stays as a documented no-op,
  so CI calls the same names in every project.
- For monorepo components, set PYTHONPATH once at the Makefile top
  (`export PYTHONPATH := ../lib/src:src`).
  For standalone repos, `uv sync` installs the project itself; PYTHONPATH
  is unnecessary.

`make demo` recording targets: see the `demo` skill.

## The workflow file

The steps live once, in the tools repository:
[ci.yml](https://github.com/kronael/tools/blob/master/.github/workflows/ci.yml)
scans with `seccheck`, then runs `make prepare`, pre-commit and `make build
right test integration`. A project says when CI runs and calls it. This is the
whole `.github/workflows/ci.yml` of a project:

```yaml
---
name: CI

on:
    push:
        branches: [main, master]
    pull_request:
    schedule:
        - cron: 23 5 * * *  # a new advisory needs no commit

permissions:
    contents: read

jobs:
    ci:
        uses: kronael/tools/.github/workflows/ci.yml@<sha>  # <version>
```

- NEVER copy the steps into a project: a copy misses every later fix. The
  `github-actions` entry of Dependabot moves the pin.
- ALWAYS put a check behind one of the five targets or into pre-commit, so
  that it also runs on the developer's machine. A target with nothing to do is
  a name on a line of its own: `right integration:`.
- ALWAYS install a tool the runner lacks in `make prepare`. The runner has Go,
  Node, Python, Docker and `uv`.
- In a repository of components the root `Makefile` runs a target in each
  component that has it; NEVER write one workflow per component:

  ```makefile
  PROJECTS := $(patsubst %/Makefile,%,$(wildcard */Makefile))

  .PHONY: prepare build right test integration
  prepare build right test integration:
  	@for d in $(PROJECTS); do ! grep -qE '^([a-z-]+ )*$@( [a-z-]+)*:' $$d/Makefile || $(MAKE) -C $$d $@ || exit; done
  ```

- A job with another trigger or more rights, such as a live smoke test or a
  publish, is a file of its own. So is CI that does not fit the five targets:
  NEVER bend this file to it.
