reset_mounts() { mount_tags=(); mount_srcs=(); mount_dests=(); mount_modes=(); }
mount_mode() {
    local i
    for i in "${!mount_dests[@]}"; do
        [ "${mount_dests[$i]}" = "$1" ] && { printf '%s' "${mount_modes[$i]}"; return; }
    done
}
run_assemble() {
    reset_mounts
    name=testbox; primary="$PROJ"; dirs=("$PROJ")
    gcloud_creds=""; untrusted=""; quarantine=""; extra_dirs=(); extra_modes=()
    eval "${1:-:}"
    assemble_mounts
}
slug_dest="$GUEST_HOME/.claude/projects/${PROJ//\//-}"
LIB="$fixture/lib"; mkdir -p "$LIB"

run_assemble
eq "default: project rw"         "$(mount_mode "$PROJ")" "rw"
for d in .claude .codex .agents; do
    eq "default: $d rw at host path" "$(mount_mode "$HOME/$d")" "rw"
done
eq "default: no .pi mount without a host .pi" "$(mount_mode "$HOME/.pi")" ""
eq "default: no .gemini mount" "$(mount_mode "$HOME/.gemini")" ""
mkdir -p "$HOME/.pi" "$HOME/.gemini"
run_assemble
eq "default: .pi rw at host path when present" "$(mount_mode "$HOME/.pi")" "rw"
eq "default: .gemini is never mounted" "$(mount_mode "$HOME/.gemini")" ""
eq "default: no per-slug mount" "$(mount_mode "$slug_dest")" ""
eq "default: single-file config ro" "$(mount_mode /mnt/qemubox-home)" "ro"
eq "default: shell history rw" "$(mount_mode /mnt/qemubox-history)" "rw"
true_ "history shares host inode" '[ "$HOME/.qemubox_history" -ef "$ROOT/testbox/history/history" ]'
echo history-test >> "$ROOT/testbox/history/history"
eq "history writes reach host" "$(cat "$HOME/.qemubox_history")" "history-test"
mount_args=$(qemu_mount_args)
for i in "${!mount_tags[@]}"; do
    true_ "qemu socket ${mount_dests[$i]}" \
        'grep -Fxq "socket,id=${mount_tags[$i]},path=${mount_tags[$i]}.sock" <<< "$mount_args"'
    true_ "qemu device ${mount_dests[$i]}" \
        'grep -Fxq "vhost-user-fs-pci,queue-size=1024,chardev=${mount_tags[$i]},tag=${mount_tags[$i]}" <<< "$mount_args"'
done
false_ "virtiofs exports use no -virtfs" 'grep -q -- -virtfs <<< "$mount_args"'

mkdir -p "$HOME/.gemini/antigravity-cli"
printf 'wisdom\n' > "$fixture/wisdom.md"
cp "$fixture/wisdom.md" "$HOME/.claude/CLAUDE.md"
printf '{"modelProvider":"gemini"}\n' > "$HOME/.gemini/antigravity-cli/settings.json"
printf 'secret\n' > "$HOME/.gemini/antigravity-cli/oauth.json"
printf 'token\n' > "$HOME/.gemini/antigravity-cli/antigravity-oauth-token"
mkdir "$HOME/.gemini/antigravity-cli/antigravity-oauth-cache"
printf 'unified\n' > "$HOME/.gemini/antigravity-cli/antigravity-oauth-token-unified"
printf '{"fixture":true}\n' > "$HOME/.claude.json"
stage_host_cfg "$ROOT/testbox/hostcfg"
true_ "agy sign-in staged" \
    'cmp "$HOME/.gemini/antigravity-cli/antigravity-oauth-token" "$ROOT/testbox/hostcfg/.gemini/antigravity-cli/antigravity-oauth-token"'
true_ "agy unified sign-in staged" \
    'cmp "$HOME/.gemini/antigravity-cli/antigravity-oauth-token-unified" "$ROOT/testbox/hostcfg/.gemini/antigravity-cli/antigravity-oauth-token-unified"'
true_ "staging copies a regular wisdom file" \
    'cmp "$fixture/wisdom.md" "$ROOT/testbox/hostcfg/.claude/CLAUDE.md"'
rm "$HOME/.claude/CLAUDE.md"
ln -s "$fixture/wisdom.md" "$HOME/.claude/CLAUDE.md"
stage_host_cfg "$ROOT/testbox/hostcfg"
false_ "staging skips a wisdom symlink and drops the stale copy" \
    '[ -e "$ROOT/testbox/hostcfg/.claude/CLAUDE.md" ]'
false_ "agy settings never staged" \
    '[ -e "$ROOT/testbox/hostcfg/.gemini/antigravity-cli/settings.json" ]'
