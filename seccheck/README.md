# seccheck

Runs three pinned security scanners on a git repository, on your machine and in CI alike.

```bash
seccheck                # every check on the current repository
seccheck workflows deps # only these
```

| Check | Scanner | Fails on |
|---|---|---|
| `secrets` | [gitleaks](https://github.com/gitleaks/gitleaks) | a secret in any commit of `HEAD`'s history, deleted files included |
| `workflows` | [zizmor](https://docs.zizmor.sh) | a medium or high finding in `.github`: an action not pinned to a commit, a broad token, script injection |
| `deps` | [osv-scanner](https://google.github.io/osv-scanner/) | a known advisory for a package in any manifest or lock file |

Exit status: 0 clean, 1 findings, 2 for bad usage or a scanner that could not
run. Every check runs even when an earlier one fails. With `GH_TOKEN` set,
zizmor also runs its online audits.

The table at the top of `seccheck` pins each scanner by version and sha256. The
first run downloads it to `~/.cache/seccheck`. Linux x86-64 only.

## In CI

```yaml
name: Security
on:
    push:
        branches: [main]
    pull_request:
    schedule:
        - cron: '23 5 * * *'   # new advisories appear without a commit
permissions:
    contents: read
jobs:
    seccheck:
        runs-on: ubuntu-latest
        steps:
            - uses: actions/checkout@<commit> # v7.0.1
              with:
                  fetch-depth: 0
                  persist-credentials: false
            - uses: kronael/tools/seccheck@<commit> # v0.5.68
```

Dependabot's `github-actions` updates move both pins.

## Exceptions

Each scanner reads its own file from the repository root:

- `.gitleaksignore`: one finding fingerprint per line; `.gitleaks.toml` for rules.
- `.github/zizmor.yml`, or `# zizmor: ignore[<audit>]` on the line.
- `osv-scanner.toml`: an `[[IgnoredVulns]]` entry with `id`, `ignoreUntil` and `reason`.

Rotate a real secret before you ignore its finding: the history stays public.

## Installation

```bash
cd seccheck
make install    # to ~/.local/bin
```

## Tests

`make test` runs `test.sh` against stub scanners. `make integration` downloads the
real ones and proves that each finds a planted fault.
