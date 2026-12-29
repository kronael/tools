#!/usr/bin/env bash
set -Euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
dispatch=$here/dispatch
pass=0
fail=0
ok() { pass=$((pass + 1)); }
bad() { fail=$((fail + 1)); echo "FAIL: $1" >&2; }
eq() { if [[ "$2" = "$3" ]]; then ok; else bad "$1: got [$2] want [$3]"; fi; }

tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/home" "$tmp/stub" "$tmp/work"
export HOME=$tmp/home

for command in claude codex agy
do
    printf '#!/bin/sh\necho "%s $PWD $*"\n' "$command" > "$tmp/stub/$command"
    chmod +x "$tmp/stub/$command"
done
export PATH=$tmp/stub:$PATH
unset CLAUDE_CODE_SESSION_ID

make -C "$here" install PREFIX="$HOME/.local/bin" > "$tmp/install.log"
bin=$HOME/.local/bin

eq "script installed" "$(test -x "$bin/dispatch" && echo yes)" yes
eq "neon symlink" "$(readlink "$bin/neon")" dispatch
eq "claude not shadowed" "$(test -e "$bin/claude" && echo yes || echo no)" no
eq "codex not shadowed" "$(test -e "$bin/codex" && echo yes || echo no)" no
eq "link per other name" "$(find "$bin" -type l | wc -l)" 11

out=$("$bin/neon")
eq "default options" "$out" "agy $PWD --model gemini-4-neon-high"
out=$("$bin/agents")
eq "two command words" "$out" "claude $PWD agents --model claude-opus-5-6 --effort high"
out=$("$bin/gpt" -p hi)
eq "codex options and args" "$out" "codex $PWD -m gpt-6.3-astra -c model_reasoning_effort=high -p hi"

out=$("$bin/opus" "$tmp/work" -p hi)
eq "cd into dir and drop it" "$out" "claude $tmp/work --model claude-opus-5-6 --effort high -p hi"
out=$("$bin/opus" "$tmp/absent" -p hi)
eq "missing dir stays an argument" "$out" "claude $PWD --model claude-opus-5-6 --effort high $tmp/absent -p hi"

