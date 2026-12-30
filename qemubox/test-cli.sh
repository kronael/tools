(
    set -e
    export QEMUBOX_HOME="$fixture/cli-state" STUB="$fixture/cli"
    export CLAUDE_CODE_OAUTH_TOKEN='zzsecret-oat $x' \
        OPENAI_API_KEY='zzsecret-openai $x' CODEX_API_KEY='zzsecret-codex $x' \
        GH_TOKEN='zzsecret-gh $x' MYSECRET='zzsecret-my $x' RCPROBE=probe \
        ANTHROPIC_API_KEY='zzsecret-anthropic $x' GEMINI_API_KEY='zzsecret-gemini $x'
    unset GITHUB_TOKEN
    mkdir -p "$STUB/bin" "$QEMUBOX_HOME/cli"
    for binary in qemu-system-x86_64 qemu-img journalctl gpg-connect-agent; do
        printf '#!/bin/sh\nexit 99\n' > "$STUB/bin/$binary"
        chmod +x "$STUB/bin/$binary"
    done
    cat > "$STUB/bin/systemd-run" <<'STUB'
#!/bin/sh
case " $* " in
    *' --unit=qemubox-fwd@cli.service '*) printf '%s\n' "$@" > "$STUB/fwd" ;;
    *) exit 99 ;;
esac
STUB
    cat > "$STUB/bin/systemctl" <<'STUB'
#!/bin/sh
case "$*" in
    '--user start qemubox-fwd@cli.service'|'--user restart qemubox-fwd@cli.service') [ -e "$STUB/fwd" ] || exit 5 ;;
    *is-active*) echo active ;;
esac
STUB
    printf '#!/bin/sh\necho "$STUB/S.gpg-agent.extra"\n' > "$STUB/bin/gpgconf"
    printf '#!/bin/sh\n[ -e "$SSH_AUTH_SOCK" ] || exit 2\n' > "$STUB/bin/ssh-add"
    printf '#!/bin/sh\necho yes\n' > "$STUB/bin/loginctl"
    printf '#!/bin/sh\n' > "$STUB/bin/ss"
    chmod +x "$STUB/bin/"*
    cat > "$STUB/bin/ssh" <<'STUB'
#!/usr/bin/env bash
set -e
printf '%s\n' "$*" >> "$STUB/ssh.log"
command=${!#}
case "$command" in
    'umask 077 && cat > /dev/shm/qemubox-env.'*) cat > "$STUB/env" ;;
    'umask 077 && new='*) HOME="$STUB/guest" sh -c "$command" ;;
    '. /dev/shm/qemubox-env.'*)
        echo "$command" > "$STUB/command"
        case "$command" in *'&& exec cat') cat ;; esac
        if [ -n "${STUB_HOLD:-}" ]; then
            trap 'exit 143' TERM
            sleep 10 &
            child=$!
            trap 'kill "$child"; wait "$child" || true; exit 143' TERM
            wait "$child"
        fi
        exit "${STUB_RC:-0}" ;;
    *) echo "unexpected SSH command: $command" >&2; exit 2 ;;
