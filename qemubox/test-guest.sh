guest_mounts_test() {
    local dir="$fixture/guest-mounts" path
    mkdir -p "$dir"/{config,tmp,existing,project}
    chmod 750 "$dir/existing"
    touch "$dir/project/.qemuboxrc"
    printf 'qbx0\t/host/rw\t%s/existing/new/nested\trw\n' "$dir" \
        > "$dir/config/mounts"
    printf 'qbx1\t/host/ro\t%s/project\tro\n' "$dir" >> "$dir/config/mounts"
    printf 'cfg\t/host/config\t/run/qemubox/config\tro\n' \
        >> "$dir/config/mounts"
    printf 'root\t/host/rootfs\t/.qemubox/lower\tro\n' \
        >> "$dir/config/mounts"
    mkdir -p "$dir/capture"
    touch "$dir/capture/capture.png"
    printf 'capture\t/host/capture\t%s/capture\tro\n' "$dir" \
        >> "$dir/config/mounts"
    mkdir -p "$dir/project/space dir/node_modules"
    printf '%s\0' tmpfs "$dir/project/space dir/node_modules" \
        > "$dir/config/ephemeral"
    echo 24576 > "$dir/config/memory"
    awk '/^read -r memory / {emit=1}
        /^mkdir -p .*home_dir/ {exit} emit {print}' "$here/guest-init" |
        sed "s|/tmp/|$dir/tmp/|g;
             s| tmpfs /tmp$| tmpfs $dir/tmp|;
             s|/var/lib/qemubox|$dir/disk|g;
             s|/run/qemubox/config|$dir/config|g" > "$dir/mounts-init"
    mount() { printf '%s\n' "$*" >> "$QEMUBOX_TEST_MOUNTS"; }
    export -f mount
    export QEMUBOX_TEST_MOUNTS="$dir/mounts"
    user_uid=$(id -u) user_gid=$(id -g) bash -e "$dir/mounts-init"
    grep -Fxq -- "-t virtiofs -o rw qbx0 $dir/existing/new/nested" \
        "$dir/mounts"
    grep -Fxq -- "-t virtiofs -o ro qbx1 $dir/project" "$dir/mounts"
    grep -Fxq -- "--bind /dev/null $dir/project/.qemuboxrc" "$dir/mounts"
    grep -Fxq -- "-o remount,bind,ro $dir/project/.qemuboxrc" "$dir/mounts"
    grep -Fxq -- "--bind $dir/capture/capture.png $dir/tmp/capture.png" \
        "$dir/mounts"
    grep -Fxq -- "-o remount,bind,ro $dir/tmp/capture.png" "$dir/mounts"
    [[ "$(stat -c %a "$dir/existing")" = 750 ]]
    [[ "$(stat -c %a "$dir/existing/new")" = 755 ]]
    [[ "$(stat -c %u:%g "$dir/existing/new")" = "$(id -u):$(id -g)" ]]
    [[ "$(grep -c -- '-t tmpfs ' "$dir/mounts")" = 1 ]]
    ! grep -q -- ' ro cfg ' "$dir/mounts"
    ! grep -q -- ' ro root ' "$dir/mounts"
    path=$(tail -1 "$dir/mounts")
    [[ "$path" == "--bind $dir/tmp/qemubox-builds/"* ]]
    [[ "$path" == *" $dir/project/space dir/node_modules" ]]
    : > "$dir/mounts"
    printf '%s\0' disk "$dir/project/space dir/node_modules" \
        > "$dir/config/ephemeral"
    user_uid=$(id -u) user_gid=$(id -g) bash -e "$dir/mounts-init"
    [[ "$(tail -1 "$dir/mounts")" == "--bind $dir/disk/builds/"* ]]
    printf '%s\0' tmpfs > "$dir/config/ephemeral"
    : > "$dir/mounts"
    user_uid=$(id -u) user_gid=$(id -g) bash -e "$dir/mounts-init"
    ! grep -q qemubox-builds "$dir/mounts"
    mount() { return 32; }
    export -f mount
    if user_uid=$(id -u) user_gid=$(id -g) bash -e "$dir/mounts-init"
    then
        return 1
    else
        [[ "$?" = 32 ]]
    fi
}
regression 'guest mounts preserve parent modes, rc masks and build backing' \
    guest_mounts_test

