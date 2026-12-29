#!/usr/bin/env bash
# Planted faults: each real scanner must find its own, and pass the repository without it.
# Downloads the scanners on the first run.
set -Euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
fail=0
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
mkdir "$tmp/repo"
cd "$tmp/repo"
git init -q .

# expect NAME CHECK CODE: commit the staged files; the check then exits CODE.
expect() {
    local rc=0
    git commit -q --allow-empty -m "$1"
    "$here/seccheck" "$2" > "$tmp/log" 2>&1 || rc=$?
    [[ $rc -eq $3 ]] || { fail=1; echo "FAIL: $1: exit $rc, want $3" >&2; cat "$tmp/log" >&2; }
}

mkdir -p .github/workflows
workflow() {
    printf '%s\n' 'name: a' 'on: push' 'permissions: {}' 'concurrency: a' 'jobs:' '  a:' '    name: a' \
        '    runs-on: ubuntu-latest' '    steps:' "      - $1" > .github/workflows/a.yml
    git add .github/workflows/a.yml
}
workflow 'run: "true"'
expect "a safe workflow" workflows 0
workflow 'uses: actions/checkout@v4'
expect "an action pinned to a tag" workflows 1
workflow 'run: echo ${{ github.head_ref }}'
expect "a branch name in a shell command" workflows 1

expect "no manifest" deps 0
echo 'jinja2==2.4.1' > requirements.txt
git add requirements.txt
expect "a package with known advisories" deps 1

expect "no secret" secrets 0
printf 'token = "ghp_%s"\n' 0123456789abcdefghijABCDEFGHIJklmnop > a.txt
git add a.txt
expect "a secret in the tree" secrets 1
git rm -q a.txt
expect "a secret only in the history" secrets 1

[[ $fail -eq 0 ]] && echo "seccheck/integration.sh: passed"