esac
STUB
    chmod +x "$STUB/bin/ssh"
    export PATH="$STUB/bin:$PATH"
    for suffix in $'\t' $'\n'
    do
        invalid_path="$PROJ$suffix"
        mkdir -p "$invalid_path"
        for mode in volume project
        do
            if [ "$mode" = volume ]
            then
                invalid_args=(-v "$invalid_path" "$PROJ")
            else
                invalid_args=("$invalid_path")
            fi
            if bash "$here/qemubox" "${invalid_args[@]}" \
                </dev/null > "$STUB/output" 2>&1
            then
                exit 1
            else
                [ "$?" = 2 ]
            fi
            grep -q 'containing tab or newline' "$STUB/output"
        done
    done
    printf '%s\n' '-n global' '-d codex' > "$HOME/.qemuboxrc"
    bash "$here/qemubox" -g -e MYSECRET -n cli "$PROJ" </dev/null > "$STUB/output" 2>&1
    grep -qE '^\. (/dev/shm/qemubox-env\.[0-9]+) && rm -f \1 && cd [^ ]+ && exec codex -m gpt-6.2-sol -c model_reasoning_effort=high$' \
        "$STUB/command"
    grep -qE "/\.gnupg/S\.gpg-agent:$STUB/S\.gpg-agent\.extra$" "$STUB/fwd"
    grep -qE '^export SSH_AUTH_SOCK=.*/\.ssh/agent\.sock$' "$STUB/env"
    grep -qF 'ln -sfn "$SSH_AUTH_SOCK" ~/.ssh/agent.sock' "$STUB/fwd"
    (
        unset CLAUDE_CODE_OAUTH_TOKEN OPENAI_API_KEY CODEX_API_KEY GH_TOKEN MYSECRET
        . "$STUB/env"
        [ "$CLAUDE_CODE_OAUTH_TOKEN" = 'zzsecret-oat $x' ]
        [ "$OPENAI_API_KEY" = 'zzsecret-openai $x' ]
        [ "$CODEX_API_KEY" = 'zzsecret-codex $x' ]
        [ "$GH_TOKEN" = 'zzsecret-gh $x' ]
        [ "$MYSECRET" = 'zzsecret-my $x' ]
        [ "$CLAUDE_SANDBOX:$CARGO_TARGET_DIR" = qemubox:/tmp/cargo-target ]
        [ "$CODEX_SQLITE_HOME" = /tmp/codex-sqlite ]
    )
    if grep -q -- ' -t ' "$STUB/ssh.log"; then exit 1; fi
    mkdir -p "$QEMUBOX_HOME/cli/config"
    printf '%s\n' "$PROJ" > "$QEMUBOX_HOME/cli/config/workdir"
    touch "$QEMUBOX_HOME/cli/upper.raw"
    echo trusted > "$QEMUBOX_HOME/cli/trust"
    rm "$STUB/command"
    (cd / && bash "$here/qemubox" start qemubox-cli </dev/null > "$STUB/output" 2>&1)
    grep -qE "&& cd $(printf '%q' "$PROJ") && exec codex " "$STUB/command"
    tail -1 "$STUB/ssh.log" | grep -qF "$QEMUBOX_HOME/cli/"
    rm "$QEMUBOX_HOME/cli/upper.raw" "$QEMUBOX_HOME/cli/trust"
    [ "$(cat "$QEMUBOX_HOME/cli/idle")" = 1200 ]
    bash "$here/qemubox" -T -n cli exec true </dev/null > "$STUB/output" 2>&1
    grep -qE '^\. (/dev/shm/qemubox-env\.[0-9]+) && rm -f \1 && mkdir -p /tmp/work && cd /tmp/work && exec codex ' "$STUB/command"
    if bash "$here/qemubox" -T -n cli exec true "$PROJ" </dev/null > "$STUB/output" 2>&1; then
        exit 1
    else
        [ "$?" = 2 ]
    fi
    grep -q 'use -v' "$STUB/output"
    mkdir -p "$HOME/.claude/projects/-tmp-work"
    touch "$HOME/.claude/projects/-tmp-work/session.jsonl"
    bash "$here/qemubox" -T -n cli -d claude </dev/null > "$STUB/output" 2>&1
    grep -qE '&& cd /tmp/work && exec claude --model ' "$STUB/command"
    rm "$HOME/.claude/projects/-tmp-work/session.jsonl"
    rmdir "$HOME/.claude/projects/-tmp-work"
    past="$HOME/.claude/projects/${PROJ//[^A-Za-z0-9]/-}"
    mkdir -p "$past"
    touch "$past/session.jsonl" "$QEMUBOX_HOME/cli/upper.raw"
    echo quarantine > "$QEMUBOX_HOME/cli/trust"
    for flag in -Q --quarantine
    do
        bash "$here/qemubox" "$flag" -n cli -d claude "$PROJ" </dev/null > "$STUB/output" 2>&1
        grep -qE '&& exec claude --model ' "$STUB/command"
    done
    printf '%s\n' -Q > "$PROJ/.qemuboxrc"
    bash "$here/qemubox" -n cli -d claude "$PROJ" </dev/null > "$STUB/output" 2>&1
    rm "$PROJ/.qemuboxrc"
    if bash "$here/qemubox" -n cli -d claude "$PROJ" </dev/null > "$STUB/output" 2>&1; then exit 1; fi
    grep -qF 'disk trust is quarantine, requested trusted' "$STUB/output"
    rm "$past/session.jsonl" "$QEMUBOX_HOME/cli/upper.raw" "$QEMUBOX_HOME/cli/trust"
    rmdir "$past"
    grep -qxF 'export CLAUDE_CODE_OAUTH_TOKEN=zzsecret-oat\ \$x' "$STUB/env"
    if grep -qE 'ANTHROPIC_API_KEY|GEMINI_API_KEY' "$STUB/env"; then exit 1; fi
    bash "$here/qemubox" -T -n cli -d pi </dev/null > "$STUB/output" 2>&1
    grep -qE '&& cd /tmp/work && exec pi$' "$STUB/command"
    grep -qxF 'export ANTHROPIC_API_KEY=zzsecret-anthropic\ \$x' "$STUB/env"
    grep -qxF 'export GEMINI_API_KEY=zzsecret-gemini\ \$x' "$STUB/env"
    bash "$here/qemubox" -T -n cli -d agy </dev/null > "$STUB/output" 2>&1
    grep -qE '&& cd /tmp/work && exec agy$' "$STUB/command"
    if grep -qE 'ANTHROPIC_API_KEY|GEMINI_API_KEY' "$STUB/env"; then exit 1; fi
    bash "$here/qemubox" -T -n cli -d agy -e GEMINI_API_KEY=session -e SSH_AUTH_SOCK=/own \
        </dev/null > "$STUB/output" 2>&1
    [ "$(. "$STUB/env" && echo "$SSH_AUTH_SOCK")" = /own ]
    [ "$(grep -c '^export GEMINI_API_KEY=' "$STUB/env")" = 1 ]
    grep -qxF 'export GEMINI_API_KEY=session' "$STUB/env"
    rm "$STUB/fwd"
    bash "$here/qemubox" -T -U -n cli -d pi -e GEMINI_API_KEY </dev/null > "$STUB/output" 2>&1
    if grep -qE 'ANTHROPIC_API_KEY|GEMINI_API_KEY|SSH_AUTH_SOCK' "$STUB/env"; then exit 1; fi
    [ ! -e "$STUB/fwd" ]
    printf '%s\n' '-e CLAUDE_CODE_OAUTH_TOKEN' '-e RCPROBE' > "$PROJ/.qemuboxrc"
    (cd "$PROJ" && bash "$here/qemubox" -U -g -n cli exec true) </dev/null > "$STUB/output" 2>&1
    rm "$PROJ/.qemuboxrc"
    grep -qxF 'export RCPROBE=probe' "$STUB/env"
    if grep -q zzsecret "$STUB/env"; then exit 1; fi
    export STUB_RC=17
    if bash "$here/qemubox" -n cli exec true </dev/null > "$STUB/output" 2>&1; then
        exit 1
    else
        [ "$?" = 17 ]
    fi
    unset STUB_RC
    bash "$here/qemubox" -n cli -d exec printf '%s' $'first\nsecond' \
        </dev/null > "$STUB/output" 2>&1
    grep -Fq -- "exec printf %s \$'first\\nsecond'" "$STUB/command"
    rm "$QEMUBOX_HOME/cli/idle"
    for linger in 1234567890 12x -1
    do
        if QEMUBOX_LINGER="$linger" bash "$here/qemubox" -n cli exec true </dev/null > "$STUB/output" 2>&1
        then
            exit 1
        else
            [ "$?" = 2 ]
        fi
        grep -q 'QEMUBOX_LINGER must be whole seconds' "$STUB/output"
    done
    [ ! -e "$QEMUBOX_HOME/cli/idle" ]
    for signal in HUP TERM; do
        rm -f "$STUB/command" "$QEMUBOX_HOME/cli/idle"
        STUB_HOLD=1 bash "$here/qemubox" -n cli exec true </dev/null > "$STUB/output" 2>&1 &
        parent=$!
        for ((i=0;i<100;i++)); do
            [ ! -f "$STUB/command" ] || break
            sleep 0.01
        done
        [ -f "$STUB/command" ]
        grep -qF "/dev/shm/qemubox-env.$parent " "$STUB/command"
        kill -"$signal" "$parent"
        if wait "$parent"; then exit 1; else
            code=$?
            [ "$signal:$code" = HUP:129 ] || [ "$signal:$code" = TERM:143 ]
        fi
        [ -f "$QEMUBOX_HOME/cli/idle" ]
    done
    if grep -q zzsecret "$STUB/ssh.log"; then exit 1; fi
    rm "$HOME/.qemuboxrc"
    printf 'stdin-marker\n' > "$STUB/input"
    (cd "$PROJ" && bash "$here/qemubox" -U -n cli exec cat) \
        < "$STUB/input" > "$STUB/stdout" 2> "$STUB/output"
    cmp "$STUB/input" "$STUB/stdout"
    bash "$here/qemubox" -T -n cli codex --model gpt-6.3-astra </dev/null > "$STUB/output" 2>&1
    grep -qE '&& exec codex --model gpt-6.3-astra$' "$STUB/command"
    bash "$here/qemubox" -T -n cli -d gpt </dev/null > "$STUB/output" 2>&1
    grep -qE '&& exec codex -m gpt-6.3-astra -c model_reasoning_effort=high$' "$STUB/command"
    bash "$here/qemubox" -T -n cli opus --effort xhigh </dev/null > "$STUB/output" 2>&1
    grep -qE '&& exec claude --model claude-opus-5-6 --effort high --effort xhigh$' "$STUB/command"
    bash "$here/qemubox" -T -n cli codex -c model_reasoning_effort=xhigh </dev/null > "$STUB/output" 2>&1
    grep -qE '&& exec codex -m gpt-6.2-sol -c model_reasoning_effort=high -c model_reasoning_effort=xhigh$' "$STUB/command"
    bash "$here/qemubox" -T -n cli codex --model gpt-6.1-terra -c model_reasoning_effort=high </dev/null > "$STUB/output" 2>&1
    grep -qE '&& exec codex --model gpt-6.1-terra -c model_reasoning_effort=high$' "$STUB/command"
    # -A copies the host's public SSH files; a private key and a plain or -U session copy nothing.
    mkdir -p "$HOME/.ssh/config.d" "$STUB/guest/.ssh"
    printf 'Include config.d/*\n' > "$HOME/.ssh/config"
    printf 'Host probe\n User guest\n' > "$HOME/.ssh/config.d/probe"
    echo hostline > "$HOME/.ssh/known_hosts"
    echo public > "$HOME/.ssh/id_probe.pub"
    echo zzsecret-key > "$HOME/.ssh/id_probe"
    echo guestline > "$STUB/guest/.ssh/known_hosts"
    bash "$here/qemubox" -T -n cli exec true </dev/null > "$STUB/output" 2>&1
    touch "$STUB/agent-one"
    export SSH_AUTH_SOCK="$STUB/agent-one"
    bash "$here/qemubox" -T -U -A -n cli exec true </dev/null > "$STUB/output" 2>&1
    [ "$(ls "$STUB/guest/.ssh")" = known_hosts ]
    [ ! -L "$QEMUBOX_HOME/cli/ssh-agent" ]
    bash "$here/qemubox" -T -A -n cli exec true </dev/null > "$STUB/output" 2>&1
    [ "$(readlink "$QEMUBOX_HOME/cli/ssh-agent")" = "$STUB/agent-one" ]
    mv "$HOME/.ssh/config.d/probe" "$HOME/.ssh/config.d/renamed"
    bash "$here/qemubox" -T -A -n cli exec true </dev/null > "$STUB/output" 2>&1
    if grep -qE -- '(^| )-(A|R) ' "$STUB/ssh.log"; then exit 1; fi
    [ "$(ls "$STUB/guest/.ssh/config.d")" = renamed ]
    [ -z "$(find "$STUB/guest/.ssh" -name '.new.*')" ]
    cmp "$HOME/.ssh/config" "$STUB/guest/.ssh/config"
    cmp "$HOME/.ssh/config.d/renamed" "$STUB/guest/.ssh/config.d/renamed"
    cmp "$HOME/.ssh/known_hosts" "$STUB/guest/.ssh/known_hosts2"
    cmp "$HOME/.ssh/id_probe.pub" "$STUB/guest/.ssh/id_probe.pub"
    grep -qx guestline "$STUB/guest/.ssh/known_hosts"
    [ ! -e "$STUB/guest/.ssh/id_probe" ]
    find "$HOME/.ssh" -delete
    # Resource flags and .qemuboxrc KEY=value lines. Validity is the oracle:
    # a bad value that loses on precedence must not fail the run.
    run_res() { (cd "$PROJ" && "$@" bash "$here/qemubox" -n cli exec true) </dev/null > "$STUB/output" 2>&1; }
    run_res env
    for flag in cpus mem swap disk
    do
        bad=bad
        [ "$flag" != disk ] || bad=0G
        if (cd "$PROJ" && bash "$here/qemubox" --"$flag" "$bad" -n cli exec true) \
            </dev/null > "$STUB/output" 2>&1
        then
            exit 1
        else
            [ "$?" = 2 ]
        fi
        grep -q "QEMUBOX_${flag^^} must" "$STUB/output"
    done
    (cd "$PROJ" && bash "$here/qemubox" --cpus 2 --mem 2048 --swap 0 --disk 10G -n cli exec true) \
        </dev/null > "$STUB/output" 2>&1
    if (cd "$PROJ" && bash "$here/qemubox" --cpus) </dev/null > "$STUB/output" 2>&1
    then exit 1; fi
    grep -q 'needs a value' "$STUB/output"
    # Launcher options end at the tool name or exec: the guest keeps --mem and the
    # last spelling of a resource wins, in either order.
    (cd "$PROJ" && bash "$here/qemubox" -n cli exec printf --mem) </dev/null > "$STUB/output" 2>&1
    if grep -q 'needs a value' "$STUB/output"; then exit 1; fi
    (cd "$PROJ" && bash "$here/qemubox" -m invalid --mem 2048 -n cli exec true) \
        </dev/null > "$STUB/output" 2>&1
    (cd "$PROJ" && bash "$here/qemubox" --mem invalid -m 2048 -n cli exec true) \
        </dev/null > "$STUB/output" 2>&1
    printf '%s\n' '# comment' 'QEMUBOX_MEM=bad' > "$PROJ/.qemuboxrc"
    run_res env && exit 1
    grep -q 'QEMUBOX_MEM must' "$STUB/output"
    printf '%s\n' 'QEMUBOX_MEM="2048"' "QEMUBOX_DISK='10G'" 'QEMUBOX_SWAP=0' > "$PROJ/.qemuboxrc"
    run_res env
    printf '%s\n' 'QEMUBOX_MEM=bad' 'QEMUBOX_QEMU=/bin/evil' 'FOO=bar' > "$PROJ/.qemuboxrc"
    run_res env QEMUBOX_MEM=2048
    grep -q 'ignoring QEMUBOX_QEMU in project .qemuboxrc' "$STUB/output"
    grep -q 'ignoring FOO in project .qemuboxrc' "$STUB/output"
    printf '%s\n' 'QEMUBOX_MEM=bad' > "$PROJ/.qemuboxrc"
    (cd "$PROJ" && bash "$here/qemubox" --mem 2048 -n cli exec true) </dev/null > "$STUB/output" 2>&1
    run_res env QEMUBOX_MEM=2048
    printf '%s\n' 'QEMUBOX_MEM=2048' > "$PROJ/.qemuboxrc"
    run_res env QEMUBOX_MEM=bad && exit 1
    (cd "$PROJ" && QEMUBOX_MEM=bad bash "$here/qemubox" --mem 2048 -n cli exec true) </dev/null > "$STUB/output" 2>&1
    if (cd "$PROJ" && bash "$here/qemubox" --mem bad -n cli exec true) </dev/null > "$STUB/output" 2>&1
    then exit 1; fi
    rm "$PROJ/.qemuboxrc"
    printf '%s\n' 'QEMUBOX_MEM=bad' > "$HOME/.qemuboxrc"
    run_res env && exit 1
    printf '%s\n' 'QEMUBOX_MEM=2048' > "$PROJ/.qemuboxrc"
    run_res env
    rm "$PROJ/.qemuboxrc"
    run_res env QEMUBOX_MEM=2048
    printf '%s\n' 'QEMUBOX_MEM=2048' 'QEMUBOX_QEMU=/bin/true' 'FOO=bar' '-n global' > "$HOME/.qemuboxrc"
    run_res env > /dev/null
    grep -q 'ignoring FOO in ~/.qemuboxrc' "$STUB/output"
    rm "$HOME/.qemuboxrc"
    # Short forms set the same four values as the long ones.
    for pair in c:cpus m:mem z:disk
    do
        short=${pair%%:*}; long=${pair#*:}
        bad=bad
        [ "$long" != disk ] || bad=0G
        for f in -"$short" --"$long"
        do
            if (cd "$PROJ" && bash "$here/qemubox" "$f" "$bad" -n cli exec true) \
                </dev/null > "$STUB/output" 2>&1
            then
                exit 1
            else
                [ "$?" = 2 ]
            fi
            grep -q "QEMUBOX_${long^^} must" "$STUB/output"
        done
        printf '%s\n' "-$short $bad" > "$PROJ/.qemuboxrc"
        run_res env && exit 1
        grep -q "QEMUBOX_${long^^} must" "$STUB/output"
        if [ "$long" != disk ]
        then
            run_res env "QEMUBOX_${long^^}=2"
        else
            run_res env QEMUBOX_DISK=10G
        fi
        rm "$PROJ/.qemuboxrc"
    done
    (cd "$PROJ" && bash "$here/qemubox" -c 2 -m 2048 --swap 0 -z 10G -n cli exec true) \
        </dev/null > "$STUB/output" 2>&1
    printf '%s\n' '-m bad' > "$PROJ/.qemuboxrc"
    (cd "$PROJ" && bash "$here/qemubox" -m 2048 -n cli exec true) </dev/null > "$STUB/output" 2>&1
    (cd "$PROJ" && QEMUBOX_MEM=2048 bash "$here/qemubox" -n cli exec true) </dev/null > "$STUB/output" 2>&1
    rm "$PROJ/.qemuboxrc"
    printf '%s\n' '-v /:rw' > "$PROJ/.qemuboxrc"
    if (cd "$PROJ" && bash "$here/qemubox" -n cli exec true) </dev/null > "$STUB/output" 2>&1
    then
        exit 1
    else
        [ "$?" = 2 ]
    fi
    rm "$PROJ/.qemuboxrc"
    grep -q 'refusing to mount sensitive path /;' "$STUB/output"
    printf '%s\n' '-m bad' > "$HOME/.qemuboxrc"
    run_res env && exit 1
    run_res env QEMUBOX_MEM=3072
    printf '%s\n' 'QEMUBOX_MEM=2048' > "$PROJ/.qemuboxrc"
    run_res env
    rm "$PROJ/.qemuboxrc"
    (cd "$PROJ" && bash "$here/qemubox" -m 2048 -n cli exec true) </dev/null > "$STUB/output" 2>&1
    : > "$HOME/.qemuboxrc"
    touch "$PROJ/review.ts"
    (cd "$PROJ" && bash "$here/qemubox" -n cli pi --extension ./review.ts) \
        </dev/null > "$STUB/output" 2>&1
    grep -qE "cd [^ ]+ && exec pi --extension \\./review\\.ts$" "$STUB/command"
    (cd "$PROJ" && bash "$here/qemubox" -n cli mzsh) </dev/null > "$STUB/output" 2>&1
    grep -qE "&& exec env ZDOTDIR=/etc/zsh/mobile zsh -l$" "$STUB/command"
) > "$fixture/cli.log" 2>&1
[ "$?" -eq 0 ] && ok || { cat "$fixture/cli.log"; bad "CLI rc precedence, agent tokens, -U, exit, HUP, TERM and stdin"; }
