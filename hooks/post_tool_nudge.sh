#!/bin/bash
# PostToolUse: reflow a written Markdown file, then count the call and hand
# the first call of each 10 minutes and every 100th to stop.py for its
# nudges — non-blocking.
PAYLOAD=$(cat)

# pretool_nudge.py reflows the .md a write tool touched when its repository
# opted in, and turns an approved push or gh call into a grant; the two tests
# spare every other call the Python start-up. Its note is this call's whole
# output: two JSON documents on stdout parse as none.
GRANT_CALL='"command":[[:space:]]*"([^"]* )?(rip|rig|gh) '
if [[ "$PAYLOAD" == *.[mM][dD]\"* || "$PAYLOAD" =~ $GRANT_CALL ]]; then
    NOTE=$(printf '%s\n' "$PAYLOAD" | python3 ~/.claude/hooks/pretool_nudge.py 2>/dev/null)
    if [[ -n "$NOTE" ]]; then
        printf '%s\n' "$NOTE"
        exit 0
    fi
fi

git rev-parse --git-dir >/dev/null 2>&1 || exit 0

if [[ "$PAYLOAD" == *agent_id* ]] && printf '%s\n' "$PAYLOAD" | python3 -c \
    'import json, sys; sys.exit(0 if json.load(sys.stdin).get("agent_id") else 1)' 2>/dev/null
then
    exit 0
fi

# kvs counts under the session in CLAUDE_CODE_SESSION_ID, which Claude Code and
# the adapters set. The counter lives WINDOW seconds, so it reads 1 on the
# first call of each window; a kvs that is missing, slow, failing or answering
# anything but a count ends here.
WINDOW=600
EVERY=100
KVS=$(command -v kvs) || KVS=~/.local/bin/kvs
SESSION=(${CLAUDE_CODE_SESSION_ID:+-s "$CLAUDE_CODE_SESSION_ID"})
calls=$(timeout -k 1 1 "$KVS" "${SESSION[@]}" incr stop-calls -t "$WINDOW" 2>/dev/null) || exit 0
[[ "$calls" =~ ^[0-9]+$ ]] || exit 0
(( calls == 1 || calls % EVERY == 0 )) || exit 0
printf '%s\n' "$PAYLOAD" | python3 ~/.claude/hooks/stop.py 2>/dev/null || true

exit 0
