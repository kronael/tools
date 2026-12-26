#!/usr/bin/env bash
set -uo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT

mkdir -p "$fixture/unit-bin"
printf '#!/bin/sh\n[ "$1" = --help ] || exit 1\necho --readonly\n' > "$fixture/unit-bin/virtiofsd"
chmod +x "$fixture/unit-bin/virtiofsd"
export PATH="$fixture/unit-bin:$PATH"

unset QEMUBOX_CPUS QEMUBOX_MEM QEMUBOX_SWAP QEMUBOX_DISK
export HOME="$fixture/home"
export GNUPGHOME="$fixture/gnupg"
export QEMUBOX_HOME="$fixture/state"
mkdir -p "$HOME/.claude" "$HOME/.codex" "$HOME/.agents" "$QEMUBOX_HOME"
PROJ="$fixture/proj"; mkdir -p "$PROJ"

# shellcheck disable=SC1090
QEMUBOX_LIB=1 . "$here/qemubox"
set +e
unexpected_docker() {
    echo 'A unit test attempted an unstubbed Docker command' >&2
    return 99
}
QEMUBOX_DOCKER=unexpected_docker

systemd_log="$fixture/systemd.log"
systemctl() {
    printf 'systemctl %s\n' "$*" >> "$systemd_log"
    case "$2" in
        is-active) echo inactive; return 3 ;;
        show) echo "${memory_current:-[not set]}" ;;
    esac
}
systemd-run() {
    printf 'systemd-run %s\n' "$*" >> "$systemd_log"
    local arg
    for arg in "$@"
    do
        case "$arg" in
            --socket-path=*)
                python3 - "${arg#*=}" <<'PY'
import socket
import sys
with socket.socket(socket.AF_UNIX) as sock:
    sock.bind(sys.argv[1])
PY
                ;;
        esac
    done
}
journalctl() { printf 'journalctl %s\n' "$*" >> "$systemd_log"; }
loginctl() { echo yes; }
ss() { :; }
timeout() {
    if [[ "$2" = ssh ]]
    then
        return 0
    fi
    command timeout "$@"
}
fake_qemu="$fixture/fake-qemu"
printf '#!/bin/sh\nprintf "%%s\\n" "$@" > "$QEMU_ARGS"\n' > "$fake_qemu"
chmod +x "$fake_qemu"

pass=0; fail=0
ok()   { pass=$((pass+1)); }
bad()  { fail=$((fail+1)); echo "FAIL: $1" >&2; }
eq()   { [ "$2" = "$3" ] && ok || bad "$1: expected '$3' got '$2'"; }
true_() { if eval "$2"; then ok; else bad "$1"; fi; }
false_(){ if eval "$2"; then bad "$1"; else ok; fi; }

exits() { ( eval "$2" ) >/dev/null 2>&1; [ "$?" = "$1" ] && ok || bad "$3"; }

regression() {
    (set -e; "$2") > "$fixture/regression.log" 2>&1
    if [ "$?" = 0 ]; then ok; else cat "$fixture/regression.log"; bad "$1"; fi
}


listen_unix() {
    python3 -c 'import socket, sys
for path in sys.argv[1:]:
    socket.socket(socket.AF_UNIX).bind(path)' "$@"
}

regression_setup() {
    ROOT="$fixture/refine-$BASHPID"
    mkdir -p "$ROOT/base/fixture/rootfs/opt/qemubox" "$ROOT/base/kernel/fixture"
    touch "$ROOT/base/fixture/rootfs/opt/qemubox/memory-hotplug"
    echo fixture > "$ROOT/base/current"
    echo fixture > "$ROOT/base/kernel/current"
    echo complete > "$ROOT/base/fixture/exported"
    for file in bzImage initrd kernel.config
    do
        echo base > "$ROOT/base/kernel/fixture/$file"
    done
    dirs=()
    mkfs.ext4() { :; }
}

eq "box_name plain" "$(box_name repo)" "repo"
eq "box_name slash->dash" "$(box_name a/b)" "a-b"
eq "box_name default" "$(box_name)" "default"

