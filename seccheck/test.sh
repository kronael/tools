#!/usr/bin/env bash
# The program against stub scanners in a temporary cache; integration.sh runs the real ones.
set -Euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
seccheck=$here/seccheck
pass=0
fail=0
ok() { pass=$((pass + 1)); }
bad() { fail=$((fail + 1)); echo "FAIL: $1" >&2; }
eq() { if [[ "$2" = "$3" ]]; then ok; else bad "$1: got [$2] want [$3]"; fi; }

tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export XDG_CACHE_HOME=$tmp/cache
export GIT_CONFIG_GLOBAL=/dev/null
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
cache=$XDG_CACHE_HOME/seccheck
mkdir -p "$cache" "$tmp/bin"

# stub CHECK RC: the scanner of CHECK prints its directory and arguments and exits RC.
stub() {
    local version
    version=$(grep -oE "^(scanners=')?$1\|[^|]+" "$seccheck" | cut -d'|' -f2)
    printf '#!/bin/sh\necho "%s: $PWD $*"\nexit %s\n' "$1" "$2" > "$cache/$1-$version"
    chmod 755 "$cache/$1-$version"
}
stubs() { stub secrets "$1"; stub workflows "$2"; stub deps "$3"; }
run() { (cd "$repo/sub" && "$seccheck" "$@") > "$tmp/out" 2>&1; echo $?; }

repo=$tmp/repo
git init -q "$repo"
mkdir -p "$repo/.github/workflows" "$repo/sub"
git -C "$repo" commit -q --allow-empty -m one

stubs 0 0 0
eq "clean repository" "$(run)" 0
eq "every check runs" "$(grep -c '^== ' "$tmp/out")" 3
eq "a check runs from the repository root" "$(grep -c "^deps: $repo " "$tmp/out")" 1
eq "one named check" "$(run deps; grep '^== ' "$tmp/out")" $'0\n== deps'

stubs 1 0 0
eq "a finding exits 1" "$(run)" 1
eq "the checks after a finding still run" "$(grep -c '^== ' "$tmp/out")" 3
for code in 11 12 13 14
do
    stubs 0 "$code" 0
    eq "zizmor severity exit $code is a finding" "$(run)" 1
done
stubs 0 1 0
eq "zizmor exit 1 is its own failure" "$(run workflows)" 2
stubs 1 0 127
eq "a scanner failure beats a finding" "$(run)" 2
stubs 0 0 128
eq "a repository without manifests is clean" "$(run)" 0
touch "$repo/sub/uv.lock"
git -C "$repo" add sub/uv.lock
eq "a tracked lock file the scanner did not read" "$(run deps)" 2
git -C "$repo" rm -q --cached sub/uv.lock

stubs 0 0 0
run deps > /dev/null
eq "no config option without the file" "$(grep -c -- --config "$tmp/out")" 0
touch "$repo/osv-scanner.toml"
run deps > /dev/null
eq "the root osv-scanner.toml applies" "$(grep -c -- '--config osv-scanner.toml' "$tmp/out")" 1

stubs 0 13 0
mv "$repo/.github" "$repo/github"
eq "no .github skips the workflow check" "$(run workflows)" 0
mv "$repo/github" "$repo/.github"

eq "an unknown check runs nothing" "$(run deps nope; grep -c '^== ' "$tmp/out")" $'2\n0'
eq "help" "$(run --help)" 0
eq "outside a repository" "$(cd "$tmp" && "$seccheck" > /dev/null 2>&1; echo $?)" 2

git -C "$repo" commit -q --allow-empty -m two
git clone -q --depth 1 "file://$repo" "$tmp/shallow"
eq "a shallow clone cannot prove its history" \
    "$(cd "$tmp/shallow" && "$seccheck" secrets > /dev/null 2>&1; echo $?)" 2

# curl writes a file whose sha256 is not the pinned one
printf '#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done\necho other > "$2"\n' > "$tmp/bin/curl"
chmod 755 "$tmp/bin/curl"
eq "a download with another sha256 fails" \
    "$(PATH=$tmp/bin:$PATH XDG_CACHE_HOME=$tmp/fresh run deps; grep -c 'sha256 differs' "$tmp/out")" $'2\n1'
eq "and leaves nothing in the cache" "$(find "$tmp/fresh" -type f | wc -l)" 0
# a scanner whose download matches its pin
printf '#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done\necho "exit 0" > "$2"\n' > "$tmp/bin/curl"
sum=$(echo "exit 0" | sha256sum | cut -d' ' -f1)
sed -E "s/^(deps\|[^|]+\|)[0-9a-f]+/\1$sum/" "$seccheck" > "$tmp/pinned"
eq "a first download runs" \
    "$(cd "$repo" && PATH=$tmp/bin:$PATH XDG_CACHE_HOME=$tmp/first bash "$tmp/pinned" deps 2>&1; echo $?)" $'== deps\n0'
eq "and leaves only the scanner in the cache" "$(ls "$tmp/first/seccheck")" "$(ls "$cache" | grep ^deps)"
printf '#!/bin/sh\nexit 22\n' > "$tmp/bin/curl"
eq "a failed download fails" "$(PATH=$tmp/bin:$PATH XDG_CACHE_HOME=$tmp/fresh run)" 2
eq "and the other checks still run" "$(grep -c '^== ' "$tmp/out")" 3

echo "seccheck/test.sh: $pass passed, $fail failed"
[[ $fail -eq 0 ]]