false_ "no other agy file staged" '[ -e "$ROOT/testbox/hostcfg/.gemini/antigravity-cli/oauth.json" ]'
rm "$HOME/.gemini/antigravity-cli/antigravity-oauth-token"
stage_host_cfg "$ROOT/testbox/hostcfg"
false_ "agy sign-in copy dropped when the host has none" \
    '[ -e "$ROOT/testbox/hostcfg/.gemini/antigravity-cli/antigravity-oauth-token" ]'
rm "$HOME/.claude/CLAUDE.md"
stage_host_cfg "$ROOT/testbox/hostcfg"
false_ "staging removes a wisdom copy when the source is gone" '[ -e "$ROOT/testbox/hostcfg/.claude/CLAUDE.md" ]'
true_ "claude.json staged intact" 'cmp "$HOME/.claude.json" "$ROOT/testbox/hostcfg/.claude.json"'
false_ "no gpg home: no key export" '[ -e "$ROOT/testbox/hostcfg/.gnupg/pubring.kbx" ]'
false_ "no gpg home: none created" '[ -e "$GNUPGHOME" ]'
mkdir -m 700 "$GNUPGHOME" "$fixture/gpg-read"
gpg --batch --pinentry-mode loopback --passphrase '' \
    --quick-gen-key fixture ed25519 sign never 2>/dev/null
gpgconf --kill all
gpgconf --remove-socketdir
touch "$ROOT/testbox/hostcfg/.gnupg/pubring.gpg"
stage_host_cfg "$ROOT/testbox/hostcfg"
false_ "staging drops a legacy keyring that would shadow the export" \
    '[ -e "$ROOT/testbox/hostcfg/.gnupg/pubring.gpg" ]'
cp "$ROOT/testbox/hostcfg/.gnupg/pubring.kbx" "$fixture/gpg-read/"
true_ "gpg public keys staged as a keyring" \
    'gpg --homedir "$fixture/gpg-read" --list-keys fixture >/dev/null 2>&1'
printf 'armor\noutput %s\n' "$fixture/gpg-out" > "$GNUPGHOME/gpg.conf"
mkdir -m 700 "$fixture/gpg-conf-read"
stage_host_cfg "$ROOT/testbox/hostcfg"
gpgconf --kill all
gpgconf --remove-socketdir
cp "$ROOT/testbox/hostcfg/.gnupg/pubring.kbx" "$fixture/gpg-conf-read/"
true_ "gpg.conf armor and output do not change the staged keyring" \
    'gpg --homedir "$fixture/gpg-conf-read" --list-keys fixture >/dev/null 2>&1'
false_ "gpg.conf output file is left untouched" '[ -e "$fixture/gpg-out" ]'
rm -f "$GNUPGHOME/gpg.conf"
false_ "history excluded from ro staging" '[ -e "$ROOT/testbox/hostcfg/.qemubox_history" ]'
run_assemble
true_ "history staging supports re-entry" '[ "$HOME/.qemubox_history" -ef "$ROOT/testbox/history/history" ]'

run_assemble 'untrusted=1'
eq   "untrusted: project still rw"     "$(mount_mode "$PROJ")" "rw"
eq   "untrusted: no .claude cfg mount" "$(mount_mode "$HOME/.claude")" ""
eq   "untrusted: no .pi mount"         "$(mount_mode "$HOME/.pi")" ""
eq   "untrusted: no qemubox-home"      "$(mount_mode /mnt/qemubox-home)" ""
eq   "untrusted: no per-slug memory"   "$(mount_mode "$slug_dest")" ""
eq   "untrusted: no history"          "$(mount_mode /mnt/qemubox-history)" ""

mkdir -p "$HOME/.claude"/{projects/-old/memory,plans,jobs,skills/demo,hooks,agents,output-styles,plugins} "$HOME/.codex/sessions"
echo PASTMARK | tee "$HOME/.claude/projects/-old/s.jsonl" "$HOME/.claude/projects/-old/memory/MEMORY.md" \
    "$HOME/.claude/plans/p.md" "$HOME/.claude/jobs/j" "$HOME/.claude/history.jsonl" "$HOME/.claude/LOCAL.md" \
    "$HOME/.claude/.credentials.json" "$HOME/.claude/plugins/data" "$HOME/.claude.json" \
    "$HOME/.codex/sessions/s.jsonl" "$HOME/.pi/s" "$HOME/.qemubox_history" > /dev/null
echo skill > "$HOME/.claude/skills/demo/SKILL.md"
echo wisdom > "$HOME/.claude/CLAUDE.md"
echo '{"model":"opus"}' > "$HOME/.claude/settings.json"
run_assemble 'quarantine=1; name=quarbox'
eq "-Q: project rw" "$(mount_mode "$PROJ")" "rw"
eq "-Q: no .claude share" "$(mount_mode "$HOME/.claude")" ""
for d in skills hooks agents output-styles; do
    eq "-Q: $d ro" "$(mount_mode "$HOME/.claude/$d")" "ro"
