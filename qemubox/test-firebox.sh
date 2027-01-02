firebox_run_test() {
    export STUB="$fixture/firebox" QEMUBOX_HOME="$fixture/firebox-state"
    export CLAUDE_CODE_OAUTH_TOKEN=zzsecret GH_TOKEN=zzsecret
    mkdir -p "$STUB/bin" "$QEMUBOX_HOME"
    ln -s "$here/qemubox" "$STUB/firebox"
    printf '#!/bin/sh\nexit 0\n' > "$STUB/bin/qemu-system-x86_64"
    printf '#!/bin/sh\necho yes\n' > "$STUB/bin/loginctl"
    printf '#!/bin/sh\nexit 99\n' > "$STUB/bin/systemd-run"
    cat > "$STUB/bin/systemctl" <<'EOF'
#!/bin/sh
echo "$*" >> "$STUB/systemctl.log"
case "$*" in *is-active*) [ -e "$STUB/down" ] && echo inactive || echo active ;; esac
EOF
    cat > "$STUB/bin/ssh" <<'EOF'
#!/usr/bin/env bash
case "${!#}" in
    'umask 077 && cat > '*) cat > "$STUB/env" ;;
    'test -e /tmp/work/ready') [ -s "$STUB/session" ] ;;
    '. /dev/shm/qemubox-env.'*)
        [ -z "${STUB_RC:-}" ] || exit "$STUB_RC"
        printf '\033]52;c;eA==\a'
        read -r -t 1 line
        printf '%s' "$line" > "$STUB/typed"
        printf '%s\n' "$@" > "$STUB/session"
        exec sleep 20 ;;
    *) exit 2 ;;
esac
EOF
    cat > "$STUB/bin/xpra" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$@" > "$STUB/viewer"