if command -v zsh >/dev/null && [[ -r /usr/share/zsh-autosuggestions/zsh-autosuggestions.zsh ]]
then
    mkdir "$fixture/phone"
    sed 's|/run/qemubox/config/identity|"$ZDOTDIR/identity"|' "$here/mzshrc" > "$fixture/phone/.zshrc"
    printf '%s\n' user 1000 1000 /home/u box guest test-host > "$fixture/phone/identity"
    eq "phone prompt uses the host on line 7" \
        "$(ZDOTDIR="$fixture/phone" zsh -ic 'print -r -- "$PROMPT"')" 'test-host%# '
    sed -i '7d' "$fixture/phone/identity"
    eq "phone prompt falls back without line 7" \
        "$(ZDOTDIR="$fixture/phone" zsh -ic 'print -r -- "$PROMPT"')" '%m%# '
else
    echo "skip: phone prompt needs zsh and zsh-autosuggestions"
fi

false_ "rm empty pattern matches nothing"    'rm_matches anything ""'
true_  "rm '\''*'\'' matches all"                 'rm_matches anything "*"'
true_  "rm exact match"                      'rm_matches web-api web-api'
false_ "rm exact does not substring-match"   'rm_matches web-api-facade web-api'
true_  "rm glob star"                        'rm_matches repo-1 "repo-*"'
false_ "rm glob non-match"                   'rm_matches other "repo-*"'

eq "copy_arg abs"        "$(copy_arg /a/b)" "/a/b"
eq "copy_arg strip :rw"  "$(copy_arg /a/b:rw)" "/a/b"
eq "copy_arg strip :ro"  "$(copy_arg /a/b:ro)" "/a/b"
eq "copy_arg keep inner colon" "$(copy_arg /a:b:rw)" "/a:b"
exits 2 'copy_arg rel' "copy_arg rejects relative path"

exits 2 'apply_flag n ..'       "-n .. rejected"
exits 2 'apply_flag n .'        "-n . rejected"
exits 2 'apply_flag n base'     "-n base rejected"
exits 2 'apply_flag n .locks'   "-n .locks rejected"
exits 2 'apply_flag n ""'       "-n empty rejected"
exits 2 'apply_flag n a/b'      "-n with slash rejected"
true_   "apply_flag n valid" 'apply_flag n goodname'
unknown_home="$fixture/unknown-home"; mkdir -p "$unknown_home"; : > "$unknown_home/.qemuboxrc"
unknown_err=$(HOME="$unknown_home" bash "$here/qemubox" -K </dev/null 2>&1 >/dev/null); unknown_rc=$?
eq "unknown option exits 2" "$unknown_rc" "2"
true_ "unknown option names the flag" '[[ "$unknown_err" == *"unknown option -K"* ]]'

network=1; apply_flag H; eq "-H disables network" "$network" ""
network=1; untrusted=""; apply_flag U
eq "-U disables network" "$network" ""
eq "-U sets untrusted"   "$untrusted" "1"

ssh_agent=1; gcloud_creds=1
envs=("GH_TOKEN=t" "DOCKER_HOST=unix://y" "MYVAR=keep" "CLAUDE_CODE_OAUTH_TOKEN=o"
    "OPENAI_API_KEY=a" "CODEX_API_KEY=c" "ANTHROPIC_API_KEY=n" "GEMINI_API_KEY=g"); warnings=()
apply_untrusted
eq "-U clears ssh_agent"   "$ssh_agent" ""
eq "-U clears gcloud"      "$gcloud_creds" ""
eq "-U drops cred envs and agent tokens, keeps the rest" "${envs[*]}" "MYVAR=keep"
for tool in codex opus pi agy; do
    cmd=(); tool_cmd "$tool"; warnings=(); apply_untrusted
    true_ "-U warns that $tool cannot authenticate" \
        'printf "%s\n" "${warnings[@]}" | grep -q "cannot authenticate"'
done
cmd=(); tool_cmd bash; warnings=(); apply_untrusted
false_ "-U does not warn for a shell" \
    'printf "%s\n" "${warnings[@]}" | grep -q "cannot authenticate"'
cmd=()

p1="$(port_for foo)"; p2="$(port_for foo)"; p3="$(port_for bar)"
eq "port deterministic" "$p1" "$p2"
true_ "port differs by name" '[ "$p1" != "$p3" ]'
true_ "port in widened range" '[ "$p1" -ge 10000 ] && [ "$p1" -le 59999 ]'
mkdir -p "$QEMUBOX_HOME/pbx"; echo 54321 > "$QEMUBOX_HOME/pbx/port"
eq "port_for reads persisted \$dir/port" "$(port_for pbx)" "54321"

source "$here/test-mounts.sh"