out=$("$bin/opus" --model x)
eq "--model replaces options" "$out" "claude $PWD --model x"
out=$("$bin/gpt" "$tmp/work" -m x)
eq "-m replaces options after dir" "$out" "codex $tmp/work -m x"
out=$("$bin/sonnet" --model=x)
eq "--model= replaces options" "$out" "claude $PWD --model=x"
out=$("$bin/sonnet" -p "explain the -m flag")
eq "model flag inside a prompt keeps options" "$out" "claude $PWD --model claude-sonnet-5-6 --effort high -p explain the -m flag"
out=$("$bin/opus" -m x)
eq "-m keeps claude options" "$out" "claude $PWD --model claude-opus-5-6 --effort high -m x"
out=$("$bin/gpt" -m=x)
eq "-m= replaces codex options" "$out" "codex $PWD -m=x"
out=$("$bin/gpt" -mx)
eq "attached -m replaces codex options" "$out" "codex $PWD -mx"
out=$("$bin/opus" -- --model x)
eq "a --model after -- keeps options" "$out" "claude $PWD --model claude-opus-5-6 --effort high -- --model x"
printf '#!/bin/sh\necho "kvs $*"\n' > "$tmp/stub/kvs"
chmod +x "$tmp/stub/kvs"
slot() { CLAUDE_CODE_SESSION_ID=s1 "$bin/dispatch" "$@" | sed 's/ -n -- .*//'; }
eq "a headless opus takes a judgment slot" "$(slot opus -p hi)" "kvs -g lock worker-s1-judgment -c 2"
eq "a headless helium takes an implementation slot" "$(slot helium -p hi)" "kvs -g lock worker-s1-implementation -c 4"
eq "a headless sonnet at effort low takes a lightweight slot" "$(slot sonnet -p hi --effort low)" "kvs -g lock worker-s1-lightweight -c 4"
eq "a headless sonnet with --effort=low takes a lightweight slot" "$(slot sonnet -p hi --effort=low)" "kvs -g lock worker-s1-lightweight -c 4"
eq "a headless helium-low takes a lightweight slot" "$(slot helium -p hi --model gemini-helium-low)" "kvs -g lock worker-s1-lightweight -c 4"
eq "codex exec takes the slot of its -m model" "$(slot codex exec -m gpt-6-luna hi)" "kvs -g lock worker-s1-lightweight -c 4"
eq "the slot follows --model=, not the name" "$(slot haiku --print --model=claude-fable-5-2 hi)" "kvs -g lock worker-s1-judgment -c 2"
eq "codex review is headless" "$(slot codex review --base x)" "kvs -g lock worker-s1-judgment -c 2"
eq "agy --prompt is headless" "$(slot neon --prompt hi)" "kvs -g lock worker-s1-judgment -c 2"
eq "an interactive run takes no slot" "$(slot opus)" "claude $PWD --model claude-opus-5-6 --effort high"
eq "a -p after -- takes no slot" "$(slot opus -- -p)" "claude $PWD --model claude-opus-5-6 --effort high -- -p"
eq "codex exec --help takes no slot" "$(slot codex exec --help)" "codex $PWD -m gpt-6.2-sol -c model_reasoning_effort=high exec --help"
eq "codex exec -h takes no slot" "$(slot codex exec -h)" "codex $PWD -m gpt-6.2-sol -c model_reasoning_effort=high exec -h"
eq "a --help after -- still takes a slot" "$(slot codex exec -- --help)" "kvs -g lock worker-s1-judgment -c 2"
eq "a slot keeps the command" "$(CLAUDE_CODE_SESSION_ID=s1 "$bin/gpt" exec "a b" | sed 's/.* -n -- //')" "codex -m gpt-6.3-astra -c model_reasoning_effort=high exec a b"
mkdir "$tmp/stub_nokvs"
cp "$tmp/stub/claude" "$tmp/stub_nokvs/claude"
nokvs_path="$tmp/stub_nokvs:$(printf '%s' "$PATH" | tr ':' '\n' | while read -r d; do [[ -x "$d/kvs" ]] || printf '%s:' "$d"; done | sed 's/:$//')"
out=$(PATH=$nokvs_path CLAUDE_CODE_SESSION_ID=s1 "$bin/opus" -p hi 2>"$tmp/nokvs.err" || true)
eq "without kvs the worker still runs" "$out" "claude $PWD --model claude-opus-5-6 --effort high -p hi"
eq "without kvs it prints one warning" "$(cat "$tmp/nokvs.err")" "dispatch: kvs is not on PATH, so no worker limit holds"
printf '#!/bin/sh\n' > "$tmp/foreign"
mkdir "$tmp/held"
install -m 755 "$tmp/foreign" "$tmp/held/dispatch"
eq "install refuses a foreign dispatch" "$(make -C "$here" install PREFIX="$tmp/held" >/dev/null 2>&1; echo $?)" 2
eq "install keeps the foreign dispatch" "$(cmp -s "$tmp/foreign" "$tmp/held/dispatch" && echo kept)" kept
make -C "$here" clean PREFIX="$tmp/held" >/dev/null 2>&1
eq "clean keeps a foreign dispatch" "$(cmp -s "$tmp/foreign" "$tmp/held/dispatch" && echo kept)" kept
mkdir "$tmp/dangling"
ln -s "$tmp/gone" "$tmp/dangling/dispatch"
eq "install refuses a dangling dispatch link" "$(make -C "$here" install PREFIX="$tmp/dangling" >/dev/null 2>&1; echo $?)" 2
eq "install keeps the dangling link" "$(readlink "$tmp/dangling/dispatch")" "$tmp/gone"
mkdir "$tmp/own"
make -C "$here" install PREFIX="$tmp/own" >/dev/null
ln -s dispatch "$tmp/own/my-model"
make -C "$here" clean PREFIX="$tmp/own" >/dev/null
eq "clean keeps a link it did not make" "$(readlink "$tmp/own/my-model")" dispatch
eq "clean removes its own links" "$(find "$tmp/own" -name neon | wc -l)" 0
mkdir "$tmp/skipped"
ln -s dispatch "$tmp/skipped/claude"
ln -s "$tmp/skipped/dispatch" "$tmp/skipped/neon"
make -C "$here" install PREFIX="$tmp/skipped" >/dev/null 2>&1
make -C "$here" clean PREFIX="$tmp/skipped" >/dev/null 2>&1
eq "clean keeps a command-named link" "$(readlink "$tmp/skipped/claude")" dispatch
eq "clean keeps a link install skipped" "$(readlink "$tmp/skipped/neon")" "$tmp/skipped/dispatch"
mkdir "$tmp/noexec"
make -C "$here" install PREFIX="$tmp/noexec" >/dev/null
chmod -x "$tmp/noexec/dispatch"
make -C "$here" clean PREFIX="$tmp/noexec" >/dev/null 2>&1
eq "clean removes links of a dispatch that cannot run" "$(find "$tmp/noexec" -type l | wc -l)" 0
mkdir -p "$tmp/other/work" "$tmp/here/work"
out=$(cd "$tmp/here" && CDPATH="$tmp/other" "$bin/neon" work)
eq "relative dir ignores CDPATH" "$out" "agy $tmp/here/work --model gemini-4-neon-high"
mkdir "$tmp/taken"
printf '#!/bin/sh\n' > "$tmp/taken/gpt"
install -m 755 "$dispatch" "$tmp/taken/dispatch"
"$tmp/taken/dispatch" install > /dev/null 2>&1
eq "install skips a path something else holds" "$(test -L "$tmp/taken/gpt" && echo link || echo file)" file
eq "install still links the rest" "$(readlink "$tmp/taken/neon")" dispatch