dir=$(dirname "${2#socket://}")
for ((i=0; i<200; i++)); do [ ! -S "$dir/filter.sock" ] || break; sleep 0.05; done
[ -S "$dir/filter.sock" ] && touch "$dir/xpra.sock" "$STUB/filtered"
[ -z "${STUB_HOLD:-}" ] || { echo "$$" > "$STUB/viewer.pid"; exec sleep 20; }
EOF
    chmod +x "$STUB/bin/"*
    export PATH="$STUB/bin:$PATH"
    if bash "$STUB/firebox" -v /etc > "$STUB/output" 2>&1; then exit 1; fi
    if bash "$STUB/firebox" start kept > "$STUB/output" 2>&1; then exit 1; fi
    grep -q 'usage: qemubox start' "$STUB/output"
    [ -z "$(find "$QEMUBOX_HOME" -mindepth 1 -maxdepth 1 -name 'firebox-*')" ]
    printf '%s\n' '-v /etc' '-e LEAK=zzsecret' QEMUBOX_MEM=bad > "$HOME/.qemuboxrc"
    printf '%s\n' '-e LEAK=zzsecret' QEMUBOX_MEM=bad > "$PROJ/.qemuboxrc"

    (cd "$PROJ" && echo typed | bash "$STUB/firebox" -n kept --swap 4096 'https://example.com/?a=1&b=2') \
        > "$STUB/output" 2>&1
    [ ! -s "$STUB/typed" ]
    grep -qF '^[]52;c;eA==^G' "$STUB/output"
    if grep -q $'\033' "$STUB/output"; then exit 1; fi
    [ -z "$(find "$QEMUBOX_HOME/.locks" -name 'firebox-*')" ]
    tail -1 "$STUB/session" |
        grep -qF '&& mkdir -p /tmp/work && cd /tmp/work && exec firebox-session https://example.com/\?a=1\&b=2'
    grep -qE '^127\.0\.0\.1:1080:.*/firebox-[a-z]+-[a-z]+/filter\.sock$' "$STUB/session"
    grep -qE '^.*/xpra\.sock:/tmp/work/xpra\.sock$' "$STUB/session"
    for flag in --clipboard=no --file-transfer=no --control=no --microphone=disabled --webcam=no --bind=none
    do
        grep -qx -- "$flag" "$STUB/viewer"
    done
    [ -e "$STUB/filtered" ]
    if grep -rq zzsecret "$STUB/env" "$STUB/session" "$STUB/output"; then exit 1; fi
    grep -qE '^--user stop qemubox@firebox-' "$STUB/systemctl.log"
    [ -z "$(find "$QEMUBOX_HOME" -mindepth 1 -maxdepth 1 -name 'firebox-*')" ]

    rm "$STUB/session"
    if STUB_RC=127 bash "$STUB/firebox" </dev/null > "$STUB/output" 2>&1; then exit 1; fi
    [ -z "$(find "$QEMUBOX_HOME" -mindepth 1 -maxdepth 1 -name 'firebox-*')" ]

    touch "$STUB/down"
    if QEMUBOX_DOCKER=missing-docker bash "$STUB/firebox" </dev/null > "$STUB/output" 2>&1; then exit 1; fi
    grep -q 'Missing: missing-docker' "$STUB/output"
    [ -z "$(find "$QEMUBOX_HOME" -mindepth 1 -maxdepth 1 -name 'firebox-*')" ]
    rm "$STUB/down"

    rm "$STUB/viewer"
    STUB_HOLD=1 bash "$STUB/firebox" </dev/null > "$STUB/output" 2>&1 &
    local parent=$! i
    for ((i=0; i<200; i++)); do [ ! -s "$STUB/viewer" ] || break; sleep 0.05; done
    kill -TERM "$parent"
    sleep 0.01
    kill -TERM "$parent" 2>/dev/null || true
    if wait "$parent"; then exit 1; else [ "$?" = 143 ]; fi
    if pgrep -f "$QEMUBOX_HOME/.*/filter.sock"; then exit 1; fi
    if kill -0 "$(cat "$STUB/viewer.pid")" 2>/dev/null; then exit 1; fi
    [ -z "$(find "$QEMUBOX_HOME" -mindepth 1 -maxdepth 1 -name 'firebox-*')" ]

    local long
    long="$fixture/$(printf 'x%.0s' {1..90})"
    mkdir "$long"
    if STUB_HOLD=1 QEMUBOX_HOME="$long" timeout 15 bash "$STUB/firebox" </dev/null > "$STUB/output" 2>&1
    then
        exit 1
    else
        [ "$?" = 1 ]
    fi
    grep -q 'path too long' "$STUB/output"
    [ -z "$(find "$long" -mindepth 1 -maxdepth 1 -name 'firebox-*')" ]

    rm "$STUB/bin/xpra" "$HOME/.qemuboxrc" "$PROJ/.qemuboxrc"
    mkdir "$STUB/tools"
    ln -s /usr/bin/* "$STUB/tools"
    rm -f "$STUB/tools/xpra"
    if PATH="$STUB/bin:$STUB/tools" bash "$STUB/firebox" </dev/null > "$STUB/output" 2>&1; then exit 1; fi
    grep -q 'xpra is missing' "$STUB/output"
}
regression 'firebox reads no rc file, passes no secret and deletes its box however it ends' \
    firebox_run_test

firebox_boot_test() {
    regression_setup
    missing_deps() { :; }
    stage_capture() { touch "$fixture/captured"; }
    firebox=1; untrusted=1; network=""; tmp_session=1; primary="$TMP_WORKDIR"; SWAP=0
    extra_dirs=(); gcloud_creds=""
    mount_tags=(); mount_srcs=(); mount_dests=(); mount_modes=()
    name=$(random_name)
    [[ "$name" = firebox-* ]]
    if (start_box "$name") 2> "$fixture/old-image"; then exit 1; fi
    grep -q 'no firebox-session.*make -C qemubox image' "$fixture/old-image"
    mkdir -p "$ROOT/base/fixture/rootfs/usr/local/bin"
    touch "$ROOT/base/fixture/rootfs/usr/local/bin/firebox-session"
    start_box "$name"
    unlock_box
    [ ! -e "$fixture/captured" ]
    [ "$(cut -f1 "$ROOT/$name/config/mounts" | xargs)" = 'cfg root' ]
    [ "$(cat "$ROOT/$name/net")" = off ]
    [ "$(cat "$ROOT/$name/config/swap")" = 0 ]
}
regression 'firebox refuses an image without its session; its VM has no host file and no network' \
    firebox_boot_test

firebox_wait_test() (
    SECONDS=0
    polls=0
    ssh_plain_box() { polls=$((polls + 1)); SECONDS=$((SECONDS + 60)); ((polls > 9)); }
    session_pid=$BASHPID
    name=firebox-slow
    if show_window "$fixture/none.sock" 2> "$fixture/slow"; then exit 1; fi
    grep -q 'xpra did not start' "$fixture/slow"
    [ "$polls" = 2 ]
)
regression 'firebox stops waiting when xpra never starts' firebox_wait_test

firebox_lock_test() {
    regression_setup
    firebox=1; filter_pid=""; viewer_pid=""; session_pid=""
    name=firebox-locked
    mkdir -p "$ROOT/.locks"
    touch "$ROOT/.locks/$name"
    lock_box() { return 1; }
    if (exec 3>&2; leave_session); then exit 1; fi
    [ -e "$ROOT/.locks/$name" ]
}
regression 'firebox keeps a lock file that another command holds' firebox_lock_test

firebox_hangup_test() {
    regression_setup
    firebox=1; filter_pid=""; viewer_pid=""; session_pid=""
    name=firebox-closing
    remove_box() { kill -HUP "$BASHPID"; touch "$fixture/removed"; }
    (exec 3>&2; trap 'exit 129' HUP; leave_session)
    [ -e "$fixture/removed" ]
    [ ! -e "$ROOT/.locks/$name" ]
}
regression 'closing the terminal during firebox cleanup does not stop the cleanup' firebox_hangup_test

filter_test() (
    [ "$(filter_ask is_global "$fixture/filter-real")" = '2 2 2 2 2 2' ]
    # Loopback stands in for the internet, which a unit test cannot reach.
    [ "$(filter_ask is_loopback "$fixture/filter-loop")" = '0 0 2 2 2 2' ]
)
filter_ask() {
    declare -f filter_net | sed "s/is_global/$1/" > "$fixture/filter.sh"
    (source "$fixture/filter.sh"; filter_net "$2") &
    local server=$!
    python3 -I - "$2" <<'PY'
import ipaddress
import pathlib
import socket
import sys
import time

with socket.create_server(("127.0.0.1", 0)) as web:
    port = web.getsockname()[1]
    codes = []
    for host in ["127.0.0.1", "localhost", "0.0.0.0", "10.0.2.2", "192.168.1.1", "::1"]:
        try:
            raw = ipaddress.ip_address(host).packed
            target = bytes([1 if len(raw) == 4 else 4]) + raw
        except ValueError:
            target = bytes([3, len(host)]) + host.encode()
        for _ in range(100):
            if pathlib.Path(sys.argv[1]).is_socket():
                break
            time.sleep(0.05)
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(10)
            while sock.connect_ex(sys.argv[1]):
                time.sleep(0.05)
            sock.sendall(b"\5\1\0")
            assert sock.recv(2) == b"\5\0"
            sock.sendall(b"\5\1\0" + target + port.to_bytes(2, "big"))
            code = sock.recv(10)[1]
            if code == 0:
                peer = web.accept()[0]
                sock.sendall(b"ping")
                assert peer.recv(4) == b"ping"
                peer.sendall(b"pong")
                peer.close()
                assert sock.recv(4) == b"pong"
            codes.append(str(code))
    print(*codes)
PY
    kill "$server"
}
regression 'the firebox filter refuses the host and private addresses and relays the rest' filter_test

firebox_session_test() {
    local bin="$fixture/session-bin" work="$fixture/session-work"
    local url="https://example.com/?a=1&b='2' \$(id) ;#ž"
    mkdir -p "$bin" "$work"
    cat > "$bin/xpra" <<'EOF'
#!/usr/bin/env python3
import shlex, subprocess, sys
for arg in sys.argv[1:]:
    if arg.startswith(("--start=", "--start-child=")):
        subprocess.run(shlex.split(arg.split("=", 1)[1]), check=True)
open("xpra", "w").write(" ".join(sys.argv[1:]))
EOF
    printf '#!/bin/sh\nprintf "%%s\\n" "$HOME" "$@" > firefox\n' > "$bin/firefox-esr"
    chmod +x "$bin/"*
    chmod 755 "$work"
    (cd "$work" && LC_ALL=C PATH="$bin:$PATH" timeout 10 bash "$here/firebox-session" "$url")
    [ "$(cat "$work/firefox")" = "$work"$'\n--profile\n'"$work/profile"$'\n'"$url" ]
    [ -e "$work/ready" ]
    [ "$(stat -c %a "$work")" = 700 ]
    if grep -q -- --bind-tcp "$work/xpra"; then exit 1; fi
    grep -qF 'network.proxy.socks_remote_dns", true' "$work/profile/user.js"
}
regression 'the firebox session keeps its profile in the working dir and passes a URL unchanged' \
    firebox_session_test

firebox_image_test() {
    grep -q 'firefox-esr xpra ' "$here/Dockerfile"
    grep -qxF 'COPY qemubox/firebox-session /usr/local/bin/firebox-session' "$here/Dockerfile"
    grep -qF 'ln -sf $(name) "$(PREFIX)/firebox"' "$here/Makefile"
}
regression 'the image holds the firebox session and make installs its launcher' firebox_image_test
