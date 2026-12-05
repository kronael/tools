(
    set -e
    export QEMUBOX_HOME="$fixture/cli-state" STUB="$fixture/cli"
    export CLAUDE_CODE_OAUTH_TOKEN='zzsecret-oat $x' \
        OPENAI_API_KEY='zzsecret-openai $x' CODEX_API_KEY='zzsecret-codex $x' \
        GH_TOKEN='zzsecret-gh $x' MYSECRET='zzsecret-my $x' RCPROBE=probe \
        ANTHROPIC_API_KEY='zzsecret-anthropic $x' GEMINI_API_KEY='zzsecret-gemini $x'
    unset GITHUB_TOKEN
    mkdir -p "$STUB/bin" "$QEMUBOX_HOME/cli"
    for binary in qemu-system-x86_64 qemu-img systemd-run journalctl; do
        printf '#!/bin/sh\nexit 99\n' > "$STUB/bin/$binary"
        chmod +x "$STUB/bin/$binary"
    done
    printf '#!/bin/sh\n[ "$2" != is-active ] || echo active\n' > "$STUB/bin/systemctl"
    printf '#!/bin/sh\necho yes\n' > "$STUB/bin/loginctl"
    printf '#!/bin/sh\n' > "$STUB/bin/ss"
    chmod +x "$STUB/bin/systemctl" "$STUB/bin/loginctl" "$STUB/bin/ss"
    cat > "$STUB/bin/ssh" <<'STUB'
#!/usr/bin/env bash
set -e
printf '%s\n' "$*" >> "$STUB/ssh.log"
command=${!#}
case "$command" in
    'umask 077 && cat > /dev/shm/qemubox-env.'*) cat > "$STUB/env" ;;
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
    bash "$here/qemubox" -T -n cli -x claude </dev/null > "$STUB/output" 2>&1
    grep -qE '&& cd /tmp/work && exec claude --model ' "$STUB/command"
    rm "$HOME/.claude/projects/-tmp-work/session.jsonl"
    rmdir "$HOME/.claude/projects/-tmp-work"
    grep -qxF 'export CLAUDE_CODE_OAUTH_TOKEN=zzsecret-oat\ \$x' "$STUB/env"
    if grep -qE 'ANTHROPIC_API_KEY|GEMINI_API_KEY' "$STUB/env"; then exit 1; fi
    bash "$here/qemubox" -T -n cli -x pi </dev/null > "$STUB/output" 2>&1
    grep -qE '&& cd /tmp/work && exec pi$' "$STUB/command"
    grep -qxF 'export ANTHROPIC_API_KEY=zzsecret-anthropic\ \$x' "$STUB/env"
    grep -qxF 'export GEMINI_API_KEY=zzsecret-gemini\ \$x' "$STUB/env"
    bash "$here/qemubox" -T -n cli -x agy </dev/null > "$STUB/output" 2>&1
    grep -qE '&& cd /tmp/work && exec agy$' "$STUB/command"
    grep -qxF 'export GEMINI_API_KEY=zzsecret-gemini\ \$x' "$STUB/env"
    if grep -q ANTHROPIC_API_KEY "$STUB/env"; then exit 1; fi
    bash "$here/qemubox" -T -n cli -x agy -e GEMINI_API_KEY=session </dev/null > "$STUB/output" 2>&1
    [ "$(grep -c '^export GEMINI_API_KEY=' "$STUB/env")" = 1 ]
    grep -qxF 'export GEMINI_API_KEY=session' "$STUB/env"
    bash "$here/qemubox" -T -U -n cli -x pi -e GEMINI_API_KEY </dev/null > "$STUB/output" 2>&1
    if grep -qE 'ANTHROPIC_API_KEY|GEMINI_API_KEY' "$STUB/env"; then exit 1; fi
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
    bash "$here/qemubox" -T -n cli codex --model gpt-6.2-astra </dev/null > "$STUB/output" 2>&1
    grep -qE '&& exec codex --model gpt-6.2-astra$' "$STUB/command"
    bash "$here/qemubox" -T -n cli -x gpt </dev/null > "$STUB/output" 2>&1
    grep -qE '&& exec codex -m gpt-6.2-astra -c model_reasoning_effort=high$' "$STUB/command"
    bash "$here/qemubox" -T -n cli opus --effort xhigh </dev/null > "$STUB/output" 2>&1
    grep -qE '&& exec claude --model claude-opus-5-5 --effort high --effort xhigh$' "$STUB/command"
    bash "$here/qemubox" -T -n cli codex -c model_reasoning_effort=xhigh </dev/null > "$STUB/output" 2>&1
    grep -qE '&& exec codex -m gpt-6.2-sol -c model_reasoning_effort=high -c model_reasoning_effort=xhigh$' "$STUB/command"
    bash "$here/qemubox" -T -n cli codex --model gpt-6.1-terra -c model_reasoning_effort=high </dev/null > "$STUB/output" 2>&1
    grep -qE '&& exec codex --model gpt-6.1-terra -c model_reasoning_effort=high$' "$STUB/command"
    printf '%s\n' '-v /:rw' > "$PROJ/.qemuboxrc"
    if (cd "$PROJ" && bash "$here/qemubox" -n cli exec true) </dev/null > "$STUB/output" 2>&1
    then
        exit 1
    else
        [ "$?" = 2 ]
    fi
    rm "$PROJ/.qemuboxrc"
    grep -q 'refusing to mount sensitive path /;' "$STUB/output"
) > "$fixture/cli.log" 2>&1
[ "$?" -eq 0 ] && ok || { cat "$fixture/cli.log"; bad "CLI rc precedence, agent tokens, -U, exit, HUP, TERM and stdin"; }
