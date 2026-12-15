#!/bin/bash
set -u

stub=$(mktemp -d /tmp/diskclean-stubs.XXXXXXXX)
work=$(mktemp -d /tmp/diskclean-test.XXXXXXXX)
trap 'chmod -R u+w -- "$work"; rm -rf -- "$stub" "$work"' EXIT
PATH=$stub:$PATH
export HOME=$work
export record=$stub
unset RUSTUP_HOME XDG_CACHE_HOME
fail=0

check() {
    local name=$1
    shift
    if "$@"
    then
        echo "ok   $name"
    else
        echo "FAIL $name"
        fail=1
    fi
}
has() { [[ $2 == *"$1"* ]]; }
lacks() { [[ $2 != *"$1"* ]]; }

for cmd in pnpm bun uv pip pre-commit yay qemubox go docker
do
    cat > "$stub/$cmd" <<'EOF'
#!/bin/sh
cmd=${0##*/}
echo "stub $cmd $*"
[ "$cmd" != "${FAIL_PRUNE:-}" ]
EOF
done
cat > "$stub/git" <<'EOF'
#!/bin/sh
case " $* " in
    *" worktree remove "*) printf '%s\n' "$@" >> "$record/worktree-remove" ;;
    *" --ignored"*) printf '%s\n' "$*" >> "$record/ignored-checks" ;;
esac
case " $* " in
    *" status "*) printf '%s\n' "$*" >> "$record/status-calls" ;;