done
eq "-Q: only the project is rw" "$(printf '%s\n' "${mount_modes[@]}" | grep -c rw)" 1
eq "-Q: wisdom staged" "$(cat "$ROOT/quarbox/hostcfg/.claude/CLAUDE.md")" wisdom
eq "-Q: settings staged" "$(cat "$ROOT/quarbox/hostcfg/.claude/settings.json")" '{"model":"opus"}'
eq "-Q: no share holds a file of the past" "$(grep -rlF PASTMARK "${mount_srcs[@]}")" ""
run_assemble
true_ "the same search finds the past in a default box" 'grep -rqF PASTMARK "${mount_srcs[@]}"'
rm "$HOME/.claude/settings.json"
ln -s "$HOME/.claude/history.jsonl" "$HOME/.claude/settings.json"
run_assemble 'quarantine=1; name=quarbox'
false_ "-Q: a settings symlink is not followed" '[ -e "$ROOT/quarbox/hostcfg/.claude/settings.json" ]'
rm "$HOME/.claude/settings.json"
run_assemble 'untrusted=1; quarantine=1'
eq "-U wins over -Q" "$(mount_mode "$HOME/.claude/skills")" ""
rm "$HOME/.claude/CLAUDE.md"

run_assemble 'dirs=()'
eq "-T: project not mounted" "$(mount_mode "$PROJ")" ""

run_assemble 'extra_dirs=("'"$LIB"'"); extra_modes=(ro)'
eq "extra -v mount honors ro mode" "$(mount_mode "$LIB")" "ro"

mkdir -p "$PROJ/node_modules/hidden/.cache" "$PROJ/.next" \
    "$PROJ/packages/a/.turbo" "$PROJ/packages/b/.cache" \
    "$PROJ/a/b/c/node_modules" "$PROJ/a/b/c/d/node_modules" \
    "$PROJ/space dir/node_modules" "$PROJ/server/.venv" "$PROJ/build"
dirs=("$PROJ"); persist_builds=""; eph_no_tmpfs=""
eph="$fixture/ephemeral"
stage_ephemeral "$eph"
mapfile -d '' -t paths < "$eph"
eq "default build mode" "${paths[0]}" tmpfs
eq "find prunes matches and caps depth" "${#paths[@]}" 8
for path in node_modules .next packages/a/.turbo packages/b/.cache \
    a/b/c/node_modules 'space dir/node_modules' server/.venv; do
    true_ "ephemeral: $path" 'printf "%s\n" "${paths[@]}" | grep -Fxq "$PROJ/$path"'
done

apply_flag P; stage_ephemeral "$eph"
mapfile -d '' -t paths < "$eph"
eq "-P disables project overmounts" "${#paths[@]}" 1
persist_builds=""; apply_flag B; stage_ephemeral "$eph"
mapfile -d '' -t paths < "$eph"
eq "-B chooses guest disk" "${paths[0]}" disk
eq "-B keeps same build dirs" "${#paths[@]}" 8
dirs=(); stage_ephemeral "$eph"
mapfile -d '' -t paths < "$eph"
eq "-T stages no project overmount" "${#paths[@]}" 1
dirs=("$PROJ"); eph_no_tmpfs=""
exits 1 'set -e; dirs=("$fixture/missing"); stage_ephemeral "$eph"' "failed find stops launch"

tab_dir="$fixture/tab"$'\t'"dir"
mkdir -p "$tab_dir"
exits 2 'add_mount "$tab_dir" /x rw' "a tab in a share path is refused"
exits 2 'add_mount "$PROJ" "$tab_dir" rw' \
    "a tab in a share destination is refused"
newline_dir="$fixture/newline"$'\n'"dir"
mkdir -p "$newline_dir"
exits 2 'add_mount "$newline_dir" /x rw' \
    "a newline in a share source is refused"
exits 2 'add_mount "$PROJ" "$newline_dir" rw' \
    "a newline in a share destination is refused"
comma_dir="$fixture/comma,dir"
mkdir -p "$comma_dir"
true_ "commas in share paths are accepted" \
    'reset_mounts; add_mount "$comma_dir" /comma,dest ro; [ "${mount_srcs[0]}" = "$comma_dir" ] && [ "${mount_dests[0]}" = /comma,dest ]'

canonical_newline_test() {
    untrusted=1
    dirs=()
    extra_modes=(ro)
    mkdir -p "$fixture/target" "$fixture/target"$'\n'
    ln -s "$fixture/target"$'\n' "$fixture/volume-link"
    extra_dirs=("$fixture/volume-link")
    if (assemble_mounts) 2> "$fixture/canonical-error"
    then
        return 1
    else
        [ "$?" = 2 ]
    fi
    grep -q 'containing tab or newline' "$fixture/canonical-error"
}
regression "a canonical share path keeps its trailing newline and refuses the prefix path" \
    canonical_newline_test