guest_home_test() {
    local dir="$fixture/guest-home" rel
    mkdir -p "$dir"/{config,etc,mnt/qemubox-home/.gnupg,mnt/qemubox-history,tmp}
    mkdir -p "$dir/home/.claude/sessions"
    chmod 700 "$dir/home/.claude/sessions"
    printf 'public key\n' > "$dir/config/authorized_keys"
    {
        printf 'guest guidance\n'
        head -c 30000 /dev/zero | tr '\0' x
        printf '\n'
    } > "$dir/config/CLAUDE.md"
    for rel in .claude.json .gitconfig .gnupg/pubring.kbx
    do
        printf 'host config\n' > "$dir/mnt/qemubox-home/$rel"
    done
    mkdir -p "$dir/mnt/qemubox-home/.claude" \
        "$dir/mnt/qemubox-home/.gemini/antigravity-cli"
    printf 'wisdom\n' > "$dir/mnt/qemubox-home/.claude/CLAUDE.md"
    printf '{"model":"opus"}\n' > "$dir/mnt/qemubox-home/.claude/settings.json"
    printf '{"model":"m"}\n' \
        > "$dir/mnt/qemubox-home/.gemini/antigravity-cli/settings.json"
    printf 'token\n' \
        > "$dir/mnt/qemubox-home/.gemini/antigravity-cli/antigravity-oauth-token"
    printf 'unified\n' \
        > "$dir/mnt/qemubox-home/.gemini/antigravity-cli/antigravity-oauth-token-unified"
    mkdir -p "$dir/home/.claude/hooks" "$dir/home/.gemini/config"
    printf '{"kronael":{"Stop":[]}}\n' \
        > "$dir/home/.claude/hooks/agy-hooks.json"
    printf '{"other":{"Stop":[]}}\n' > "$dir/home/.gemini/config/hooks.json"
    touch "$dir/mnt/qemubox-history/history"
    awk '/^mkdir -p .*home_dir.*ssh/ {emit=1}
        /ssh_host_ed25519_key/ {exit} emit {print}' "$here/guest-init" |
        sed "s|/run/qemubox/config|$dir/config|g;
             s|/etc/|$dir/etc/|g;
             s|/mnt/|$dir/mnt/|g;
             s|/tmp/host-claude.json|$dir/tmp/host-claude.json|g" \
        > "$dir/home-init"
    mount() { printf '%s\n' "$*" >> "$QEMUBOX_TEST_MOUNTS"; }
    runuser() {
        if [[ "$*" = '-u guest -- /usr/local/bin/qemubox-codex-bridge' ]]
        then
            touch "$QEMUBOX_TEST_MOUNTS.bridge"
        else
            shift 3
            "$@"
        fi
    }
    mountpoint() { [[ "$2" = "$dir/home/.claude" ]]; }
    export dir
    export -f mount mountpoint runuser
    export QEMUBOX_TEST_MOUNTS="$dir/mounts"
    username=guest user_uid=$(id -u) user_gid=$(id -g) \
        home_dir="$dir/home" mode=trusted bash -e "$dir/home-init"
    [[ "$(stat -c %a "$dir/home/.claude/sessions")" = 700 ]]
    [[ ! -e "$dir/home/.claude/CLAUDE.md" && ! -e "$dir/home/.claude/settings.json" ]]
    [[ -f "$dir/mounts.bridge" ]]
    [[ "$(stat -c %a "$dir/home/.ssh/authorized_keys")" = 600 ]]
    [[ "$(stat -c %a "$dir/home/.ssh")" = 700 ]]
    [[ "$(stat -c %a "$dir/home/.gnupg")" = 700 ]]
    local gpg_conf="$dir/home/.gnupg/gpg.conf"
    [[ "$(stat -c '%u:%g:%a' "$gpg_conf")" = "$(id -u):$(id -g):600" ]]
    [[ "$(<"$gpg_conf")" = no-autostart ]]
    cmp "$dir/config/CLAUDE.md" "$dir/etc/claude-code/CLAUDE.md"
    for rel in .gitconfig .gnupg/pubring.kbx
    do
        [[ "$(readlink "$dir/home/$rel")" = "$dir/mnt/qemubox-home/$rel" ]]
    done
    [[ "$(readlink "$dir/tmp/host-claude.json")" = \
        "$dir/mnt/qemubox-home/.claude.json" ]]
    for rel in .bash_history .zsh_history
    do
        grep -Fxq -- "--bind $dir/mnt/qemubox-history/history $dir/home/$rel" \
            "$dir/mounts"
    done
    local session_mount="-t tmpfs -o mode=0700,uid=$(id -u),gid=$(id -g)"
    grep -Fxq -- "$session_mount tmpfs $dir/home/.claude/sessions" \
        "$dir/mounts"
    grep -Fxq wisdom "$dir/etc/qemubox/AGENTS.md"
    cmp "$dir/mnt/qemubox-home/.gemini/antigravity-cli/antigravity-oauth-token" \
        "$dir/home/.gemini/antigravity-cli/antigravity-oauth-token"
    [[ "$(stat -c %a "$dir/home/.gemini/antigravity-cli/antigravity-oauth-token")" = 600 ]]
    cmp "$dir/mnt/qemubox-home/.gemini/antigravity-cli/antigravity-oauth-token-unified" \
        "$dir/home/.gemini/antigravity-cli/antigravity-oauth-token-unified"
    [[ ! -e "$dir/home/.gemini/antigravity-cli/antigravity-oauth-token-unified-session" ]]
    grep -Fxq 'guest guidance' "$dir/etc/qemubox/AGENTS.md"
    [[ "$(readlink "$dir/home/.pi/agent/AGENTS.md")" = \
        "$dir/etc/qemubox/AGENTS.md" ]]
    local rules="$dir/home/.gemini/config/rules"
    grep -Fxq 'guest guidance' "$rules/qemubox.md"
    if grep -Fxq wisdom "$rules/qemubox.md"; then return 1; fi
    grep -Fxq 'trigger: always_on' "$rules/qemubox.md"
    grep -Fxq 'trigger: always_on' "$rules/qemubox-wisdom.md"
    [[ "$(tail -n +5 "$rules/qemubox-wisdom.md")" = wisdom ]]
    [[ "$(stat -c %s "$rules/qemubox-wisdom.md")" -lt 24000 ]]
    [[ "$(stat -c %a "$dir/home/.gemini/antigravity-cli/settings.json")" = 600 ]]
    [[ "$(jq -c . "$dir/home/.gemini/antigravity-cli/settings.json")" = \
        '{"showFeedbackSurvey":false,"toolPermission":"always-proceed"}' ]]
    [[ "$(jq -c '[.kronael, .other]' \
        "$dir/home/.gemini/config/hooks.json")" = \
        '[{"Stop":[]},{"Stop":[]}]' ]]
    [[ -z "$(ls "$dir/home/.gemini/config" | grep -v '^hooks.json$\|^rules$')" ]]
    grep -Fxq 'guest - nofile 1048576' "$dir/etc/security/limits.d/90-qemubox.conf"
    grep -Fxq 'guest - memlock unlimited' \
        "$dir/etc/security/limits.d/90-qemubox.conf"
    : > "$dir/mounts"
    rm "$dir/mounts.bridge"
    mkdir -p "$dir/untrusted/.claude/hooks"
    cp "$dir/home/.claude/hooks/agy-hooks.json" "$dir/untrusted/.claude/hooks/"
    mkdir -p "$dir/untrusted/.gemini/antigravity-cli"
    printf '{"modelProvider":"gemini"}\n' \
        > "$dir/untrusted/.gemini/antigravity-cli/settings.json"
    username=guest user_uid=$(id -u) user_gid=$(id -g) \
        home_dir="$dir/untrusted" mode=untrusted bash -e "$dir/home-init"
    [[ ! -e "$dir/untrusted/.claude/sessions" ]]
    [[ ! -e "$dir/untrusted/.gemini/config/hooks.json" ]]
    [[ ! -e "$dir/untrusted/.gitconfig" ]]
    [[ ! -e "$dir/untrusted/.gnupg/gpg.conf" ]]
    [[ ! -s "$dir/mounts" ]]
    [[ ! -e "$dir/mounts.bridge" ]]
    if grep -Fxq wisdom "$dir/etc/qemubox/AGENTS.md"; then return 1; fi
    grep -Fxq 'guest guidance' "$dir/etc/qemubox/AGENTS.md"
    [[ "$(jq -r '.model // "none"' \
        "$dir/untrusted/.gemini/antigravity-cli/settings.json")" = none ]]
    [[ "$(jq -r '.modelProvider // "none"' \
        "$dir/untrusted/.gemini/antigravity-cli/settings.json")" = none ]]
    [[ "$(jq -r .toolPermission \
        "$dir/untrusted/.gemini/antigravity-cli/settings.json")" = \
        always-proceed ]]
    mkdir -p "$dir/rohome/.gemini/config"
    chmod 555 "$dir/rohome/.gemini/config"
    local warned
    warned=$(username=guest user_uid=$(id -u) user_gid=$(id -g) \
        home_dir="$dir/rohome" mode=untrusted bash -e "$dir/home-init" 2>&1)
    chmod 755 "$dir/rohome/.gemini/config"
    grep -Fq 'qemubox-init: agy rule not written' <<< "$warned"
    [[ -f "$dir/rohome/.gemini/antigravity-cli/settings.json" ]]
    mkdir -p "$dir/linkhome/.claude/hooks" "$dir/linkhome/.gemini/config" \
        "$dir/managed"
    gpg_conf="$dir/linkhome/.gnupg/gpg.conf"
    mkdir -p "$dir/linkhome/.gnupg"
    printf '# no-autostart\narmor' > "$gpg_conf"
    cp "$dir/home/.claude/hooks/agy-hooks.json" "$dir/linkhome/.claude/hooks/"
    printf '{"other":{"Stop":[]}}\n' > "$dir/managed/hooks.json"
    ln -s "$dir/managed/hooks.json" "$dir/linkhome/.gemini/config/hooks.json"
    username=guest user_uid=$(id -u) user_gid=$(id -g) \
        home_dir="$dir/linkhome" mode=trusted bash -e "$dir/home-init"
    [[ "$(<"$gpg_conf")" = $'# no-autostart\narmor\nno-autostart' ]]
    cp "$gpg_conf" "$dir/expected-gpg.conf"
    mkdir -p "$dir/linkhome/.gemini/antigravity-cli"
    printf '{"keep":1,"toolPermission":"ask"}\n' > "$dir/managed/settings.json"
    rm "$dir/linkhome/.gemini/antigravity-cli/settings.json"
    ln -s "$dir/managed/settings.json" \
        "$dir/linkhome/.gemini/antigravity-cli/settings.json"
    username=guest user_uid=$(id -u) user_gid=$(id -g) \
        home_dir="$dir/linkhome" mode=trusted bash -e "$dir/home-init"
    cmp "$dir/expected-gpg.conf" "$gpg_conf"
    [[ "$(readlink "$dir/linkhome/.gemini/antigravity-cli/settings.json")" = \
        "$dir/managed/settings.json" ]]
    [[ "$(jq -c '[.keep, .toolPermission]' "$dir/managed/settings.json")" = \
        '[1,"always-proceed"]' ]]
    [[ "$(stat -c %a "$dir/managed/settings.json")" = 600 ]]
    [[ "$(jq -c 'has("statusLine")' "$dir/managed/settings.json")" = false ]]
    [[ "$(jq -c 'has("statusLine")' \
        "$dir/untrusted/.gemini/antigravity-cli/settings.json")" = false ]]
    for rel in CLAUDE.md settings.json
    do
        cmp "$dir/mnt/qemubox-home/.claude/$rel" "$dir/linkhome/.claude/$rel"
        [[ "$(stat -c '%u:%g:%a' "$dir/linkhome/.claude/$rel")" = "$(id -u):$(id -g):600" ]]
    done
    [[ ! -e "$dir/untrusted/.claude/CLAUDE.md" ]]
    rm "$dir/mnt/qemubox-home/.claude/settings.json"
    username=guest user_uid=$(id -u) user_gid=$(id -g) \
        home_dir="$dir/linkhome" mode=trusted bash -e "$dir/home-init"
    [[ -e "$dir/linkhome/.claude/CLAUDE.md" && ! -e "$dir/linkhome/.claude/settings.json" ]]
    username=guest user_uid=$(id -u) user_gid=$(id -g) \
        home_dir="$dir/newhome" mode=trusted bash -e "$dir/home-init"
    [[ "$(stat -c %a "$dir/newhome/.claude")" = 700 ]]
    mkdir -p "$dir/statushome/.claude/hooks"
    : > "$dir/statushome/.claude/hooks/statusline.py"
    username=guest user_uid=$(id -u) user_gid=$(id -g) \
        home_dir="$dir/statushome" mode=trusted bash -e "$dir/home-init"
    [[ "$(jq -c .statusLine \
        "$dir/statushome/.gemini/antigravity-cli/settings.json")" = \
        '{"type":"command","command":"python3 ~/.claude/hooks/statusline.py"}' ]]
    [[ "$(jq -c 'has("statusLine")' \
        "$dir/home/.gemini/antigravity-cli/settings.json")" = false ]]
    [[ "$(readlink "$dir/linkhome/.gemini/config/hooks.json")" = \
        "$dir/managed/hooks.json" ]]
    [[ "$(jq -c '[.kronael, .other]' "$dir/managed/hooks.json")" = \
        '[{"Stop":[]},{"Stop":[]}]' ]]
    [[ -z "$(ls "$dir/managed" | grep -v '^hooks.json$\|^settings.json$')" ]]
}
regression 'guest home shares guidance and history, with private sessions' \
    guest_home_test