esac
exec /usr/bin/git "$@"
EOF
cat > "$stub/find" <<'EOF'
#!/bin/sh
[ -z "${FIND_LOG:-}" ] || printf '%s\t%s\n' "$1" "$*" >> "$FIND_LOG"
exec /usr/bin/find "$@"
EOF
cat > "$stub/mktemp" <<'EOF'
#!/bin/sh
[ -z "${MKTEMP_LOG:-}" ] || echo "$*" >> "$MKTEMP_LOG"
exec /usr/bin/mktemp "$@"
EOF
cat > "$stub/awk" <<'EOF'
#!/bin/bash
if [[ ${!#} == /proc/self/mountinfo && -n ${MOUNTINFO:-} ]]
then
    set -- "${@:1:$#-1}" "$MOUNTINFO"
fi
exec /usr/bin/awk "$@"
EOF
printf '#!/bin/sh\ntouch "$record/du-called"\nexit 1\n' > "$stub/du"
printf '#!/bin/sh\nexit 0\n' > "$stub/df"
printf '#!/bin/sh\necho "${MNT_OPTS:-rw,relatime}"\n' > "$stub/findmnt"
age_tree() {
    find "$1" -exec touch -h -d "@$(( $(date +%s) - $2 * 86400 ))" {} +
}
cat > "$stub/mountpoint" <<'EOF'
#!/bin/sh
for last; do :; done
[ "$last" = "${MOUNTED:-}" ] || exit 32
EOF
cat > "$stub/rustup" <<'EOF'
#!/bin/sh
case "$*" in
    "toolchain list")
        printf '%s\n' "$CARGO_HOME" > "$record/rustup-cargo"
        printf '%s\n' 'stable-x86_64-unknown-linux-gnu (default)' \
            1.82.0-x86_64-unknown-linux-gnu \
            1.83.0-x86_64-unknown-linux-gnu \
            '1.84.0-x86_64-unknown-linux-gnu (default)' \
            1.89.0-sbpf-x \
            nightly-x86_64-unknown-linux-gnu solana
        exit "${RUSTUP_LIST_STATUS:-0}" ;;
    "toolchain uninstall "*) shift 2; printf '%s\n' "$@" >> "$record/uninstalls" ;;
esac
EOF
chmod +x "$stub"/*

check "help" has "usage: diskclean" "$(./diskclean -h)"
./diskclean --help >/dev/null
check "help exits 0" test $? = 0
check "unknown option" has "Unknown option: -x" "$(./diskclean -x 2>&1)"
./diskclean -x >/dev/null 2>&1
check "unknown option exits 2" test $? = 2
check "level 3 is gone" has "Unknown option: -3" "$(./diskclean -3 2>&1)"
check "missing option argument" has "Option needs an argument: -k" \
    "$(./diskclean -k 2>&1)"
check "missing dir" has "Not a directory" "$(./diskclean "$work/nope" 2>&1)"
./diskclean "$work/nope" >/dev/null 2>&1
check "missing dir exits 2" test $? = 2

out=$(./diskclean -k list)
for kind in node_modules target pnpm-store next venv pycache toolcache gomod worktree \
    rustup platform-tools pipenv browsers prunes
do
    check "kinds table lists $kind" has " $kind " "$out"
done
check "kinds table shows levels" has "2 rustup" "$out"
check "bogus kind" has "Unknown kind: bogus" "$(./diskclean -k bogus 2>&1)"
./diskclean -k target,bogus >/dev/null 2>&1
check "bogus kind exits 2" test $? = 2
./diskclean -k target,rustup "$work" >/dev/null 2>&1 </dev/null
check "known kinds accepted" test $? = 0

for bad in -d10x -d -d1d2 -d18446744073709551616d
do
    ./diskclean "$bad" "$work" >/dev/null 2>&1
    check "bad value $bad exits 2" test $? = 2
done
check "bad age message" has "Bad age: 10x" "$(./diskclean -d 10x 2>&1)"
for good in "-d 30d" "-d 8w" "-d 6m" "-d 1y" "-d 30" "-1" "-2"
do
    read -ra args <<< "$good"
    ./diskclean "${args[@]}" "$work" >/dev/null 2>&1 </dev/null
    check "accepts $good" test $? = 0
done

check "nothing found" has "level 1: 0 removed" "$(./diskclean "$work")"
check "-f is gone" has "Unknown option: -f" "$(./diskclean -f 2>&1)"

mkdir -p "$work/app/node_modules/x" "$work/crate/target/debug" \
    "$work/crate/target/deploy" "$work/loose/target/keep" \
    "$work/.bun/install/node_modules" "$work/untagged/target/debug" \
    "$work/proj/.pr1/target/debug" "$work/proj/.pr1/node_modules" \
    "$work/nest/node_modules/inner/node_modules" "$work/deep/a/ok/b/node_modules"
touch "$work/app/package.json" "$work/crate/Cargo.toml" \
    "$work/crate/target/deploy/k.json" "$work/.bun/install/package.json" \
    "$work/crate/target/CACHEDIR.TAG" "$work/untagged/Cargo.toml" \
    "$work/proj/.pr1/Cargo.toml" "$work/proj/.pr1/target/CACHEDIR.TAG" \
    "$work/nest/package.json" "$work/nest/node_modules/inner/package.json" \
    "$work/deep/a/ok/b/package.json"

git init -q "$work/deep/a"
for dir in .git .claude .codex .agents .diary specs plans docs
do
    mkdir -p "$work/deep/a/$dir/b/node_modules" "$work/deep/a/$dir/c/target"
    touch "$work/deep/a/$dir/b/package.json" "$work/deep/a/$dir/c/Cargo.toml" \
        "$work/deep/a/$dir/c/target/CACHEDIR.TAG"
done
age_tree "$work" 400

out=$(./diskclean </dev/null)
check "defaults to home" has app/node_modules "$out"
check "lists node_modules" has app/node_modules "$out"
check "lists target" has crate/target "$out"
check "lists worktree target" has proj/.pr1/target "$out"
check "skips node_modules without package.json" lacks proj/.pr1/node_modules \
    "$out"
check "skips target without Cargo.toml" lacks loose "$out"
check "skips hidden dirs under home" lacks .bun "$out"
check "does not list target without tag" lacks untagged/target "${out%%kept:*}"
check "reports target without tag" \
    has "kept: 1 target without CACHEDIR.TAG (untagged/target)" "$out"
check "nested node_modules is not a row" lacks nest/node_modules/inner "$out"
check "lists nest once" has nest/node_modules "$out"
check "lists project under deep dirs" has deep/a/ok/b/node_modules "$out"
for dir in .git .claude .codex .agents .diary specs plans docs
do
    check "never enters $dir" lacks "a/$dir/" "$out"
done
check "a row is age, kind and path" \
    test -n "$(grep -E '^ +400d +target +crate/target$' <<< "$out")"
check "level 1 runs no prunes" lacks "stub " "$out"
check "removes node_modules" test ! -e "$work/app/node_modules"
check "keeps the project beside node_modules" test -f "$work/app/package.json"
check "reports what was removed" has "level 1: 5 removed" "$out"
check "empties target" test ! -e "$work/crate/target/debug"
check "keeps target/deploy" test -f "$work/crate/target/deploy/k.json"
check "keeps target without Cargo.toml" test -d "$work/loose/target/keep"
check "keeps hidden dirs" test -d "$work/.bun/install/node_modules"
check "keeps untagged target" test -d "$work/untagged/target/debug"
check "empties worktree target" test ! -e "$work/proj/.pr1/target/debug"
for dir in .git .claude .codex .agents .diary specs plans docs
do
    check "keeps $dir contents" test -d "$work/deep/a/$dir/b/node_modules" \
        -a -d "$work/deep/a/$dir/c/target"
done
out=$(./diskclean "$work/.bun/install" 2>&1)
check "root inside a tool home is refused" \
    has "Refusing a root inside a hidden dir under home" "$out"
./diskclean "$work/.bun" >/dev/null 2>&1
check "root equal to a tool home exits 2" test $? = 2
for dir in .git .claude .codex .agents .diary specs plans docs
do
    ./diskclean "$work/deep/a/$dir" >/dev/null 2>&1
    check "root equal to $dir exits 2" test $? = 2
    out=$(./diskclean "$work/deep/a/$dir/b" 2>&1)
    check "root under $dir is refused" has "Refusing a root inside $dir" "$out"
done
ln -s "$work/.bun/install" "$work/toolhome-link"
./diskclean "$work/toolhome-link" >/dev/null 2>&1
check "symlinked root is resolved before the hidden check" test $? = 2
ln -s "$work/deep/a/ok" "$work/ok-link"
mkdir -p "$work/deep/a/ok/b/node_modules"
age_tree "$work/deep/a/ok" 400
out=$(./diskclean "$work/ok-link")
check "symlinked root is searched resolved" has deep/a/ok/b/node_modules "$out"
rm -- "$work/toolhome-link" "$work/ok-link"

tc=$work/.rustup/toolchains
mkdir -p "$work/l2/node_modules" "$work/linked-tools/bin" "$work/pinproj"
touch "$work/linked-tools/bin/rustc"
for name in 1.82.0 1.83.0 1.84.0 stable nightly
do
    mkdir -p "$tc/$name-x86_64-unknown-linux-gnu/bin"
    touch "$tc/$name-x86_64-unknown-linux-gnu/bin/rustc"
done
mkdir -p "$tc/1.85.0-x86_64-unknown-linux-gnu"
touch "$work/l2/package.json"
ln -s "$work/linked-tools" "$tc/1.89.0-sbpf-x"
printf '[toolchain]\nchannel = "1.83.0"\n' > "$work/pinproj/rust-toolchain.toml"
age_tree "$work/.rustup" 400

check "level 1 alone runs no prunes" lacks "stub " "$(./diskclean -1 "$work")"
check "level 1 leaves toolchains" test ! -s "$record/uninstalls"

out=$(./diskclean -2 -k rustup "$work")
check "lists numbered toolchains" has 1.82.0-x86_64-unknown-linux-gnu "$out"
check "uninstalls only the unused numbered toolchain" \
    diff -u <(echo 1.82.0-x86_64-unknown-linux-gnu) "$record/uninstalls"
check "ignores a toolchain without bin/rustc" lacks 1.85.0 "$out"
check "names the pin" has "pinned by pinproj" "$out"
check "names the default" has "default or active" "$out"
check "names the link" has "1 symlink" "$out"
check "-k rustup runs no prunes" lacks "stub qemubox prune" "$out"

: > "$record/uninstalls"
mkdir "$work/pinproj/closed"
chmod 000 "$work/pinproj/closed"
out=$(./diskclean -2 -k rustup "$work/pinproj" 2>/dev/null)
chmod 755 "$work/pinproj/closed"
check "failed pin walk keeps every toolchain" test ! -s "$record/uninstalls"
check "reports failed pin walk" has "pin scan failed" "$out"
: > "$record/uninstalls"
out=$(RUSTUP_LIST_STATUS=1 ./diskclean -2 -k rustup "$work")
check "failed toolchain list keeps every toolchain" test ! -s "$record/uninstalls"
check "reports failed toolchain list" has "toolchain list failed" "$out"

pinroot=$work/pin-test
mkdir -p "$pinroot/project/node_modules"
touch "$pinroot/project/package.json"
printf "[toolchain]\nchannel = '1.82.0'\n" > "$pinroot/rust-toolchain.toml"
: > "$record/uninstalls"
out=$(FIND_LOG=$record/walks ./diskclean -2 "$pinroot")
check "one discovery walk removes caches and collects pins" \
    test "$(grep -Fc "$pinroot"$'\t' "$record/walks")" = 1
check "combined walk removes the cache" test ! -d "$pinroot/project/node_modules"
check "single quoted TOML pin keeps its toolchain" \
    diff -u <(echo 1.83.0-x86_64-unknown-linux-gnu) "$record/uninstalls"
printf '[toolchain]\ncomponents = ["rustfmt"]\n' > "$pinroot/rust-toolchain.toml"
: > "$record/uninstalls"
out=$(./diskclean -2 "$pinroot")
check "pin without a channel keeps all numbered toolchains" test ! -s "$record/uninstalls"
check "rustup gets a disposable CARGO_HOME" \
    test -n "$(cat "$record/rustup-cargo")" -a ! -e "$(cat "$record/rustup-cargo")"
rm -- "$pinroot/rust-toolchain.toml"
out=$(MKTEMP_LOG=$record/scratch ./diskclean "$pinroot")
out=$(MKTEMP_LOG=$record/scratch ./diskclean -2 -k browsers "$pinroot")
check "only rustup needs scratch space" test ! -s "$record/scratch"

out=$(RUSTUP_HOME=$work/elsewhere ./diskclean -2 -k rustup "$work")
check "honours RUSTUP_HOME" has "level 2: 0 removed" "$out"

out=$(./diskclean -2 -k prunes "$work" </dev/null)
for prune in "pnpm store prune" "bun pm cache rm" "uv cache prune" \
    "pip cache purge" "pre-commit gc" "yay -Sc" "go clean -cache" \
    "go clean -modcache" "docker image prune -a -f" "docker builder prune -f" \
    "qemubox prune"
do
    check "runs $prune" has "stub $prune" "$out"
done
check "removes no docker volume" lacks "volume rm" "$out"
check "yay runs without a prompt" has "stub yay -Sc --noconfirm" "$out"
out=$(FAIL_PRUNE=pnpm ./diskclean -2 -k prunes "$work" 2>&1)
check "failed prune exits 1" test $? = 1
check "runs the last prune after the first fails" has "stub qemubox prune" "$out"

mk_node() {
    mkdir -p "$1/node_modules/x"
    touch "$1/package.json"
    age_tree "$1" 400
}

mk_crate() {
    mkdir -p "$1/target/debug"
    touch "$1/Cargo.toml" "$1/target/CACHEDIR.TAG" "$1/target/debug/obj"
    age_tree "$1" 400
}

mk_node "$work/ask/b"
out=$(./diskclean "$work/ask" </dev/null 2>&1)
check "the default prints what it removed" has ask/b/node_modules "$out"
check "the default never prompts" lacks "[y/N]" "$out"
check "the default removes" test ! -e "$work/ask/b/node_modules"
check "the default runs no prunes" lacks "stub " "$out"

mk_node "$work/lines/app"
mkdir "$work/lines"$'\n'
ln -s "$work/lines"$'\n' "$stub/newline-link"
for dir in "$work/lines"$'\n' "$stub/newline-link"
do
    ./diskclean "$dir" >/dev/null 2>&1
    check "root ending in newline exits 2" test $? = 2
done
check "newline root preserves its sibling" test -d "$work/lines/app/node_modules"

mk_node "$work/name-file"
touch "$work/name-file/target"
out=$(./diskclean "$work/name-file")
check "a regular file named target counts as project activity" test -d "$work/name-file/node_modules"

mk_node "$work/bind-source/project"
mk_node "$work/bind-root/local"
bindpoint="$work/bind-root/bind [a]*"
mkdir "$bindpoint"
if unshare -Urm bash -c 'mount --bind "$1" "$2"' -- "$work/bind-source" "$bindpoint" 2>/dev/null
then
    unshare -Urm bash -ec 'mount --bind "$1" "$2"; ./diskclean "$3"' \
        -- "$work/bind-source" "$bindpoint" "$work/bind-root" >/dev/null
    check "bind mount discovery succeeds" test $? = 0
    check "same-device bind hides its source cache" test -d "$work/bind-source/project/node_modules"
    check "same-device bind leaves siblings eligible" test ! -d "$work/bind-root/local/node_modules"
else
    echo "skip: bind mount fixture needs mount namespace permission"
fi

mk_node "$work/mounted"
export MOUNTED=$work/mounted/node_modules
out=$(./diskclean "$work/mounted")
unset MOUNTED
check "mount point is kept" has "kept: 1 mount point (mounted/node_modules)" "$out"
check "mount point is not removed" test -d "$work/mounted/node_modules/x"

mountdir="$work/"'back\test/node_modules'
mk_node "${mountdir%/*}"
printf '1 0 0:1 / %s/sub rw - tmpfs tmpfs rw\n' "${mountdir//\\/\\134}" > "$stub/mountinfo"
out=$(MOUNTINFO=$stub/mountinfo ./diskclean "${mountdir%/*}")
check "mount under a literal backslash path is reported" has "holds a mount" "$out"
check "mount under a literal backslash path is kept" test -d "$mountdir/x"
mk_node "$work/no-mountinfo"
out=$(MOUNTINFO=$stub/missing ./diskclean "$work/no-mountinfo" 2>/dev/null)
check "unreadable mountinfo keeps the cache" test -d "$work/no-mountinfo/node_modules"

mk_node "$work/holder"
mkdir "$work/holder/node_modules/.git"
age_tree "$work/holder" 400
out=$(./diskclean "$work/holder")
check "node_modules holding .git is kept" \
    has "kept: 1 holds .git (holder/node_modules)" "$out"
check "node_modules holding .git is not removed" \
    test -d "$work/holder/node_modules/x"

mk_crate "$work/clone"
mkdir "$work/clone/target/.git"
age_tree "$work/clone" 400
out=$(./diskclean "$work/clone")
check "target holding .git is kept" \
    has "kept: 1 holds .git (clone/target)" "$out"
check "target holding .git is not removed" test -f "$work/clone/target/debug/obj"

mk_node "$work/deepgit"
mkdir -p "$work/deepgit/node_modules/x/wt"
printf 'gitdir: /elsewhere\n' > "$work/deepgit/node_modules/x/wt/.git"
age_tree "$work/deepgit" 400
out=$(./diskclean "$work/deepgit")
check "node_modules with a nested checkout is kept" \
    has "kept: 1 holds .git (deepgit/node_modules)" "$out"
check "node_modules with a nested checkout is not removed" \
    test -f "$work/deepgit/node_modules/x/wt/.git"

mk_node "$work/tab"$'\t'"name"
out=$(./diskclean "$work/tab"$'\t'"name" 2>&1)
check "a tab in a path removes the right dir" \
    test ! -e "$work/tab"$'\t'"name/node_modules" -a -f "$work/tab"$'\t'"name/package.json"

mk_node "$work/octal"
age_tree "$work/octal" 9
out=$(./diskclean -d 010d "$work/octal")
check "-d 010d means ten days" lacks octal/node_modules "${out%%kept:*}"

mk_node "$work/unread/a"
mk_node "$work/unread/b"
mkdir -p "$work/unread/a/node_modules/x/closed"
age_tree "$work/unread" 400
chmod 000 "$work/unread/a/node_modules/x/closed"
out=$(./diskclean "$work/unread" 2>/dev/null)
status=$?
chmod 755 "$work/unread/a/node_modules/x/closed"
check "unreadable candidate is counted" \
    has "kept: 1 unreadable (unread/a/node_modules)" "$out"
check "unreadable candidate is not listed" lacks unread/a "${out%%kept:*}"
check "readable candidate is still removed" test ! -e "$work/unread/b/node_modules"
check "unreadable candidate is not removed" test -d "$work/unread/a/node_modules"
check "unreadable candidate is not a failure" test "$status" = 0

mk_node "$work/partial/app"
mkdir "$work/partial/closed"
chmod 000 "$work/partial/closed"
out=$(./diskclean -k node_modules "$work/partial" 2>&1)
status=$?
chmod 755 "$work/partial/closed"
check "partial scan exits 1" test "$status" = 1
check "reports a partial scan" has "scan was partial" "$out"
check "partial scan removes the readable cache" test ! -e "$work/partial/app/node_modules"

mkdir -p "$work/onlyunread/node_modules/closed"
touch "$work/onlyunread/package.json"
chmod 000 "$work/onlyunread/node_modules/closed"
out=$(./diskclean "$work/onlyunread" 2>&1)
chmod 755 "$work/onlyunread/node_modules/closed"
check "no candidates removes nothing" has "level 1: 0 removed" "$out"
check "no candidates runs no prunes" lacks "stub " "$out"

mk_node "$work/fail/a"
mk_node "$work/fail/b"
touch "$work/fail/a/node_modules/x/y"
age_tree "$work/fail/a" 400
chmod 500 "$work/fail/a/node_modules/x"
out=$(./diskclean "$work/fail" 2>&1)
status=$?
chmod 755 "$work/fail/a/node_modules/x"
check "failed rm is reported" has "Failed: $work/fail/a/node_modules" "$out"
check "failed rm exits 1" test "$status" = 1
check "run continues after a failed rm" test ! -e "$work/fail/b/node_modules"

rmstub=$(mktemp -d "$stub/rm.XXXXXXXX")
printf '#!/bin/sh\necho "$*" >> "%s/rm.log"\nexec /bin/rm "$@"\n' \
    "$rmstub" > "$rmstub/rm"
chmod +x "$rmstub/rm"
mk_node "$work/mnt/a"
mk_node "$work/mnt/b"
age_tree "$work/mnt" 400
out=$(PATH=$rmstub:$PATH ./diskclean "$work/mnt" 2>&1)
check "removal runs rm within one filesystem" \
    test "$(grep -c -- '-rf --one-file-system' "$rmstub/rm.log")" = 2
rm -- "$rmstub/rm" "$rmstub/rm.log"
rmdir -- "$rmstub"

mk_aged() {
    mk_node "$1"
    touch "$1/node_modules/x/file"
    age_tree "$1" "$2"
}

all_three="lu/a/node_modules lu/b/node_modules lu/c/node_modules "
order_of() {
    grep -oE 'lu/[abc]/node_modules' <<< "$1" | sort | tr '\n' ' '
}

# Each run removes, so each one gets a fresh tree, printed as lu/.
lu_run() {
    local root
    root=$(mktemp -d "$work/luXXXXXX")
    mk_aged "$root/a" 400
    mk_aged "$root/b" 300
    mk_aged "$root/c" 0
    touch -a -d "@$(( $(date +%s) - 86400 ))" "$root/b/node_modules/x/file"
    ./diskclean "$@" "$root" | sed "s#${root#"$work"/}/#lu/#g"
}

out=$(lu_run)
check "default age lists the stale project" has lu/a/node_modules "$out"
check "default age hides the read project" lacks lu/b "$out"
check "default age hides the fresh project" lacks lu/c "$out"
check "default age counts what it hid" has "kept: 2 used within 30d" "$out"
check "header says atime is recorded" has "atime recorded: yes" "$out"
check "last use is the age in days" \
    test -n "$(grep -E '^ +400d +node_modules +lu/a/node_modules$' \
        <<< "$out")"

out=$(MNT_OPTS=rw,noatime lu_run)
check "noatime ignores reads" has lu/b/node_modules "$out"
check "noatime header" has "atime recorded: no" "$out"
check "noatime still hides the fresh project" lacks lu/c "$out"

out=$(lu_run -d 0)
check "relatime -d 0 lists all three" \
    test "$(order_of "$out")" = "$all_three"
out=$(MNT_OPTS=rw,noatime lu_run -d 0)
check "noatime -d 0 lists all three" \
    test "$(order_of "$out")" = "$all_three"
out=$(lu_run -d 0)
check "-d 0 hides nothing" lacks "kept:" "$out"

out=$(lu_run -d 350d)
check "-d filters by age" test "$(order_of "$out")" = "lu/a/node_modules "
out=$(MNT_OPTS=rw,noatime lu_run -d 100d)
check "-d under noatime keeps the unread ones" \
    test "$(order_of "$out")" = "lu/a/node_modules lu/b/node_modules "
out=$(lu_run -d 100)
check "-d bare number is days" test "$(order_of "$out")" = "lu/a/node_modules "

out=$(lu_run -2)
check "-2 also offers the recently used" \
    test "$(order_of "$out")" = "$all_three"

mk_node "$work/future"
touch -d tomorrow "$work/future/package.json"
out=$(./diskclean -d 0 "$work/future")
check "a future timestamp is clamped to 0d" \
    test -n "$(grep -E '^ +0d +node_modules +future/node_modules$' \
        <<< "$out")"

mk_node "$work/quiet"
touch "$work/quiet/package.json"
out=$(./diskclean "$work/quiet")
check "fresh source keeps an old node_modules" lacks quiet/node_modules "$out"
mk_node "$work/pull"
mkdir "$work/pull/.git"
touch "$work/pull/.git/FETCH_HEAD"
out=$(./diskclean "$work/pull")
check "a git fetch counts as use" lacks pull/node_modules "$out"

cache_tag="Signature: 8a477f597d28d172789f06886806bc55"
mk_files() {
    local file
    for file
    do
        mkdir -p "${file%/*}"
        touch "$file"
    done
}

k=$work/k
mk_files "$k/n/package.json" "$k/n/.next/package.json" "$k/n/.next/cache/x" \
    "$k/p/.pnpm-store/v3/files/ab/cd" "$k/v/.venv/pyvenv.cfg" \
    "$k/v/.venv/lib/__pycache__/m.pyc" "$k/v2/venv/pyvenv.cfg" \
    "$k/py/pyproject.toml" "$k/py/pkg/a.py" "$k/py/pkg/__pycache__/a.pyc" \
    "$k/py/pkg/sub/__pycache__/b.pyc" "$k/tc/pyproject.toml" \
    "$k/go/go.mod" "$k/go/gopath/pkg/mod/cache/download/x" \
    "$k/go/gopath/pkg/mod/github.com/a@v1/f.go"
mk_files "$k/dn/package.json" "$k/dn/.next/cache/x" \
    "$k/dp/.pnpm-store/v3/nofiles/x" "$k/dp/.pnpm-store/v3-decoy/files/x" \
    "$k/dpy/__pycache__/decoy.pyc/notes" "$k/dv/venv/bin/python" \
    "$k/dv/.venv/x" "$k/dv/venv/lib/__pycache__/m.pyc" \
    "$k/dpy/pyproject.toml" "$k/dpy/__pycache__/readme.txt" \
    "$k/dtc/pyproject.toml" "$k/dtc/.mypy_cache/x" "$k/dtc/.ruff_cache/y" \
    "$k/dg1/go.mod" "$k/dg1/pkg/mod/other/x" \
    "$k/dg2/pkg/mod/cache/download/x" \
    "$k/dd/package.json" "$k/dd/data/x" "$k/dd/cache/x" "$k/dd/.cache/x" \
    "$k/dd/build/x" "$k/dd/dist/x" "$k/dd/tmp/x" \
    "$k/cc/package.json" "$k/cc/.cache/ccache/0/CACHEDIR.TAG"
for dir in "$k/tc/.ruff_cache" "$k/tc/.pytest_cache" "$k/cc/.cache/ccache/0"
do
    mkdir -p "$dir"
    echo "$cache_tag" > "$dir/CACHEDIR.TAG"
done
echo "Signature: 0123456789abcdef" > "$k/dtc/.ruff_cache/CACHEDIR.TAG"
age_tree "$k" 400
chmod -R a-w "$k/go/gopath/pkg/mod"

kout=$(./diskclean "$k")
out=$kout
row() { grep -E "$1" <<< "$out"; }
check "lists next" test -n "$(row ' next +k/n/.next$')"
check "lists pnpm-store" test -n "$(row ' pnpm-store +k/p/.pnpm-store$')"
check "lists .venv" test -n "$(row ' venv +k/v/.venv$')"
check "lists venv" test -n "$(row ' venv +k/v2/venv$')"
check "lists each pycache" \
    test -n "$(row ' pycache +k/py/pkg/__pycache__$')" -a \
    -n "$(row ' pycache +k/py/pkg/sub/__pycache__$')"
check "lists each toolcache" \
    test -n "$(row ' toolcache +k/tc/\.ruff_cache$')" -a \
    -n "$(row ' toolcache +k/tc/\.pytest_cache$')"
check "lists gomod" test -n "$(row ' gomod +k/go/gopath/pkg/mod$')"
check "last use of a cache is its parent's" \
    test -n "$(row '^ +400d +pycache ')"
for decoy in dn dp dv dpy dtc dg1 dg2 dd cc
do
    check "lists nothing from decoy $decoy" lacks "k/$decoy" "$out"
done
check "pruned venv hides its pycache" lacks k/v/.venv/lib "$out"
check "-k list has every walked kind" test "$(./diskclean -k list | grep -c '^1 ')" = 9

mk_files "$work/rv/.venv/pyvenv.cfg"
age_tree "$work/rv" 400
out=$(./diskclean "$work/rv")
check "root that is the project finds .venv" has "rv/.venv" "$out"

mk_files "$work/fh/package.json" "$work/fh/node_modules/x" \
    "$work/fh/pyproject.toml" "$work/fh/__pycache__/a.pyc" \
    "$work/fh/ok/package.json" "$work/fh/ok/node_modules/x"
age_tree "$work/fh" 400
out=$(HOME=$work/fh ./diskclean)
check "project at home is kept" has "2 project is home" "$out"
check "project at home is not listed" lacks " fh/node_modules" "$out"
check "project below home is listed" has " ok/node_modules" "$out"

out=$kout
for gone in n/.next p/.pnpm-store v/.venv v2/venv py/pkg/__pycache__ \
    py/pkg/sub/__pycache__ tc/.ruff_cache tc/.pytest_cache go/gopath/pkg/mod
do
    check "removes $gone" test ! -e "$k/$gone"
done
for kept in n/package.json py/pyproject.toml \
    py/pkg/a.py tc/pyproject.toml go/go.mod go/gopath/pkg dn/.next/cache/x \
    dp/.pnpm-store/v3/nofiles/x dv/venv/bin/python dv/.venv/x \
    dp/.pnpm-store/v3-decoy/files/x dpy/__pycache__/decoy.pyc/notes \
    dv/venv/lib/__pycache__/m.pyc dpy/__pycache__/readme.txt \
    dtc/.mypy_cache/x dtc/.ruff_cache/y dg1/pkg/mod/other/x \
    dg2/pkg/mod/cache/download/x dd/data/x dd/cache/x dd/.cache/x \
    dd/build/x dd/dist/x dd/tmp/x cc/.cache/ccache/0/CACHEDIR.TAG
do
    check "keeps $kept" test -e "$k/$kept"
done
check "reports removed cache dirs" has "level 1: 9 removed" "$out"

cache=$work/.cache
venvs=$work/.local/share/virtualenvs
mk_files "$cache/solana/v1.48/platform-tools/rust/bin/rustc" \
    "$cache/solana/v1.49/platform-tools/rust/bin/rustc" \
    "$cache/solana/v1.54/platform-tools/rust/bin/rustc" \
    "$cache/solana/v9.9/other/x" "$cache/ms-playwright/chromium-1/INSTALLATION_COMPLETE" \
    "$cache/puppeteer/chrome/124/f" "$venvs/app-Xy3Zk/pyvenv.cfg" \
    "$venvs/app-Xy3Zk/.project" "$venvs/live-1/pyvenv.cfg" \
    "$venvs/live-1/.project" "$venvs/bare-2/pyvenv.cfg" \
    "$venvs/noenv-3/.project" "$work/lp/f"
ln -s "$cache/solana/v1.49/platform-tools/rust" "$tc/1.90.0-sbpf-y"
echo "$work/gone-project" > "$venvs/app-Xy3Zk/.project"
echo "$work/lp" > "$venvs/live-1/.project"
age_tree "$cache" 400
age_tree "$work/.local" 400
age_tree "$work/lp" 400

ln -s "$work" "$stub/home"
out=$(HOME=$stub/home ./diskclean -2 -d 0 -k platform-tools,pipenv,browsers "$work")
row() { grep -E "$1" <<< "$out"; }
check "level 2 skips the level 1 scan" lacks scanning "$out"
check "lists an old platform-tools" \
    test -n "$(row '^ +400d +platform-tools +\.cache/solana/v1.48$')"
check "keeps the newest platform-tools" has "1 newest (.cache/solana/v1.54)" "$out"
check "keeps platform-tools a toolchain links to" \
    has "1 linked by rustup (.cache/solana/v1.49)" "$out"
check "ignores a version dir without platform-tools" lacks v9.9 "$out"
check "lists an orphan pipenv env" \
    test -n "$(row '^ +400d +pipenv +\.local/share/virtualenvs/app-Xy3Zk +\(project gone\)$')"
orphan_age=$(awk '$2 == "pipenv" && /\(project gone\)$/ {print $1}' <<< "$out")
check "README example matches the orphan env's age" grep -Fq "shows \`$orphan_age\`" README.md
check "lists a pipenv env by its project's activity" \
    test -n "$(row '^ +400d +pipenv +\.local/share/virtualenvs/live-1$')"
check "ignores a pipenv env without .project" lacks bare-2 "$out"
check "ignores a .project without pyvenv.cfg" lacks noenv-3 "$out"
check "lists playwright browsers" \
    test -n "$(row ' browsers +\.cache/ms-playwright$')"
check "lists puppeteer browsers" test -n "$(row ' browsers +\.cache/puppeteer$')"
check "rustup stays out of a narrowed run" lacks toolchains/ "$out"

mkdir -p "$work/xdg/ms-playwright/chromium-1" "$work/xdg/puppeteer/other" \
    "$work/xdg/solana/v1.2/platform-tools/rust"
touch "$work/xdg/ms-playwright/chromium-1/x" "$work/xdg/puppeteer/other/x"
age_tree "$work/xdg" 400
touch "$work/xdg/puppeteer/chrome"
mkdir "$work/xdg/ms-playwright/chromium-1/INSTALLATION_COMPLETE"
out=$(XDG_CACHE_HOME=$work/xdg ./diskclean -2 "$work/xdg")
check "XDG_CACHE_HOME moves the cache" lacks ".cache/" "$out"
check "browsers without a marker are ignored" lacks ms-playwright "$out"
check "a lone platform-tools is the newest" has "1 newest (xdg/solana/v1.2)" "$out"
check "puppeteer chrome marker must be a directory" test -f "$work/xdg/puppeteer/chrome"
check "Playwright install marker must be a file" test -d "$work/xdg/ms-playwright/chromium-1/INSTALLATION_COMPLETE"

out=$(./diskclean -2 -k platform-tools,pipenv,browsers "$work")
check "removes an old platform-tools" test ! -e "$cache/solana/v1.48"
check "removes an orphan pipenv env" test ! -e "$venvs/app-Xy3Zk"
check "removes a pipenv env" test ! -e "$venvs/live-1"
check "removes playwright browsers" test ! -e "$cache/ms-playwright"
check "removes puppeteer browsers" test ! -e "$cache/puppeteer"
check "keeps the project of a removed env" test -f "$work/lp/f"
check "keeps the newest platform-tools" test -d "$cache/solana/v1.54"
check "keeps the linked platform-tools" test -d "$cache/solana/v1.49"
check "keeps the version dir without platform-tools" test -d "$cache/solana/v9.9"
check "keeps pipenv dirs without both markers" \
    test -d "$venvs/bare-2" -a -d "$venvs/noenv-3"
check "a narrowed run prunes nothing" lacks "stub " "$out"

mkdir -p "$work/env-home/.local/share" "$work/envs/named/root"
ln -s "$work/envs" "$work/env-home/.local/share/virtualenvs"
touch "$work/envs/named/pyvenv.cfg" "$work/envs/named/.project"
out=$(HOME=$work/env-home ./diskclean -2 "$work/envs/named/root")
check "symlinked virtualenvs cannot remove an enclosing env" test -d "$work/envs/named/root"

mk_files "$work/shared/puppeteer/chrome/file"
out=$(XDG_CACHE_HOME=$work/shared/ ./diskclean -2 -k browsers "$work/shared/puppeteer")
check "cache home trailing slash preserves a root" test -f "$work/shared/puppeteer/chrome/file"
rustroot=$work/shared/toolchains/1.82.0-x86_64-unknown-linux-gnu
mk_files "$rustroot/bin/rustc"
: > "$record/uninstalls"
out=$(RUSTUP_HOME=$work/shared/ ./diskclean -2 -k rustup "$rustroot")
check "rustup home trailing slash preserves a root" test ! -s "$record/uninstalls"

deep=$work/shared/puppeteer/chrome
for ((i=0; i<100; i++))
do
    deep+=/d
done
mk_files "$deep/recent"
age_tree "$work/shared" 400
touch "$deep/recent"
out=$(XDG_CACHE_HOME=$work/shared ./diskclean -2 -d 30d -k browsers "$work")
check "level 2 sees activity below depth 99" test -f "$deep/recent"

mk_crate "$work/kt"
mk_files "$work/kt/package.json" "$work/kt/node_modules/x" \
    "$work/kt/.next/package.json"
age_tree "$work/kt" 400
out=$(./diskclean -d 0 -k next "$work/kt")
check "-k narrows level 1" test -n "$(grep -E ' next +kt/.next$' <<< "$out")"
check "-k drops the other level 1 kinds" lacks node_modules "$out"
out=$(./diskclean -k target "$work/kt")
check "-k target removes target" test ! -e "$work/kt/target/debug"
check "-k target keeps node_modules" test -d "$work/kt/node_modules"
check "-k without prunes runs none" lacks "stub " "$out"
out=$(./diskclean -2 -k prunes "$work")
check "-k prunes lists no dirs" lacks "level 1" "$out"
check "-k prunes reaches the prunes" has "docker image prune -a -f" "$out"

git_q() { git -c user.name=t -c user.email=t@t -c init.defaultBranch=main "$@" >/dev/null 2>&1; }
git_q init --bare "$work/remote.git"
git_q clone "$work/remote.git" "$work/wt/repo"
printf 'tmp/\nnode_modules/\ntarget/\ncache/\n__pycache__/\n' > "$work/wt/repo/.gitignore"
touch "$work/wt/repo/package.json" "$work/wt/repo/Cargo.toml"
mk_files "$work/wt/repo/crate/Cargo.toml" "$work/wt/repo/notes/readme.txt"
git_q -C "$work/wt/repo" add .gitignore package.json Cargo.toml crate/Cargo.toml notes/readme.txt
git_q -C "$work/wt/repo" commit -m base
git_q -C "$work/wt/repo" push origin HEAD:main
for name in pushed dirty local scratch cached recent rootdeploy nesteddeploy taggeddeploy
do
    git_q -C "$work/wt/repo" worktree add --detach "$work/wt/repo/.$name"
done
touch "$work/wt/repo/.dirty/new.txt"
git_q -C "$work/wt/repo/.local" commit --allow-empty -m local
mkdir -p "$work/wt/repo/.scratch/tmp" "$work/wt/repo/.cached/node_modules"
touch "$work/wt/repo/.scratch/tmp/report.md"
mk_files "$work/wt/repo/.cached/target/debug/obj" "$work/wt/repo/.cached/target/CACHEDIR.TAG" \
    "$work/wt/repo/.cached/node_modules/pkg.js" "$work/wt/repo/.rootdeploy/target/CACHEDIR.TAG" \
    "$work/wt/repo/.rootdeploy/target/deploy/keypair.json" \
    "$work/wt/repo/.nesteddeploy/crate/target/CACHEDIR.TAG" \
    "$work/wt/repo/.nesteddeploy/crate/target/deploy/keypair.json" \
    "$work/wt/repo/.taggeddeploy/cache/CACHEDIR.TAG" \
    "$work/wt/repo/.taggeddeploy/cache/target/deploy/keypair.json" \
    "$work/wt/repo/.recent/node_modules/deep/pkg/index.js" \
    "$work/wt/repo/.recent/__pycache__/old.pyc"
age_tree "$work/wt" 400
touch "$work/wt/repo/.recent/node_modules/deep/pkg/index.js"
out=$(./diskclean -k worktree "$work/wt")
check "worktree-only scan keeps a recently edited ignored dependency" \
    test -f "$work/wt/repo/.recent/node_modules/deep/pkg/index.js"
check "old worktree checks ignored content" grep -Fq -- "$work/wt/repo/.cached " "$record/ignored-checks"
check "recent worktree skips the ignored-content check" \
    lacks "$work/wt/repo/.recent " "$(cat "$record/ignored-checks")"
check "worktree lists a pushed clean one" \
    test -n "$(grep -E ' worktree +wt/repo/.pushed$' <<< "$out")"
check "worktree lists one with only rebuildable ignored dirs" \
    test -n "$(grep -E ' worktree +wt/repo/.cached$' <<< "$out")"
check "worktree skips a dirty one" lacks "wt/repo/.dirty" "$out"
check "worktree skips an unpushed one" lacks "wt/repo/.local" "$out"
check "worktree keeps one with ignored files" has "4 ignored files" "$out"
check "worktree does not list root deploy" \
    test -z "$(grep -E ' worktree +wt/repo/.rootdeploy$' <<< "$out")"
check "worktree does not list nested deploy" \
    test -z "$(grep -E ' worktree +wt/repo/.nesteddeploy$' <<< "$out")"
check "worktree does not list tagged cache deploy" \
    test -z "$(grep -E ' worktree +wt/repo/.taggeddeploy$' <<< "$out")"
out=$(./diskclean -k pycache,worktree "$work/wt")
check "recent worktree protects its old sibling cache" test -f "$work/wt/repo/.recent/__pycache__/old.pyc"
check "worktree age includes ignored files after a sibling cache is cleaned" \
    test -f "$work/wt/repo/.recent/node_modules/deep/pkg/index.js"
check "worktree removes the pushed one" test ! -e "$work/wt/repo/.pushed"
check "worktree removes the cache-only one" test ! -e "$work/wt/repo/.cached"
check "worktree keeps root deploy keypair" \
    test -f "$work/wt/repo/.rootdeploy/target/deploy/keypair.json"
check "worktree keeps nested deploy keypair" \
    test -f "$work/wt/repo/.nesteddeploy/crate/target/deploy/keypair.json"
check "worktree keeps tagged cache deploy keypair" \
    test -f "$work/wt/repo/.taggeddeploy/cache/target/deploy/keypair.json"
check "worktree unregisters it" \
    lacks ".pushed" "$(git -C "$work/wt/repo" worktree list)"
check "worktree keeps the dirty one" test -e "$work/wt/repo/.dirty/new.txt"
check "worktree keeps the unpushed one" test -d "$work/wt/repo/.local"
check "worktree keeps the main tree" test -d "$work/wt/repo/.git"

git_q -C "$work/wt/repo" worktree add --detach "$work/wt/repo/.rootwt"
age_tree "$work/wt" 400
out=$(./diskclean -k worktree "$work/wt/repo/.rootwt")
check "a root that is a worktree is kept" has "1 a root" "$out"
check "a root that is a worktree stays" test -f "$work/wt/repo/.rootwt/.git"

git_q -C "$work/wt/repo" worktree add --detach "$work/wt/repo/.inner"
mkdir -p "$work/wt/repo/.inner/node_modules/sub"
git_q init "$work/wt/repo/.inner/node_modules/sub"
touch "$work/wt/repo/.inner/node_modules/sub/work.txt"
age_tree "$work/wt" 400
out=$(./diskclean -k worktree "$work/wt")
check "a worktree holding a checkout is kept" test -f "$work/wt/repo/.inner/node_modules/sub/work.txt"

for name in young mounted deploy decoy
do
    git_q -C "$work/wt/repo" worktree add --detach "$work/scan/$name"
done
key=node_modules/crate/target/deploy/local.key
mk_files "$work/scan/young/node_modules/pkg.js" "$work/scan/mounted/node_modules/pkg.js" \
    "$work/scan/deploy/$key" "$work/scan/decoy/notes/target/report" \
    "$work/scan/decoy/notes/target/CACHEDIR.TAG"
age_tree "$work/wt" 400
age_tree "$work/scan" 400
touch "$work/scan/young/node_modules/pkg.js"
out=$(MOUNTED=$work/scan/mounted/node_modules ./diskclean "$work/scan")
check "cache and worktree keep a nested deploy" test -f "$work/scan/deploy/$key"
check "worktree keeps a young cache" test -f "$work/scan/young/node_modules/pkg.js"
check "worktree keeps a cache held for safety" test -f "$work/scan/mounted/node_modules/pkg.js"
check "reports the worktrees holding a kept dir" has "3 holds a kept dir" "$out"
check "worktree keeps an ignored target without Cargo.toml" test -f "$work/scan/decoy/notes/target/report"

for name in untracked assume skip flagged deep
do
    git_q -C "$work/wt/repo" worktree add --detach "$work/hidden/$name"
done
git_q -C "$work/wt/repo" config status.showUntrackedFiles no
touch "$work/hidden/untracked/notes/local"
git_q -C "$work/hidden/assume" update-index --assume-unchanged notes/readme.txt
git_q -C "$work/hidden/skip" update-index --skip-worktree notes/readme.txt
git_q -C "$work/hidden/flagged" update-index --assume-unchanged notes/readme.txt
for name in assume skip
do
    echo edited > "$work/hidden/$name/notes/readme.txt"
done
dep="$work/hidden/deep/node_modules/a/b/c/edit"
mk_files "$dep"
age_tree "$work/hidden" 400
age_tree "$work/wt" 400
touch "$dep"
out=$(./diskclean "$work/hidden" "$work/wt/repo")
check "worktree never lists the main tree" test -z "$(row ' worktree +wt/repo$')"
check "default scan keeps a deep edit in a worktree cache" test -f "$dep"
git_q init "$work/hidden/deep/nested"
mk_node "$work/hidden/deep/nested/app"
age_tree "$work/hidden/deep" 400
touch "$work/hidden/deep/nested/.git/FETCH_HEAD"
out=$(./diskclean "$work/hidden/deep/nested")
check "worktree age also respects a nested project's fetch" test -d "$work/hidden/deep/nested/app/node_modules"
for name in untracked assume skip flagged
do
    check "default scan keeps the $name worktree" test -f "$work/hidden/$name/.git"
    check "no removal attempted for the $name worktree" \
        lacks "$work/hidden/$name" "$(cat "$record/worktree-remove")"
done
check "every status call asks for all untracked files" \
    test -z "$(grep -Fv -- '--untracked-files=all' "$record/status-calls")"

mk_crate "$work/nested-target"
mk_files "$work/nested-target/target/debug/crate/target/deploy/key"
out=$(./diskclean -d 0 "$work/nested-target")
check "target keeps a deeper deploy" test -f "$work/nested-target/target/debug/crate/target/deploy/key"

mk_node "$work/vendor"
mk_files "$work/vendor/node_modules/pkg/index.js"
git_q init "$work/vendor"
git_q -C "$work/vendor" add node_modules/pkg/index.js
out=$(./diskclean -d 0 "$work/vendor")
check "vendored tracked file stays" test -f "$work/vendor/node_modules/pkg/index.js"
check "reports the tracked cache" has "holds tracked files" "$out"
chmod 000 "$work/vendor/.git/index"
out=$(./diskclean -d 0 "$work/vendor")
chmod 600 "$work/vendor/.git/index"
check "unreadable index keeps tracked files" test -f "$work/vendor/node_modules/pkg/index.js"
check "reports the unreadable index" has "unreadable git index" "$out"

age_tree "$work/vendor" 400
chmod 000 "$work/vendor/.git"
out=$(./diskclean "$work/vendor")
chmod 700 "$work/vendor/.git"
check "unreadable enclosing .git keeps tracked files" test -f "$work/vendor/node_modules/pkg/index.js"

mk_files "$work/gl/app1/__pycache__/m.pyc" "$work/gl/app[1]/__pycache__/notes.txt" \
    "$work/gl/mixed/__pycache__/"{a.pyc,notes.txt} "$work/gl/link/__pycache__/a.pyc"
ln -s a.pyc "$work/gl/link/__pycache__/.other.pyc"
mkdir -p "$work/gl/empty/__pycache__"
age_tree "$work/gl" 400
out=$(./diskclean "$work/gl")
check "a glob in a name proves nothing" test -f "$work/gl/app[1]/__pycache__/notes.txt"
check "the real pycache still goes" test ! -e "$work/gl/app1/__pycache__"
check "mixed pycache keeps notes" test -f "$work/gl/mixed/__pycache__/notes.txt"
check "pycache keeps a hidden symlink to bytecode" test -L "$work/gl/link/__pycache__/.other.pyc"
check "empty pycache stays" test -d "$work/gl/empty/__pycache__"

git_q init "$work/up"
mk_files "$work/up/pkg/a.py" "$work/up/pkg/__pycache__/a.pyc"
age_tree "$work/up" 400
touch "$work/up/.git/FETCH_HEAD"
out=$(FIND_LOG=$record/recent-find ./diskclean "$work/up")
check "a fetch in the enclosing repo keeps a nested cache" \
    test -f "$work/up/pkg/__pycache__/a.pyc"
check "recent enclosing repo needs only the discovery walk" \
    test "$(wc -l < "$record/recent-find")" -eq 1

mk_node "$work/home-git/project"
git_q init "$work/home-git"
mk_files "$work/home-git/.git/FETCH_HEAD"
out=$(HOME=$work/home-git ./diskclean "$work/home-git/project")
check "a fetch in home does not protect an old cache" test ! -d "$work/home-git/project/node_modules"

check "records a worktree removal" test -s "$record/worktree-remove"
check "git worktree remove never gets --force" test "$(grep -Fxc -- --force "$record/worktree-remove")" = 0
check "diskclean never calls du" test ! -e "$record/du-called"

if (( fail ))
then
    exit 1
fi
echo "all passed"