run_assemble
persist_builds=""; eph_no_tmpfs=""; stage_ephemeral "$eph"
network=1; gout="$(guest_note myhost "$eph")"
true_ "note names the sandbox"     '[[ "$gout" == *CLAUDE_SANDBOX=qemubox* ]]'
true_ "note names the host"        '[[ "$gout" == *"host \`myhost\`"* ]]'
true_ "note: network on"           '[[ "$gout" == *"Outbound network: on."* ]]'
true_ "note marks the project rw"  '[[ "$gout" == *"- $PROJ (rw) <- same path"* ]]'
true_ "note maps config to host"   '[[ "$gout" == *"- $HOME/.claude (rw) <- same path"* ]]'
true_ "note lists shared history" '[[ "$gout" == *"- $HOME/.claude (rw) <- same path"* ]]'
true_ "note lists the empty dependency dirs" \
    '[[ "$gout" == *"empty box-only mounts."*"  - $PROJ/server/.venv"* ]]'
false_ "note omits a dependency dir absent at launch" '[[ "$gout" == *"$PROJ/.turbo"* ]]'
network=""; gout="$(guest_note myhost "$eph")"
true_ "note: network off"          '[[ "$gout" == *"Outbound network: off."* ]]'
false_ "note names no tmpfs workdir without -T" '[[ "$gout" == *"working dir"* ]]'
for flag in P B; do
    run_assemble
    persist_builds=""; eph_no_tmpfs=""; apply_flag "$flag"
    stage_ephemeral "$eph"; gout="$(guest_note myhost "$eph")"
    false_ "-$flag note claims no empty dependency dir" '[[ "$gout" == *box-only* ]]'
done
persist_builds=""; eph_no_tmpfs=""
dirs=(); apply_flag T
stage_ephemeral "$eph"; gout="$(guest_note myhost "$eph")"
false_ "-T note claims no empty dependency dir" '[[ "$gout" == *box-only* ]]'
true_ "-T note names the tmpfs workdir" \
    '[[ "$gout" == *"working dir /tmp/work is guest tmpfs"* ]]'
tmp_session=""

mkdir -p "$QEMUBOX_HOME/sbx"
sout="$(status_box sbx)"
true_ "status: unit inactive" '[[ "$sout" == *unit=inactive* ]]'
true_ "status: state stopped" '[[ "$sout" == *state=stopped* ]]'
exits 1 'status_box nonexistent-xyz' "status errors on unknown box"

eq "default RAM" "$MEM" "24576"
eq "default CPUs" "$CPUS" "4"
eq "default disk" "$DISK" "40G"
eq "guest user matches host" "$GUEST_USER" "$(id -un)"
eq "guest home matches passwd" "$GUEST_HOME" "$(getent passwd "$(id -u)" | cut -d: -f6)"