guest_services_test() (
    local dir="$fixture/guest-services" runner
    mkdir -p "$dir"/{bin,cgroup,sessions}
    echo 0 > "$dir/cgroup/memory.current"
    printf 'file 0\nshmem 0\n' > "$dir/cgroup/memory.stat"
    cat > "$dir/bin/docker" <<'EOF'
#!/bin/sh
test -f "$QEMUBOX_TEST_SERVICES/docker-ready"
EOF
    cat > "$dir/bin/sshd" <<'EOF'
#!/bin/sh
test "$1" != -t || exit 0
printf '%s\n' "$$" > "$QEMUBOX_TEST_SERVICES/sshd-pid"
exec sleep 30
EOF
    chmod +x "$dir/bin/"*
    printf '%s\n' 'set -Eeuo pipefail' \
        'sshd_pid=""' \
        'reclaim_pid=""' \
        'sleep 30 & docker_pid=$!' \
        'echo "$docker_pid" > "$QEMUBOX_TEST_SERVICES/docker-pid"' \
        'trap '\''kill "$docker_pid" "$sshd_pid" "$reclaim_pid" 2>/dev/null || true'\'' EXIT' \
        > "$dir/services-init"
    awk '/^reclaim_memory_loop\(\)/ {emit=1}
        /^shutdown\(\)/ {exit} emit {print}' "$here/guest-init" |
        sed "s|/sys/fs/cgroup/qemubox|$dir/cgroup|g" \
        >> "$dir/services-init"
    awk '/ssh_host_ed25519_key/ {emit=1} emit {print}' "$here/guest-init" |
        sed "s|/usr/sbin/sshd|$dir/bin/sshd|g;
             s|/sys/fs/cgroup/qemubox/sessions|$dir/sessions|g;
             s|/run/qemubox/ready|$dir/ready|g" >> "$dir/services-init"
    ssh-keygen() { :; }
    sleep() {
        if [[ "$1" = 60 ]]
        then
            command sleep 0.05
        else
            command sleep "$@"
        fi
    }
    export -f ssh-keygen sleep
    export QEMUBOX_TEST_SERVICES="$dir"
    PATH="$dir/bin:$PATH" bash "$dir/services-init" > "$dir/output" 2>&1 &
    runner=$!
    trap 'kill "$runner" 2>/dev/null || true
        wait "$runner" 2>/dev/null || true' EXIT
    for ((i=0; i<100; i++))
    do
        [[ ! -f "$dir/sshd-pid" || ! -f "$dir/ready" ]] || break
        sleep 0.01
    done
    [[ -s "$dir/sshd-pid" && -f "$dir/ready" ]]
    [[ ! -e "$dir/docker-ready" ]]
    [[ "$(cat "$dir/sessions/cgroup.procs")" = "$(cat "$dir/sshd-pid")" ]]
    touch "$dir/docker-ready"
    sleep 0.1
    kill -TERM "$(cat "$dir/sshd-pid")"
    if wait "$runner"
    then
        return 1
    else
        [[ "$?" = 1 ]]
    fi
    grep -Fxq 'qemubox: ready' "$dir/output"
    grep -q 'required service exited with status ' "$dir/output"
    rm "$dir/ready"
    rm "$dir/docker-ready" "$dir/sshd-pid"
    PATH="$dir/bin:$PATH" bash "$dir/services-init" > "$dir/output" 2>&1 &
    runner=$!
    for ((i=0; i<100; i++))
    do
        [[ ! -f "$dir/ready" ]] || break
        sleep 0.01
    done
    [[ -f "$dir/ready" && ! -f "$dir/docker-ready" ]]
    kill -TERM "$(cat "$dir/docker-pid")"
    if wait "$runner"
    then
        return 1
    else
        [[ "$?" = 1 ]]
    fi
    grep -Fxq 'qemubox: ready' "$dir/output"
    rm "$dir/ready"
    touch "$dir/docker-ready"
    echo 9223372036854775807 > "$dir/cgroup/memory.current"
    ln -s /dev/full "$dir/cgroup/memory.reclaim"
    PATH="$dir/bin:$PATH" bash "$dir/services-init" > "$dir/output" 2>&1 &
    runner=$!
    if wait "$runner"
    then
        return 1
    else
        [[ "$?" = 1 ]]
    fi
    grep -q 'No space left on device' "$dir/output"
    grep -q 'memory.reclaim failed:' "$dir/output"
    grep -q 'required service exited with status 1' "$dir/output"
    trap - EXIT
)
regression 'SSH readiness precedes Docker readiness and service exits fail' \
    guest_services_test
