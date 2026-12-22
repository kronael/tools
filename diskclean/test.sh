#!/bin/bash
set -u

stub=$(mktemp -d /tmp/diskclean-stubs.XXXXXXXX) || exit 1
work=$(mktemp -d /tmp/diskclean-test.XXXXXXXX) || exit 1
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
row() { grep -E "$1" <<< "$out"; }
seen() { grep -F -- "$1" <<< "$out"; }
rc() { "$@" >/dev/null 2>&1 </dev/null; echo $?; }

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
esac
exec /usr/bin/git "$@"
EOF
cat > "$stub/awk" <<'EOF'
#!/bin/bash
if [[ ${!#} == /proc/self/mountinfo && -n ${MOUNTINFO:-} ]]
then
    set -- "${@:1:$#-1}" "$MOUNTINFO"
fi
exec /usr/bin/awk "$@"
EOF
printf '#!/bin/sh\necho "${MNT_OPTS:-rw,relatime}"\n' > "$stub/findmnt"
cat > "$stub/rustup" <<'EOF'
#!/bin/sh
case "$*" in
    "toolchain list")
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

age_tree() {
    find "$1" -exec touch -h -d "@$(( $(date +%s) - $2 * 86400 ))" {} +
}
mk_files() {
    local file
    for file
    do
        mkdir -p "${file%/*}"
        touch "$file"
    done
}
mk_node() {
    mk_files "$1/package.json" "$1/node_modules/x/f"
    age_tree "$1" 400
}
git_q() { git -c user.name=t -c user.email=t@t -c init.defaultBranch=main "$@" >/dev/null 2>&1; }

check "help exits 0 and prints usage" has "usage: diskclean" "$(./diskclean --help)"
check "unknown option exits 2" test "$(rc ./diskclean -x)" = 2
check "missing option argument exits 2" test "$(rc ./diskclean -k)" = 2
check "empty -k exits 2" test "$(rc ./diskclean -k '')" = 2
check "unknown kind exits 2" test "$(rc ./diskclean -k target,bogus)" = 2
for bad in -d10x -d1d2 -d18446744073709551616d
do
    check "bad age $bad exits 2" test "$(rc ./diskclean "$bad" "$work")" = 2
done
for good in 30d 8w 6m 1y 30
do
    check "age $good accepted" test "$(rc ./diskclean -d "$good" "$work")" = 0
done
check "-k list prints every kind" test "$(./diskclean -k list | wc -l)" = 16
out=$(./diskclean "$work/nope" 2>&1)
status=$?
check "missing root is one skip" has "skip: $work/nope (missing or unreadable root)" "$out"
check "missing root exits 0 and runs on" test "$status" = 0 -a -n "$(seen '0 removed')"

pruned=(.git .claude .codex .agents .diary specs plans docs)
git_q init "$work/deep/a"
mk_files "$work/app/package.json" "$work/app/node_modules/x" \
    "$work/crate/Cargo.toml" "$work/crate/target/CACHEDIR.TAG" \
    "$work/crate/target/debug/obj" "$work/crate/target/deploy/k.json" \
    "$work/nt/Cargo.toml" "$work/nt/target/CACHEDIR.TAG" \
    "$work/nt/target/debug/crate/target/deploy/key" "$work/loose/target/keep" "$work/loose/target/CACHEDIR.TAG" \
    "$work/untagged/Cargo.toml" "$work/untagged/target/debug/obj" \
    "$work/.bun/install/package.json" "$work/.bun/install/node_modules/x" \
    "$work/proj/.pr1/Cargo.toml" "$work/proj/.pr1/target/CACHEDIR.TAG" \
    "$work/proj/.pr1/target/debug/obj" "$work/proj/.pr1/node_modules/x" \
    "$work/deep/a/ok/b/package.json" "$work/deep/a/ok/b/node_modules/x"
for dir in "${pruned[@]}"
do
    mk_files "$work/deep/a/$dir/b/package.json" "$work/deep/a/$dir/b/node_modules/x"
done
age_tree "$work" 400

out=$(./diskclean </dev/null)
check "a row is kind and path" test -n "$(row '^target +crate/target$')"
check "reports what was removed" has "4 removed" "$out"
check "level 1 runs only docker prunes" test -z "$(row '^stub ' | grep -v '^stub docker ')"
check "level 1 prunes unlabelled docker images older than 3d" has "stub docker image prune -a -f --filter until=259200s --filter label!=org.opencontainers.image.revision" "$out"
check "level 1 prunes docker build cache older than 3d" has "stub docker builder prune -f --filter until=259200s" "$out"
check "removes node_modules, keeps its project" \
    test ! -e "$work/app/node_modules" -a -f "$work/app/package.json"
check "empties target" test ! -e "$work/crate/target/debug"
check "keeps target CACHEDIR.TAG" test -f "$work/crate/target/CACHEDIR.TAG"
check "keeps target/deploy" test -f "$work/crate/target/deploy/k.json"
check "keeps a deeper target/deploy" \
    test -f "$work/nt/target/debug/crate/target/deploy/key"
check "keeps target without Cargo.toml" test -f "$work/loose/target/keep"
check "keeps untagged target" \
    has "skip: untagged/target (cannot prove target)" "$out"
check "keeps hidden dirs under home" test -f "$work/.bun/install/node_modules/x"
check "empties a target in a hidden dir below home" \
    test ! -e "$work/proj/.pr1/target/debug"
check "keeps node_modules without package.json" test -f "$work/proj/.pr1/node_modules/x"
check "finds a project under deep dirs" test ! -e "$work/deep/a/ok/b/node_modules"
for dir in "${pruned[@]}"
do
    check "keeps $dir contents" test -f "$work/deep/a/$dir/b/node_modules/x"
done

refused=(.bun .bun/install)
for dir in "${pruned[@]}"
do
    refused+=("deep/a/$dir" "deep/a/$dir/b")
done
for root in "${refused[@]}"
do
    check "refuses root $root" test "$(rc ./diskclean "$work/$root")" = 2
done
ln -s "$work/.bun/install" "$work/toolhome-link"
check "refuses a symlinked root into a hidden dir" \
    test "$(rc ./diskclean "$work/toolhome-link")" = 2
ln -s "$work/deep/a/ok" "$work/ok-link"
mk_node "$work/deep/a/ok/b"
out=$(./diskclean "$work/ok-link")
check "searches a symlinked root resolved" has " deep/a/ok/b/node_modules" "$out"
rm -- "$work/toolhome-link" "$work/ok-link"

tc=$work/.rustup/toolchains
for name in 1.82.0 1.83.0 1.84.0 1.86.0 stable nightly
do
    mk_files "$tc/$name-x86_64-unknown-linux-gnu/bin/rustc"
done
mkdir "$tc/1.85.0-x86_64-unknown-linux-gnu"
mk_files "$work/linked-tools/bin/rustc"
ln -s "$work/linked-tools" "$tc/1.89.0-sbpf-x"
age_tree "$work/.rustup" 400

out=$(./diskclean -1 -k rustup "$work")
check "level 1 leaves toolchains" test -n "$(seen '0 removed')" -a ! -s "$record/uninstalls"
out=$(./diskclean -2 -k rustup "$work")
check "uninstalls every numbered toolchain not default or active" \
    diff -u <(printf '%s\n' 1.82.0-x86_64-unknown-linux-gnu \
        1.83.0-x86_64-unknown-linux-gnu 1.86.0-x86_64-unknown-linux-gnu) \
        "$record/uninstalls"
for reason in "1.85.0-x86_64-unknown-linux-gnu (cannot prove rustup)" \
    "(default or active)" \
    "1.89.0-sbpf-x (symlink)"
do
    check "keeps rustup: $reason" has "$reason" "$out"
done
: > "$record/uninstalls"
out=$(RUSTUP_LIST_STATUS=1 ./diskclean -2 -k rustup "$work")
check "failed toolchain list keeps every toolchain" \
    test -n "$(seen 'toolchain list failed')" -a ! -s "$record/uninstalls"
out=$(RUSTUP_HOME=$work/elsewhere ./diskclean -2 -k rustup "$work")
check "RUSTUP_HOME moves the toolchains" has "elsewhere/toolchains (missing" "$out"

out=$(./diskclean -2 -k prunes "$work" </dev/null)
for prune in "pnpm store prune" "bun pm cache rm" "uv cache prune" \
    "pip cache purge" "pre-commit gc" "yay -Sc --noconfirm" "go clean -cache" \
    "go clean -modcache" "qemubox prune"
do
    check "runs $prune" has "stub $prune" "$out"
done
check "-k prunes walks no dirs" has "0 removed" "$out"
check "-k prunes runs no docker" lacks "stub docker" "$out"
out=$(./diskclean -2 -k docker,docker, "$work" </dev/null)
check "-2 prunes every unused docker image" has "stub docker image prune -a -f"$'\n' "$out"
check "-2 prunes all docker build cache" test -n "$(row '^stub docker builder prune -f -a$')"
out=$(./diskclean -2 -d 7 -k docker "$work" </dev/null)
check "-2 keeps docker build cache within -d" has "stub docker builder prune -f -a --filter until=604800s" "$out"
check "-k docker walks no dirs" has "0 removed" "$out"
out=$(FAIL_PRUNE=docker ./diskclean -k docker "$work" 2>&1 </dev/null)
check "no daemon access is one skip, exit 0" \
    test $? = 0 -a "$(row '^skip:')" = "skip: docker (no daemon access)"
out=$(FAIL_PRUNE=pnpm ./diskclean -2 -k prunes "$work" 2>&1)
check "failed prune is one skip, exit 0" \
    test $? = 0 -a "$(row '^skip:')" = "skip: pnpm store prune (prune failed)"
check "the prunes after a failed one still run" has "stub qemubox prune" "$out"
bare=$(mktemp -d "$stub/bare.XXXXXXXX")
for cmd in cat realpath
do
    ln -s "$(command -v "$cmd")" "$bare/$cmd"
done
ln -s /usr/bin/awk "$bare/awk"
out=$(PATH=$bare ./diskclean -2 -k prunes "$work" 2>&1)
check "a tool that is not installed is one skip, exit 0" \
    test $? = 0 -a "$(grep -c '(not installed)' <<< "$out")" = 9
check "a missing tool does not run" lacks "stub " "$out"

mk_node "$work/nomi"
out=$(MOUNTINFO=$stub/missing ./diskclean "$work/nomi")
check "unreadable mountinfo keeps the cache" \
    test -n "$(seen 'skip: /proc/self/mountinfo (unreadable)')" -a -d "$work/nomi/node_modules"
mk_node "$work/mnt/mounted"
mountdir="$work/mnt/"'back\slash 1'
mk_node "$mountdir"
mk_node "$work/mnt/plain"
printf '1 0 0:1 / %s rw - tmpfs tmpfs rw\n1 0 0:1 / %s/node_modules/sub rw - tmpfs tmpfs rw\n' \
    "$work/mnt/mounted/node_modules" "$(sed 's/\\/\\134/g; s/ /\\040/g' <<< "$mountdir")" > "$stub/mountinfo"
out=$(MOUNTINFO=$stub/mountinfo ./diskclean "$work/mnt")
check "a mount point is kept" \
    test -n "$(seen 'skip: mnt/mounted/node_modules (mount)')" -a -d "$work/mnt/mounted/node_modules/x"
check "a mount below a candidate keeps it, backslash path" \
    test -d "$mountdir/node_modules/x"
check "an unmounted sibling is removed" test ! -e "$work/mnt/plain/node_modules"

mk_node "$work/lines/app"
mkdir "$work/lines"$'\n'
./diskclean "$work/lines"$'\n' >/dev/null 2>&1
check "a root ending in a newline keeps its sibling" test -d "$work/lines/app/node_modules"

mk_node "$work/r1/holder"
mkdir "$work/r1/holder/node_modules/.git"
mk_node "$work/r1/deepgit"
mkdir -p "$work/r1/deepgit/node_modules/x/wt"
printf 'gitdir: /elsewhere\n' > "$work/r1/deepgit/node_modules/x/wt/.git"
mk_node "$work/r1/unread/a"
mkdir -p "$work/r1/unread/a/node_modules/x/closed"
mk_node "$work/r1/unread/b"
mk_node "$work/r1/fail/a"
mk_files "$work/r1/fail/a/node_modules/x/y"
mk_node "$work/r1/fail/b"
mkdir "$work/r1/closed"
age_tree "$work/r1" 400
chmod 000 "$work/r1/unread/a/node_modules/x/closed" "$work/r1/closed"
chmod 500 "$work/r1/fail/a/node_modules/x"
rmstub=$(mktemp -d "$stub/rm.XXXXXXXX")
printf '#!/bin/sh\necho "$*" >> "%s/rm.log"\nexec /bin/rm "$@"\n' "$rmstub" > "$rmstub/rm"
chmod +x "$rmstub/rm"
out=$(PATH=$rmstub:$PATH ./diskclean "$work/r1" 2>&1)
status=$?
chmod 755 "$work/r1/unread/a/node_modules/x/closed" "$work/r1/closed" \
    "$work/r1/fail/a/node_modules/x"
check "node_modules holding .git is kept" \
    test -n "$(seen 'skip: r1/holder/node_modules (holds .git)')" -a -d "$work/r1/holder/node_modules/x"
check "a nested checkout file keeps the cache" test -f "$work/r1/deepgit/node_modules/x/wt/.git"
check "an unreadable candidate is one skip" has "skip: r1/unread/a/node_modules (unreadable)" "$out"
check "an unreadable candidate stays" test -d "$work/r1/unread/a/node_modules"
check "a partial walk is one skip" has "skip: project scan (partial walk)" "$out"
check "a failed removal is one skip" has "skip: r1/fail/a/node_modules (removal failed)" "$out"
check "the run exits 0 and removes what it can" \
    test "$status" = 0 -a ! -e "$work/r1/unread/b/node_modules" -a ! -e "$work/r1/fail/b/node_modules"
check "removal runs rm within one filesystem" \
    test "$(grep -c -- '-rf --one-file-system' "$rmstub/rm.log")" = 3

mk_node "$work/four"
age_tree "$work/four" 4
./diskclean "$work/four" >/dev/null
check "the default age removes a four-day-old cache" test ! -e "$work/four/node_modules"

mk_node "$work/octal"
age_tree "$work/octal" 9
./diskclean -d 010d "$work/octal" >/dev/null
check "-d 010d means ten days" test -d "$work/octal/node_modules"

mk_aged() {
    mk_node "$1"
    touch "$1/node_modules/x/file"
    age_tree "$1" "$2"
}
all_three="lu/a/node_modules lu/b/node_modules lu/c/node_modules "
order_of() { awk '$1 == "node_modules" {print $2}' <<< "$1" | sort | tr '\n' ' '; }
# Each run removes, so each gets a fresh tree, printed as lu/.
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
check "default age removes the stale project" has " lu/a/node_modules" "$out"
check "a read keeps a cache" has "skip: lu/b/node_modules (used within 3d)" "$out"
check "a fresh project is kept" has "skip: lu/c/node_modules (used within 3d)" "$out"
out=$(MNT_OPTS=rw,noatime lu_run)
check "noatime ignores reads" test -n "$(row '^node_modules +lu/b/node_modules$')"
check "-d filters by age, bare number is days" test "$(order_of "$(lu_run -d 350)")" = "lu/a/node_modules "
check "-d 0 takes all" test "$(order_of "$(lu_run -d 0)")" = "$all_three"
check "level 2 defaults to age 0" test "$(order_of "$(lu_run -2)")" = "$all_three"

mk_node "$work/quiet"
touch "$work/quiet/package.json"
mk_node "$work/name-file"
touch "$work/name-file/target"
./diskclean "$work/quiet" "$work/name-file" >/dev/null
check "a fresh source keeps an old node_modules" test -d "$work/quiet/node_modules"
check "a file named target counts as project activity" test -d "$work/name-file/node_modules"

mk_files "$work/up/pkg/a.py" "$work/up/pkg/__pycache__/a.pyc"
git_q init "$work/up"
age_tree "$work/up" 400
touch "$work/up/.git/FETCH_HEAD"
./diskclean "$work/up" >/dev/null
check "a fetch in the enclosing repo keeps a cache" test -f "$work/up/pkg/__pycache__/a.pyc"
mk_node "$work/home-git/project"
git_q init "$work/home-git"
touch "$work/home-git/.git/FETCH_HEAD"
HOME=$work/home-git ./diskclean "$work/home-git/project" >/dev/null
check "a fetch in home does not protect an old cache" test ! -d "$work/home-git/project/node_modules"

mk_files "$work/fh/package.json" "$work/fh/node_modules/x" "$work/fh/__pycache__/a.pyc" \
    "$work/fh/ok/package.json" "$work/fh/ok/node_modules/x"
age_tree "$work/fh" 400
HOME=$work/fh ./diskclean >/dev/null
check "a project at home is kept" test -f "$work/fh/node_modules/x" -a -f "$work/fh/__pycache__/a.pyc"
check "a project below home is removed" test ! -e "$work/fh/ok/node_modules"

# a cache holding a deep edit is kept: its own mtimes count
mk_files "$work/deepedit/package.json" "$work/deepedit/node_modules/a/b/c/edit"
age_tree "$work/deepedit" 400
touch "$work/deepedit/node_modules/a/b/c/edit"
./diskclean "$work/deepedit" >/dev/null
check "a deep edit inside a cache keeps it" test -f "$work/deepedit/node_modules/a/b/c/edit"

cache_tag="Signature: 8a477f597d28d172789f06886806bc55"
k=$work/k
mk_files "$k/.venv/pyvenv.cfg" "$k/n/package.json" "$k/n/.next/package.json" \
    "$k/n/.next/cache/x" "$k/p/.pnpm-store/v3/files/ab/cd" "$k/v2/venv/pyvenv.cfg" \
    "$k/py/pyproject.toml" "$k/py/pkg/a.py" "$k/py/pkg/__pycache__/a.pyc" \
    "$k/py/pkg/sub/__pycache__/b.pyc" "$k/tc/pyproject.toml" \
    "$k/go/go.mod" "$k/go/gopath/pkg/mod/cache/download/x" \
    "$k/go/gopath/pkg/mod/github.com/a@v1/f.go" \
    "$k/mu/mutants/src/a.py" "$k/mu/mutants/src/a.py.meta"
mkdir -p "$k/empty/__pycache__"
mk_files "$k/dn/package.json" "$k/dn/.next/cache/x" \
    "$k/dp/.pnpm-store/v3/nofiles/x" "$k/dp/.pnpm-store/v3-decoy/files/x" \
    "$k/dpy/__pycache__/readme.txt" "$k/dpyd/__pycache__/decoy.pyc/notes" \
    "$k/dlink/__pycache__/a.pyc" "$k/dv/venv/bin/python" "$k/dv/.venv/x" \
    "$k/dtc/.mypy_cache/x" "$k/dtc/.ruff_cache/y" \
    "$k/dg1/go.mod" "$k/dg1/pkg/mod/other/x" "$k/dg2/pkg/mod/cache/download/x" \
    "$k/dmu/mutants/data/x.csv"
ln -s a.pyc "$k/dlink/__pycache__/.other.pyc"
for dir in "$k/tc/.ruff_cache" "$k/tc/.pytest_cache"
do
    mkdir -p "$dir"
    echo "$cache_tag" > "$dir/CACHEDIR.TAG"
done
echo "Signature: 0123456789abcdef" > "$k/dtc/.ruff_cache/CACHEDIR.TAG"
age_tree "$k" 400
chmod -R a-w "$k/go/gopath/pkg/mod"
out=$(./diskclean "$k")
check "reports removed cache dirs" has "11 removed" "$out"
for gone in .venv n/.next p/.pnpm-store v2/venv py/pkg/__pycache__ \
    py/pkg/sub/__pycache__ empty/__pycache__ tc/.ruff_cache tc/.pytest_cache \
    go/gopath/pkg/mod mu/mutants
do
    check "removes $gone" test ! -e "$k/$gone"
done
for kept in n/package.json py/pkg/a.py tc/pyproject.toml go/go.mod go/gopath/pkg \
    dn/.next/cache/x dp/.pnpm-store/v3/nofiles/x dp/.pnpm-store/v3-decoy/files/x \
    dv/venv/bin/python dv/.venv/x dpy/__pycache__/readme.txt \
    dpyd/__pycache__/decoy.pyc/notes dlink/__pycache__/a.pyc dtc/.mypy_cache/x \
    dtc/.ruff_cache/y dg1/pkg/mod/other/x dg2/pkg/mod/cache/download/x dmu/mutants/data/x.csv
do
    check "keeps $kept" test -e "$k/$kept"
done
check "keeps a mutants dir without a .py.meta" \
    has "skip: k/dmu/mutants (cannot prove mutants)" "$out"
check "keeps a pycache holding a symlink to bytecode" test -L "$k/dlink/__pycache__/.other.pyc"

mk_files "$work/mt/pyproject.toml" "$work/mt/mutants/a.py.meta" \
    "$work/mt2/pyproject.toml" "$work/mt2/mutants/a.py.meta"
age_tree "$work/mt" 400
age_tree "$work/mt2" 400
touch "$work/mt/pyproject.toml" "$work/mt2/mutants/a.py.meta"
out=$(./diskclean "$work/mt" "$work/mt2")
check "an old mutants beside a fresh project file is removed" test ! -e "$work/mt/mutants"
check "a mutants with a fresh file is kept" \
    has "skip: mt2/mutants (used within 3d)" "$out"

mk_files "$work/vendor/package.json" "$work/vendor/node_modules/pkg/index.js"
git_q init "$work/vendor"
git_q -C "$work/vendor" add node_modules/pkg/index.js
age_tree "$work/vendor" 400
out=$(./diskclean "$work/vendor")
check "tracked files keep a cache" \
    test -n "$(seen 'holds tracked files')" -a -f "$work/vendor/node_modules/pkg/index.js"
chmod 000 "$work/vendor/.git/index"
out=$(./diskclean "$work/vendor")
chmod 600 "$work/vendor/.git/index"
check "an unreadable git keeps the cache" \
    test -n "$(seen 'unreadable git')" -a -f "$work/vendor/node_modules/pkg/index.js"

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
echo "$work/gone-project" > "$venvs/app-Xy3Zk/.project"
echo "$work/lp" > "$venvs/live-1/.project"
age_tree "$cache" 400
age_tree "$work/.local" 400
age_tree "$work/lp" 400
ln -s "$work" "$stub/home"
out=$(HOME=$stub/home ./diskclean -2 -d 0 -k platform-tools,pipenv,browsers "$work")
check "a row is relative to the resolved home" \
    test -n "$(row '^platform-tools +\.cache/solana/v1.48$')"
check "removes an old platform-tools" \
    test ! -e "$cache/solana/v1.48" -a ! -e "$cache/solana/v1.49"
check "keeps the newest platform-tools" has "skip: .cache/solana/v1.54 (newest)" "$out"
check "keeps a version dir without platform-tools" test -d "$cache/solana/v9.9"
check "removes pipenv envs, orphan or not" \
    test ! -e "$venvs/app-Xy3Zk" -a ! -e "$venvs/live-1"
check "keeps the project of a removed env" test -f "$work/lp/f"
check "keeps pipenv dirs without both markers" \
    test -d "$venvs/bare-2" -a -d "$venvs/noenv-3"
check "removes playwright and puppeteer browsers" \
    test ! -e "$cache/ms-playwright" -a ! -e "$cache/puppeteer"
check "rustup stays out of a narrowed run" lacks toolchains/ "$out"

mkdir -p "$work/xdg/ms-playwright/chromium-1" "$work/xdg/puppeteer/other" \
    "$work/xdg/solana/v1.2/platform-tools/rust"
touch "$work/xdg/ms-playwright/chromium-1/x" "$work/xdg/puppeteer/other/x"
age_tree "$work/xdg" 400
touch "$work/xdg/puppeteer/chrome"
mkdir "$work/xdg/ms-playwright/chromium-1/INSTALLATION_COMPLETE"
out=$(XDG_CACHE_HOME=$work/xdg ./diskclean -2 "$work/xdg")
check "XDG_CACHE_HOME moves the cache" lacks ".cache/" "$out"
check "a lone platform-tools is the newest" has "skip: xdg/solana/v1.2 (newest)" "$out"
check "browsers without a marker are kept" \
    test -n "$(seen 'ms-playwright (cannot prove browsers)')" -a -d "$work/xdg/puppeteer/other"
check "puppeteer chrome marker must be a dir, playwright's a file" \
    test -f "$work/xdg/puppeteer/chrome" -a -d "$work/xdg/ms-playwright/chromium-1/INSTALLATION_COMPLETE"

mkdir -p "$work/env-home/.local/share" "$work/envs/named/root"
ln -s "$work/envs" "$work/env-home/.local/share/virtualenvs"
touch "$work/envs/named/pyvenv.cfg" "$work/envs/named/.project"
HOME=$work/env-home ./diskclean -2 "$work/envs/named/root" >/dev/null
check "a level 2 dir holding a root is kept" test -d "$work/envs/named/root"

deep=$work/shared/puppeteer/chrome
for ((i=0; i<100; i++))
do
    deep+=/d
done
mk_files "$deep/recent"
age_tree "$work/shared" 400
touch "$deep/recent"
XDG_CACHE_HOME=$work/shared ./diskclean -2 -d 30d -k browsers "$work" >/dev/null
check "level 2 sees activity below depth 99" test -f "$deep/recent"

mk_files "$work/kt/package.json" "$work/kt/node_modules/x" "$work/kt/.next/package.json" \
    "$work/kt/.next/x"
age_tree "$work/kt" 400
out=$(./diskclean -d 0 -k next "$work/kt")
check "-k next removes only next" \
    test ! -e "$work/kt/.next" -a -d "$work/kt/node_modules"
check "-k next runs no prunes" lacks "stub " "$out"

repo=$work/wt/repo
git_q init --bare "$work/remote.git"
git_q clone "$work/remote.git" "$repo"
printf 'tmp/\nnode_modules/\ntarget/\ncache/\n__pycache__/\n' > "$repo/.gitignore"
mk_files "$repo/package.json" "$repo/Cargo.toml" "$repo/crate/Cargo.toml" \
    "$repo/notes/readme.txt"
git_q -C "$repo" add .gitignore package.json Cargo.toml crate/Cargo.toml notes/readme.txt
git_q -C "$repo" commit -m base
git_q -C "$repo" push origin HEAD:main
for name in pushed dirty untracked local scratch cached recent rootwt \
    rootdeploy nesteddeploy inner
do
    git_q -C "$repo" worktree add --detach "$repo/.$name"
done
mkdir "$repo/.submod"
echo "gitdir: ../.git/modules/x" > "$repo/.submod/.git"
git_q -C "$work/wt/repo" worktree add --detach "$work/scan/young"
git_q -C "$repo" config status.showUntrackedFiles no
echo edited > "$repo/.dirty/notes/readme.txt"
touch "$repo/.untracked/notes/local"
git_q -C "$repo/.local" commit --allow-empty -m local
mk_files "$repo/.scratch/tmp/report.md" "$repo/.cached/target/debug/obj" \
    "$repo/.cached/target/CACHEDIR.TAG" "$repo/.cached/node_modules/pkg.js" \
    "$repo/.recent/node_modules/pkg.js" "$repo/.rootdeploy/target/CACHEDIR.TAG" \
    "$repo/.rootdeploy/target/deploy/keypair.json" \
    "$repo/.nesteddeploy/crate/target/CACHEDIR.TAG" \
    "$repo/.nesteddeploy/crate/target/deploy/keypair.json" \
    "$repo/.inner/node_modules/sub/work.txt" "$work/scan/young/node_modules/pkg.js"
git_q init "$repo/.inner/node_modules/sub"
age_tree "$work/wt" 400
age_tree "$work/scan" 400
touch "$repo/.recent/node_modules/pkg.js" "$work/scan/young/node_modules/pkg.js"
git_q -C "$repo" worktree add --detach "$repo/.fresh"
out=$(./diskclean -k worktree "$work/wt" "$repo/.rootwt")
check "worktree removes a pushed clean one" \
    test ! -e "$repo/.pushed" -a -z "$(git -C "$repo" worktree list | grep '/\.pushed')"
check "worktree removes one with only rebuildable ignored dirs" test ! -e "$repo/.cached"
kept() { [[ -e $repo/.$1/.git && $out == *"skip: wt/repo/.$1 ($2)"* ]]; }
for pair in dirty:"local changes" untracked:"local changes" local:"unpushed HEAD" \
    scratch:"ignored files" \
    inner:"holds .git" rootdeploy:"holds target/deploy" \
    nesteddeploy:"holds target/deploy" recent:"used within 3d" \
    fresh:"used within 3d" rootwt:"a root" \
    submod:"cannot prove worktree"
do
    check "worktree keeps ${pair%%:*} (${pair#*:})" kept "${pair%%:*}" "${pair#*:}"
done
check "worktree keeps the main tree" test -d "$repo/.git" -a -z "$(row '^worktree +wt/repo$')"
check "worktree removes exactly the two, never with --force" \
    test "$(grep '^/' "$record/worktree-remove" | sort -u)" = "$repo/.cached
$repo/.pushed" -a "$(grep -Fxc -- --force "$record/worktree-remove")" = 0
out=$(./diskclean "$work/scan")
check "a worktree holding a kept cache is kept" \
    test -n "$(seen 'skip: scan/young (holds a kept dir)')" -a -f "$work/scan/young/node_modules/pkg.js"

bin=$PWD/diskclean
git_q init "$work/g1"
git_q init "$work/g2"
mk_files "$work/g1/package.json" "$work/g1/node_modules/x"
git_q -C "$work/g1" add -f node_modules/x
GIT_DIR=$work/g2/.git "$bin" -d 0 "$work/g1" >/dev/null
check "a caller's GIT_DIR is ignored" test -e "$work/g1/node_modules/x"

mk_files "$work/cw/package.json" "$work/cw/node_modules/x/f"
(cd "$work/cw/node_modules/x" && "$bin" -d 0 "$work/cw" >/dev/null)
check "keeps a candidate holding the cwd" test -d "$work/cw/node_modules/x"

for n in 1 2
do
    mk_files "$work/pp$n/package.json" "$work/pp$n/node_modules/x"
done
"$bin" -d 0 "$work/pp1" >/dev/full 2>&1
check "a full stdout does not fail the run" test $? = 0
mk_files "$work/pp2/b/package.json" "$work/pp2/b/node_modules/x"
"$bin" -d 0 "$work/pp2" | true
check "a closed pipe does not stop the run" \
    test ! -e "$work/pp2/node_modules" -a ! -e "$work/pp2/b/node_modules"

if (( fail ))
then
    exit 1
fi
echo "all passed"