(
    set -e
    regression_setup
    mkfs.ext4() { printf '%s\n' "$@" >> "$fixture/mkfs.args"; }
    ensure_box identitybox
    head -4 "$ROOT/identitybox/config/identity" > "$fixture/actual-identity"
    printf '%s\n' "$(id -un)" "$(id -u)" "$(id -g)" "$GUEST_HOME" > "$fixture/want-identity"
    cmp "$fixture/actual-identity" "$fixture/want-identity"
    [ "$(sed -n 7p "$ROOT/identitybox/config/identity")" = "$HOSTNAME" ]
    cmp "$ROOT/identitybox/key.pub" "$ROOT/identitybox/config/authorized_keys"
    [ "$(cat "$ROOT/identitybox/image-id")" = fixture ]
    [ "$(stat -c %s "$ROOT/identitybox/upper.raw")" = 42949672960 ]
    [ "$(tail -1 "$fixture/mkfs.args")" = "$ROOT/identitybox/upper.raw.tmp" ]
    missing_deps() { :; }
    dirs=("$PROJ"); name=identitybox; network=""; untrusted=""
    : > "$systemd_log"
    start_box identitybox
    if flock -n "$ROOT/.locks/identitybox" true; then exit 1; fi
    unlock_box
    grep -qF -- "-E QEMUBOX_HOME=$ROOT -E QEMUBOX_MEM=24576 -E QEMUBOX_CPUS=4 -E QEMUBOX_QEMU=qemu-system-x86_64 " "$systemd_log"
    grep -q -- '-p TimeoutStartSec=180 -p TimeoutStopSec=10 -p TimeoutStopFailureMode=kill' "$systemd_log"
    grep -qFx "$PROJ"$'\t'"$PROJ"$'\t'rw \
        < <(cut -f2- "$ROOT/identitybox/config/mounts")
    [ "$(tail -2 "$ROOT/identitybox/config/mounts" | head -1)" = \
        cfg$'\t'"$ROOT/identitybox/config"$'\t'/run/qemubox/config$'\t'ro ]
    [ "$(tail -1 "$ROOT/identitybox/config/mounts")" = \
        root$'\t'"$ROOT/base/fixture/rootfs"$'\t'/.qemubox/lower$'\t'ro ]
    [ "$(cat "$ROOT/identitybox/net")" = off ]
    grep -q 'CLAUDE_SANDBOX=qemubox' "$ROOT/identitybox/config/CLAUDE.md"
    echo retained > "$ROOT/identitybox/upper.raw"
    ensure_box identitybox
    [ "$(cat "$ROOT/identitybox/upper.raw")" = retained ]
    [ "$(wc -l < "$fixture/mkfs.args")" = 3 ]
    (QEMU="$fake_qemu" QEMU_ARGS="$fixture/qemu.args" run_qemu identitybox)
    grep -Fx -- '-kernel' "$fixture/qemu.args"
    grep -Fx -- '-nodefaults' "$fixture/qemu.args"
    grep -Fx -- 'on,obsolete=deny,elevateprivileges=deny,spawn=deny,resourcecontrol=deny' "$fixture/qemu.args"
    grep -Fx -- '-initrd' "$fixture/qemu.args"
    grep -Fx -- 'console=ttyS0 reboot=t panic=-1 loglevel=5 pci=lastbus=0 ip=10.0.2.15::10.0.2.2:255.255.255.0:qemubox:eth0:off memhp_default_state=online' "$fixture/qemu.args"
    grep -Fx -- 'file=upper.raw,if=virtio,format=raw,discard=unmap,detect-zeroes=unmap' "$fixture/qemu.args"
    grep -Fx -- "$ROOT/base/kernel/fixture/bzImage" "$fixture/qemu.args"
    grep -Fx -- "$ROOT/base/kernel/fixture/initrd" "$fixture/qemu.args"
    grep -Fx -- 'virtio-balloon-pci,free-page-reporting=on' "$fixture/qemu.args"
    grep -Fx -- 'socket,id=cfg,path=cfg.sock' "$fixture/qemu.args"
    grep -Fx -- 'vhost-user-fs-pci,queue-size=1024,chardev=cfg,tag=cfg' \
        "$fixture/qemu.args"
    grep -Fx -- 'memory-backend-memfd,id=mem,size=1024M,share=on' \
        "$fixture/qemu.args"
    grep -Fx -- node,memdev=mem "$fixture/qemu.args"
    [ "$(grep -Fxc -- -chardev "$fixture/qemu.args")" = \
        "$(wc -l < "$ROOT/identitybox/config/mounts")" ]
    grep -Fx -- "user,model=virtio,restrict=on,hostfwd=tcp:127.0.0.1:$(cat "$ROOT/identitybox/port")-:22" "$fixture/qemu.args"
    [ "$(grep -A1 -Fx -- -serial "$fixture/qemu.args" | tail -1)" = stdio ]
    if grep -qE -- '^-(virtfs|daemonize|pidfile)$|seed.iso' "$fixture/qemu.args"; then exit 1; fi
    : > "$systemd_log"
    systemctl() { printf 'systemctl %s\n' "$*" >> "$systemd_log"; echo active; }
    qmp_box() { echo running; }
    rm "$ROOT/identitybox/net"
    start_box identitybox
    unlock_box
    [ ! -e "$ROOT/identitybox/net" ]
    if grep -q systemd-run "$systemd_log"; then exit 1; fi
) >"$fixture/boot-test.log" 2>&1
[ "$?" -eq 0 ] && ok || { cat "$fixture/boot-test.log"; bad "identity and boot"; }
source "$here/test-base.sh"

source "$here/test-lifecycle.sh"
source "$here/test-parity.sh"
source "$here/test-cli.sh"

source "$here/test-refine.sh"
source "$here/test-image.sh"
source "$here/test-guest.sh"
source "$here/test-memory.sh"
source "$here/test-resume.sh"
source "$here/test-boot.sh"
source "$here/test-kernel.sh"

echo "qemubox/test.sh: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