tab=$'\t'
eq "models one row" "$("$bin/dispatch" models agents)" "agents${tab}claude agents${tab}--model claude-opus-5-6 --effort high"
eq "models rows in asked order" "$("$bin/dispatch" models neon claude | cut -f1 | paste -sd,)" neon,claude
eq "models unknown fails" "$("$bin/dispatch" models opus nope >/dev/null 2>&1; echo $?)" 1
eq "models unknown says so" "$("$bin/dispatch" models nope 2>&1)" "dispatch: unknown model: nope"
eq "models count" "$("$bin/dispatch" models | wc -l)" 13
eq "models first" "$("$bin/dispatch" models | head -1 | cut -f1)" claude
eq "models three fields" "$("$bin/dispatch" models | awk -F'\t' 'NF != 3' | wc -l)" 0
out=$("$bin/dispatch" neon "$tmp/work" -p hi)
eq "dispatch runs a model" "$out" "agy $tmp/work --model gemini-4-neon-high -p hi"
eq "dispatch unknown model fails" "$("$bin/dispatch" nope >/dev/null 2>&1; echo $?)" 1
eq "help prints usage" "$("$bin/dispatch" --help | head -1)" Usage:
eq "no args is a usage error" "$("$bin/dispatch" >/dev/null 2>&1; echo $?)" 2

ln -s "$tmp/stub/claude" "$bin/foreign"
make -C "$here" clean PREFIX="$HOME/.local/bin" > "$tmp/clean.log"
eq "clean removes script" "$(test -e "$bin/dispatch" && echo yes || echo no)" no
eq "clean removes links" "$(test -e "$bin/neon" -o -L "$bin/neon" && echo yes || echo no)" no
eq "clean keeps foreign link" "$(test -L "$bin/foreign" && echo yes || echo no)" yes

echo "dispatch: $pass passed, $fail failed"
[[ $fail -eq 0 ]]
