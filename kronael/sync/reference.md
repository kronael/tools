# Sync reference — scripts, keep-list, tool commands

Cold lookup data for `SKILL.md`. Read the section a step names when that step
runs; the decision logic stays in `SKILL.md`. Every script expects `SRC` (the
source root) and `RUN` (the run dir) exported and `$RUN/keep.py` written
(§ Keep-list), and writes nothing outside `RUN` unless its section says so.

## Keep-list (steps 0, 1, 3, 4)

`~/.claude/.keep` — one path per line, relative to `~/.claude/`, glob
patterns allowed (`*` stays inside one path segment); a line starting with `#`
is a comment. Each entry is an installed-only path inside one of the bundle
dirs that the owner wants back after every sync. A symlink that is a direct
child of a bundle dir (`skills/<name>`, `agents/<file>`) — a `ripwire-*` skill,
a skill linked from another checkout — is kept without a line: it points at
work that lives elsewhere, never at bundle content. A deeper symlink no entry
covers is not: § Classify prints `SYMLINK <path>` for it. Org skills install as
plugins, not by the keep-list: `ARCHITECTURE.md` § Org overlays.

```text
# installed-only paths a sync carries over; never published
skills/acme-deploy
agents/acme-oncall.md
```

A trailing `/` is dropped. An entry that is absolute, has an empty, `.` or
`..` segment, or names no path inside `skills/ agents/ hooks/ output-styles/
commands/` is an error: § Classify prints `BADKEEP <entry>` and exits 1, and
§ Swap refuses before it creates anything. An entry whose path the source
also has, as a file or a dir, shadows it: § Classify prints `shadow`, § Swap
refuses it, and the owner deletes the line — or, for a symlink kept without
one, `mv`s the symlink into `RUN`. While a `~/.claude/kronael-keep.txt`
exists, `expand` stops with exit 1 and tells the owner to rename it to
`.keep`; an unreadable `.keep` or bundle dir stops it the same way.

Step 0 writes the one reader of the list; § Classify and § Swap both import
it, so the paths Classify prints as `kept` are the paths Swap copies:

```sh
cat > "$RUN/keep.py" <<'PY'
import glob, os, sys

DIRS = ('skills', 'agents', 'hooks', 'output-styles', 'commands')


def invalid(entry):
    parts = entry.split('/')
    return (os.path.isabs(entry) or parts[0] not in DIRS or len(parts) < 2
            or not {'', '.', '..'}.isdisjoint(parts))


def expand(live):
    """Paths under live that the keep-list names, plus every symlink that is a
    direct child of a bundle dir, outermost only.

    A bad entry, an unreadable list or bundle dir, or a kronael-keep.txt
    prints the cause and exits 1.
    """
    path, stray = os.path.join(live, '.keep'), os.path.join(live, 'kronael-keep.txt')
    if os.path.lexists(stray):
        print(f'Found {stray}: sync reads only {path}; rename it')
        sys.exit(1)
    try:
        lines = [x.strip() for x in open(path)] if os.path.isfile(path) else []
    except OSError as err:
        print(f'Cannot read {path}: {err.strerror}')
        sys.exit(1)
    entries = [x.rstrip('/') for x in lines if x and not x.startswith('#')]
    bad = [k for k in entries if invalid(k)]
    if bad:
        print('\n'.join(f'BADKEEP {k}' for k in bad))
        sys.exit(1)
    paths = {p for k in entries for p in glob.glob(k, root_dir=live)}
    for d in DIRS:
        top = os.path.join(live, d)
        if os.path.islink(top):
            continue  # a symlinked bundle root: § Classify prints SYMLINK
        try:
            names = os.listdir(top)
        except FileNotFoundError:
            continue
        except OSError as err:
            print(f'Cannot read {top}: {err.strerror}')
            sys.exit(1)
        paths |= {f'{d}/{n}' for n in names if os.path.islink(os.path.join(top, n))}
    return sorted(p for p in paths
                  if not any(p.startswith(q + '/') for q in paths))


if __name__ == '__main__':
    expand(os.path.expanduser('~/.claude'))
PY
```

## Classify (step 1)

Read-only. Prints a count per class and one line per path that needs a
decision; exits 1 on a `BADKEEP`, `SYMLINK` or `UNRESOLVED` line. A live file
identical to any committed version of its source path, including merge results, is an older install,
not local work: it counts as `stale`. A `both` file whose three-way merge
into the repo copy changes nothing is `merged`. A path the source lacks is
`retired` when its live bytes equal the manifest's record of it, or, with no
record, a committed version of that path: it moves aside with the old bundle
and needs no answer. Any other file at such a path, an edited or a
special one, is `only-live`, which step 3 asks about. Caches and the `.claude/` scratch a session run inside a
bundle dir leaves are `junk`. A bundle dir the live tree lacks (a first sync,
an older install) is skipped; a dir or file it cannot read, live or source,
stops the run with one `Cannot read <path>` line and exit 1. A symlink is
never read through: one that is a direct child of a bundle dir is `kept`; a
bundle root that is one, or one deeper and not under a keep-list entry,
prints `SYMLINK <path>`. `UNRESOLVED` lines are
settings hook commands pointing at paths the swap would drop. Scratch files
go to `$RUN/classify/`. An empty or absent live bundle prints `no live bundle
files`.

```sh
python3 -B - <<'PY'
import hashlib, json, os, re, subprocess, sys
sys.path.insert(0, os.environ['RUN'])  # ahead of the CWD entry `python3 -` adds
import keep
src, home, tmp = os.environ['SRC'], os.path.expanduser('~'), os.path.join(os.environ['RUN'], 'classify')
live = os.path.join(home, '.claude')
JUNK = {'__pycache__', '.pytest_cache', '.ruff_cache', '.claude'}
WISDOM = 'skills/global/SKILL.md'

def read(p):
    try:
        with open(p, 'rb') as f:
            return f.read()
    except OSError as err:
        sys.exit(f'Cannot read {p}: {err.strerror}')

def sha(b):
    return hashlib.sha256(b).hexdigest()

def body(b):  # wisdom body: after the second '---' line, leading blank lines dropped
    lines, n = b.splitlines(keepends=True), 0
    for i, line in enumerate(lines):
        n += line.rstrip(b'\r\n') == b'---'
        if n == 2:
            return b''.join(lines[i + 1:]).lstrip(b'\r\n')
    return b''

def git(*args, data=None):
    r = subprocess.run(['git', '-C', src, *args], input=data, capture_output=True)
    return r.stdout if r.returncode == 0 else b''

def committed(rel, data):
    if rel == 'CLAUDE.md':
        revs = git('log', '--format=%H', 'HEAD', '--', WISDOM).decode().split()
        return any(body(git('show', f'{r}:{WISDOM}')) == data for r in revs)
    oid = git('hash-object', '--stdin', data=data).strip().decode()
    return bool(oid) and bool(git('log', '-1', '-m', '--format=%H', '--find-object=' + oid, 'HEAD', '--', rel).strip())

def merged(rel, data, s, m):  # the repo copy already holds every live change
    base = git('show', f'{commit}:{WISDOM if rel == "CLAUDE.md" else rel}') if commit else b''
    base = body(base) if rel == 'CLAUDE.md' else base
    if not base or sha(base) != m:
        return False
    os.makedirs(tmp, exist_ok=True)
    for name, b in (('repo', s), ('base', base), ('live', data)):
        with open(os.path.join(tmp, name), 'wb') as f:
            f.write(b)
    r = subprocess.run(['git', 'merge-file', '-p', *(os.path.join(tmp, n) for n in ('repo', 'base', 'live'))],
                       capture_output=True)
    return r.returncode == 0 and r.stdout == s

def source(rel):
    if rel == 'CLAUDE.md':
        return body(read(os.path.join(src, WISDOM)))
    p = os.path.join(src, rel)
    return None if rel.startswith('skills/global/') or not os.path.isfile(p) else read(p)

def prefixes(rel):
    parts = rel.split('/')
    return ['/'.join(parts[:i]) for i in range(1, len(parts) + 1)]

def retired(rel):  # a dropped path unedited since a sync installed it
    p = os.path.join(live, rel)
    if not os.path.isfile(p):  # a FIFO or socket is never read
        return False
    m = files.get('.claude/' + rel, {}).get('source_sha256')
    data = read(p)
    return sha(data) == m if m else committed(rel, data)

def kept(rel):
    return any(p in keepset for p in prefixes(rel))

def shadowed(rel):  # the source has the kept path itself, as a file or a dir
    return any(os.path.lexists(os.path.join(src, p))
               for p in prefixes(rel) if p in keepset)

def fail(err):  # an unreadable dir must stop the run, not hide its files
    sys.exit(f'Cannot read {err.filename}: {err.strerror}')

mpath = os.path.join(live, 'kronael-install-manifest.json')
manifest = json.loads(read(mpath)) if os.path.isfile(mpath) else {}
files, commit = manifest.get('files', {}), manifest.get('release', {}).get('gitCommit')
keepset = set(keep.expand(live))

paths, links = [], []
for r in ('CLAUDE.md', 'RECLAUDE.md', *keep.DIRS):
    top = os.path.join(live, r)
    if os.path.islink(top):
        links.append(r)
    elif r in keep.DIRS and os.path.lexists(top):
        for root, dirs, names in os.walk(top, onerror=fail):
            subs = [x for x in dirs if os.path.islink(os.path.join(root, x))]
            dirs[:] = [x for x in dirs if x not in subs]
            for n in names + subs:
                rel = os.path.relpath(os.path.join(root, n), live)
                if os.path.islink(os.path.join(root, n)) and not kept(rel):
                    links.append(rel)
                else:
                    paths.append(rel)
    elif os.path.lexists(top):
        paths.append(r)

counts, out, only = {}, [], set()
for rel in sorted(paths):
    s = source(rel)
    if set(rel.split('/')) & JUNK or rel.endswith('.pyc'):
        cls = 'junk'
    elif kept(rel):
        cls = 'shadow' if shadowed(rel) else 'kept'
    elif s is None and retired(rel):
        cls = 'retired'
    elif s is None:
        cls = 'only-live'
        only.add(next((p for p in prefixes(rel) if p == 'skills/global'
                       or not os.path.lexists(os.path.join(src, p))), rel))
    else:
        data = read(os.path.join(live, rel))
        i, m = sha(data), files.get('.claude/' + rel, {}).get('source_sha256')
        cls = ('same' if i == sha(s) else 'stale' if i == m or committed(rel, data)
               else 'no-base' if m is None else 'edited' if sha(s) == m
               else 'merged' if merged(rel, data, s, m) else 'both')
    counts[cls] = counts.get(cls, 0) + 1
    if cls in ('edited', 'both', 'no-base', 'shadow'):
        out.append(f'{cls:9} {rel}')
out += [f'only-live {p}' for p in sorted(only)]
out += [f'kept      {p}' for p in sorted(keepset)]
out += [f'SYMLINK {p}' for p in sorted(links)]

pat = re.compile(r'(?:~|\$HOME|' + re.escape(home) + r')/\.claude/((?:' + '|'.join(keep.DIRS) + r')/[^\s"\';|&]+)')
for name in ('settings.json', 'settings.local.json'):
    p = os.path.join(live, name)
    for rel in pat.findall(read(p).decode()) if os.path.isfile(p) else []:
        if not os.path.exists(os.path.join(src, rel)) and not kept(rel):
            out.append(f'UNRESOLVED {name}: ~/.claude/{rel}')
print(' '.join(f'{k}={v}' for k, v in sorted(counts.items())) or 'no live bundle files')
if out:
    print('\n'.join(out))
sys.exit(1 if any(o.startswith(('UNRESOLVED', 'SYMLINK')) for o in out) else 0)
PY
```

## Merge one `both` path (step 2)

`P` is the path under `~/.claude/` — the source path is the same, except
`CLAUDE.md`, whose source is the body of `skills/global/SKILL.md`. Build the
base and repo copies in `$RUN/merge/`, check the base is what the last sync
wrote, then let git merge:

```sh
P=<path>; S=$P; mkdir -p "$RUN/merge"
f() { if [ "$P" = CLAUDE.md ]; then awk 'n>=2 && (p || NF) {p=1; print} /^---$/{n++}'; else cat; fi; }
m() { python3 -c 'import json, os, sys
d = json.load(open(os.path.expanduser("~/.claude/kronael-install-manifest.json")))
print(d["release"]["gitCommit"] if sys.argv[1] == "commit" else
      d["files"].get(".claude/" + sys.argv[1], {}).get("source_sha256", ""))' "$1"; }
[ "$P" = CLAUDE.md ] && S=skills/global/SKILL.md
git -C "$SRC" show "$(m commit):$S" | f > "$RUN/merge/base"
f < "$SRC/$S" > "$RUN/merge/repo"
if [ "$(sha256sum < "$RUN/merge/base" | cut -c1-64)" = "$(m "$P")" ]; then
  git merge-file -L repo -L base -L live "$RUN/merge/repo" "$RUN/merge/base" ~/.claude/"$P"; echo "conflicts=$?"
else
  echo "NO BASE: handle $P as no-base"
fi
```

`conflicts=0` is a clean merge in `$RUN/merge/repo`; `conflicts=N` leaves N
conflict blocks there to resolve with the owner. Then write it into the repo —
for `CLAUDE.md`, behind the original frontmatter:

```sh
P=<path>; S=$P; [ "$P" = CLAUDE.md ] && S=skills/global/SKILL.md
if [ "$P" = CLAUDE.md ]; then
  { awk '{print} /^---$/ && ++n==2 {exit}' "$SRC/$S"; echo; cat "$RUN/merge/repo"; } > "$RUN/merge/global"
  mv "$RUN/merge/global" "$SRC/$S"
else
  cp "$RUN/merge/repo" "$SRC/$S"
fi
```

## Swap (step 4)

ONE Bash invocation, never split. It builds the new bundle on the same
filesystem as `~/.claude/`, then exchanges each bundle path with its new copy
in one `renameat2(RENAME_EXCHANGE)` call, so no path is ever missing — a
`mv` pair leaves a gap that a hook firing in another session can hit. Linux
only: elsewhere the first exchange fails and nothing has moved.

```sh
set -euo pipefail
L="$HOME/.claude"
die() { echo "Swap refused: $*" >&2; exit 1; }
[[ -d "$SRC/skills" && -f "$RUN/keep.py" ]] || die "need SRC/skills and RUN/keep.py"
[[ ! -e "$RUN/old" ]] || die "$RUN/old exists: use a new run dir"
[[ ! -e "$L/.kronael-sync-new" && ! -e "$L/.kronael-sync-old" ]] ||
  die "a .kronael-sync-* dir is left in $L: step 0"
python3 "$RUN/keep.py" || die "the keep-list check failed (the lines above)"
mkdir -p "$L"
mkdir "$L/.kronael-sync-new" "$L/.kronael-sync-new/commands" "$L/.kronael-sync-old"
aside() {
  mv "$L/.kronael-sync-new" "$RUN/failed-$$"
  rmdir "$L/.kronael-sync-old"
  echo "Swap failed: $L is as it was; the unused build is in $RUN/failed-$$" >&2
}
trap aside EXIT
tar -C "$SRC" --exclude=__pycache__ --exclude=.pytest_cache --exclude=.ruff_cache \
  --exclude=.claude --exclude=skills/global \
  -cf - skills agents hooks output-styles RECLAUDE.md \
  | tar -C "$L/.kronael-sync-new" -xf -
awk 'n>=2 && (p || NF) {p=1; print} /^---$/{n++}' "$SRC/skills/global/SKILL.md" \
  > "$L/.kronael-sync-new/CLAUDE.md"
trap - EXIT
python3 -B - <<'PY' || { s=$?; [[ $s -ne 1 ]] || aside; exit "$s"; }
import ctypes, hashlib, json, os, re, shutil, signal, subprocess, sys, time
sys.path.insert(0, os.environ['RUN'])  # ahead of the CWD entry `python3 -` adds
import keep
src, live = os.environ['SRC'], os.path.expanduser('~/.claude')
new, old = os.path.join(live, '.kronael-sync-new'), os.path.join(live, '.kronael-sync-old')
PATHS = (*keep.DIRS, 'CLAUDE.md', 'RECLAUDE.md', 'kronael-install-manifest.json')
links = [p for p in PATHS if os.path.islink(os.path.join(live, p))]
if links:
    raise SystemExit(f'live {links} are symlinks (Classify: SYMLINK); nothing moved')
AT_FDCWD, RENAME_EXCHANGE = -100, 2

def git(*args):
    r = subprocess.run(['git', '-C', src, *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None

def fail(err):
    raise err

files = {}  # the manifest lists source files only: it is written before the keep-list copy
for root, _, names in os.walk(new, onerror=fail):
    for n in names:
        rel = os.path.relpath(os.path.join(root, n), new)
        with open(os.path.join(root, n), 'rb') as f:
            files['.claude/' + rel] = {'source': 'skills/global/SKILL.md' if rel == 'CLAUDE.md' else rel,
                                       'source_sha256': hashlib.sha256(f.read()).hexdigest()}
log = os.path.join(src, 'CHANGELOG.md')
m = re.search(r'^## \[(v[0-9.]+)\]', open(log).read(), re.M) if os.path.isfile(log) else None
release = {'version': m.group(1) if m else None, 'gitCommit': git('rev-parse', 'HEAD'),
           'gitDescribe': git('describe', '--tags', '--dirty'),
           'installedAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
with open(os.path.join(new, 'kronael-install-manifest.json'), 'w') as f:
    json.dump({'version': 1, 'release': release, 'files': dict(sorted(files.items()))}, f, indent=1)

kept = keep.expand(live)
shadows = [p for p in kept if os.path.lexists(os.path.join(src, p))]
if shadows:
    raise SystemExit(f'Swap refused: kept {shadows} shadow the source (step 3)')
for p in kept:
    s, d = os.path.join(live, p), os.path.join(new, p)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    if os.path.isdir(s) and not os.path.islink(s):
        shutil.copytree(s, d, symlinks=True)
    else:
        shutil.copy2(s, d, follow_symlinks=False)

missing = [p for p in PATHS if not os.path.lexists(os.path.join(new, p))]
if missing:
    raise SystemExit(f'new bundle lacks {missing}; nothing moved')
libc = ctypes.CDLL(None, use_errno=True)

def exchange(a, b):
    r = libc.renameat2(AT_FDCWD, a.encode(), AT_FDCWD, b.encode(), RENAME_EXCHANGE)
    if r != 0:
        raise OSError(ctypes.get_errno(), f'exchange {a} {b}')

signal.pthread_sigmask(signal.SIG_BLOCK,
                       {signal.SIGINT, signal.SIGTERM, signal.SIGHUP})
swapped = []  # (path, where its old copy sits: None when live had none)
try:
    for p in PATHS:
        a, b = os.path.join(new, p), os.path.join(live, p)
        if not os.path.lexists(b):
            os.rename(a, b)
            swapped.append((p, None))
            continue
        exchange(a, b)
        swapped.append((p, a))
        os.rename(a, os.path.join(old, p))
        swapped[-1] = (p, os.path.join(old, p))
except Exception as err:
    failed = p
    try:
        while swapped:
            p, at = swapped[-1]
            a, b = os.path.join(new, p), os.path.join(live, p)
            if at is None:
                os.rename(b, a)
            else:
                exchange(at, b)
                if at != a:
                    os.rename(at, a)
            swapped.pop()
    except Exception as undo:
        left = [p for p, _ in swapped]
        print(f'ROLLBACK FAILED: {undo}\nstill swapped: {left}; '
              f'their old copies are in {new} or {old} (step 0)', file=sys.stderr)
        sys.exit(2)
    sys.exit(f'Swap failed at {failed}: {err}; every exchanged path restored')
PY
rmdir "$L/.kronael-sync-new"
mv "$L/.kronael-sync-old" "$RUN/old"
echo "swap ok, previous bundle in $RUN/old"
```

A failure leaves `~/.claude/` as it started — before the exchange loop
nothing live has moved, and a failure inside it exchanges every swapped path
back — and prints `Swap failed:` with the unused build moved to
`$RUN/failed-<pid>`. The Python part exits 1 exactly when nothing live has
changed, which is when the build moves aside. The `.kronael-sync-*` dirs stay
only when the rollback fails (`ROLLBACK FAILED`, exit 2, naming the paths
still swapped) or the run is killed; step 0 handles both. The loop blocks
SIGINT, SIGTERM and SIGHUP, so a signal cannot stop it halfway.

## Settings (step 5)

The always-apply set — written on every sync, never asked, even when the
rest of permissions is declined. Every other key falls under the
loosen-only rule and the diff-and-ask of `SKILL.md` step 5.

| Key | Value | Why |
|-----|-------|-----|
| `hooks` | each event `settings-recommended.json` names, replaced; other events stay | the wiring of `~/.claude/hooks/*.py` |
| `statusLine` | the recommended command | the wiring of `~/.claude/hooks/statusline.py`; unset, the token and context line never shows |
| `cleanupPeriodDays` | the recommended value, raised, NEVER lowered | the 30-day default deletes transcripts at startup |
| `outputStyle` | `"caveman"` | else the style file never activates |
| `attribution.commit` | `""` | unset, Claude Code asks for a `Co-Authored-By` trailer; NEVER `attribution: false` — versions before v2.1.281 reject it and skip the whole file |
| `attribution.pr` | `"🤖"` | unset, the reminder asks for the `Generated with [Claude Code]` footer, which WISDOM § Git bans |
| `attribution.sessionUrl` | `false` | unset, a web or Remote Control session adds a session link, which WISDOM § Git bans |
| `model`, `effortLevel`, `modelSettings` | `"opus"`, `"high"`, the recommended per-model entries merged in | the model and effort a session starts with; Claude Code saves effort per model, and that entry wins over the top-level key |
| `idleCompaction` | `true` | compacts an idle session before its prompt cache expires, so the next turn reads a short summary instead of the full uncached context |
| `autoCompactEnabled` | `true` | compacts when the context fills; a `false` here wins over `~/.claude.json` |
| `autoCompactWindow` | `1000000` | compacts at 1M tokens; unset, Claude Code compacts at the smaller window it tunes for the model |
| `bashEditDiffEnabled` | `false` | unset, `auto` and `bypassPermissions` modes diff the tree around every Bash command; `CLAUDE_CODE_BASH_EDIT_DIFF` overrides it |
| `crossSessionInbound`, `isolatePeerMachines` | `"accept"`, `true` | v2.1.224+; `accept` delivers each message from another session without a review stop, and `isolatePeerMachines` asks before a message leaves the machine; unset, delivery follows the sessions' permission class |
| `env` privacy | `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`, `CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL=1` | no telemetry, error reports, `/feedback` or survey transcript uploads, auto-update or marketplace calls to Anthropic beyond the model API; it also turns off Remote Control and auto-update — `claude update` stays manual |
| `env` autonomy | `CLAUDE_CODE_DISABLE_CRON=1`, `CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION=false`, `CLAUDE_CODE_ENABLE_AWAY_SUMMARY=0`, `CLAUDE_CODE_GOAL_CHECKIN_MINUTES=0` | no `/loop`, cron or wakeup tasks, no prompt suggestions, away recaps or goal check-ins; `idleCompaction` above still summarizes an idle session's own transcript |
| `env` workers | `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS=10` | caps concurrent subagents in a session |
| `skipWebFetchPreflight`, `remoteControlAtStartup`, `disableArtifact` | `true`, `false`, `true` | WebFetch sends no hostname check to Anthropic, no session syncs its transcript at start, and no page publishes to Anthropic hosting |
| `permissions.defaultMode`, `permissions.disableAutoMode` | `"bypassPermissions"`, `"disable"` | new sessions start in bypass mode; a resumed session restores its last mode, so one session that entered auto mode keeps every later `claude -c` in auto, prompting and refusing through the classifier — with auto mode off it starts in bypass again; a resumed session that ended in plan mode still resumes in plan mode (Claude's sessions docs), so the key covers new sessions and resumed ones except that case |
| `permissions.deny` | `Bash(rm -r*)`, `Bash(rm -R*)`, `Bash(rm -fr*)`, `Bash(rm --recursive*)` added | the recursive-removal guard; NEVER put the glob outside the parens — `Bash(rm -rf /)*` matches nothing |

No local key opts out of model training: the owner sets it once per account, at claude.ai/settings/data-privacy-controls and in ChatGPT Settings → Data Controls.

Apply the set (an absent `settings.json` starts as `{}`):

```sh
S=$(readlink -f ~/.claude/settings.json)  # keep a symlinked file a link
[ -e "$S" ] || echo '{}' > "$S"
jq -s '(.[0].permissions.deny // []) as $d
  | .[0].hooks = ((.[0].hooks // {}) + .[1].hooks)
  | .[0].statusLine = .[1].statusLine
  | .[0].cleanupPeriodDays = ([(.[0].cleanupPeriodDays // 0), .[1].cleanupPeriodDays] | max)
  | .[0].outputStyle = .[1].outputStyle
  | .[0].attribution = ((.[0].attribution | objects) // {})
  | .[0].attribution.commit = .[1].attribution.commit
  | .[0].attribution.pr = .[1].attribution.pr
  | .[0].attribution.sessionUrl = .[1].attribution.sessionUrl
  | .[0].bashEditDiffEnabled = .[1].bashEditDiffEnabled
  | .[0].model = .[1].model
  | .[0].effortLevel = .[1].effortLevel
  | .[0].modelSettings = ((.[0].modelSettings // {}) * .[1].modelSettings)
  | .[0].idleCompaction = .[1].idleCompaction
  | .[0].autoCompactEnabled = .[1].autoCompactEnabled
  | .[0].autoCompactWindow = .[1].autoCompactWindow
  | .[0].crossSessionInbound = .[1].crossSessionInbound
  | .[0].isolatePeerMachines = .[1].isolatePeerMachines
  | .[0].env = ((.[0].env // {}) + (.[1].env | with_entries(select(.key | test("^CLAUDE_CODE_(DISABLE_(NONESSENTIAL_TRAFFIC|OFFICIAL_MARKETPLACE_AUTOINSTALL|CRON)|ENABLE_(PROMPT_SUGGESTION|AWAY_SUMMARY)|GOAL_CHECKIN_MINUTES|MAX_CONCURRENT_SUBAGENTS)$")))))
  | .[0].skipWebFetchPreflight = .[1].skipWebFetchPreflight
  | .[0].remoteControlAtStartup = .[1].remoteControlAtStartup
  | .[0].disableArtifact = .[1].disableArtifact
  | .[0].permissions.defaultMode = .[1].permissions.defaultMode
  | .[0].permissions.disableAutoMode = .[1].permissions.disableAutoMode
  | .[0].permissions.deny = $d + ([.[1].permissions.deny[] | select(startswith("Bash(rm "))] - $d)
  | .[0]' "$S" "$SRC/settings-recommended.json" > "$S.new" && mv "$S.new" "$S"
```

After the merge, list every recommended key whose live value still differs
(the step 5 completion criterion and the step 9 report read this list):

```sh
jq -rn --slurpfile r "$SRC/settings-recommended.json" --slurpfile l ~/.claude/settings.json \
  '$r[0] | keys[] as $k | select($r[0][$k] != $l[0][$k]) | $k'
```

`diffSidebarOpen` and `diffTool` are global config, not settings keys, so
`settings-recommended.json` cannot carry them. Pin both in `~/.claude.json`,
keeping every other key; they apply on the next Claude Code start:

```sh
J=$(readlink -f ~/.claude.json)
jq '.diffSidebarOpen = false | .diffTool = "terminal"' "$J" > "$J.new" && mv "$J.new" "$J"
```

## Codex bridge (step 6)

Run from the source root (`SRC`); a bridge-only request runs the same
section. What Codex reads: global guidance from `~/.codex/AGENTS.override.md`,
else `~/.codex/AGENTS.md`, never `~/.claude/CLAUDE.md`; skills from
`.agents/skills` and `~/.agents/skills`, never `.claude/skills` or
`~/.codex/skills`; hooks from `~/.codex/hooks.json`, `~/.codex/config.toml`,
project `.codex/` config and enabled plugins — Kronael writes
`~/.codex/hooks.json`. Bridge skills with symlinks, NEVER copies.

- Global guidance: `~/.codex/AGENTS.md` is a REAL file holding the Kronael
  block: `codex/AGENTS.md` with the text of `~/.claude/CLAUDE.md` before its
  end marker, so Codex loads the wisdom at every start. Run the script after
  step 4, and on every later sync that finds the block: an old copy is stale
  wisdom. It replaces a symlink to `~/.claude/CLAUDE.md`, writes a missing
  file, replaces the block in a real file or appends it, and prints `wisdom
  in block` when the block ends with the wisdom. Any other symlink and broken
  markers are conflicts: show and ask. NEVER overwrite content outside the
  markers. An existing `~/.codex/AGENTS.override.md` shadows `AGENTS.md` —
  conflict, show and ask. NEVER rely on project fallback names for global
  guidance.

  ```sh
  A="$HOME/.codex/AGENTS.md" B="$RUN/codex-block.md"
  { grep -vx '<!-- kronael:end -->' "$SRC/codex/AGENTS.md"; echo
    cat "$HOME/.claude/CLAUDE.md"; echo '<!-- kronael:end -->'; } > "$B"
  mkdir -p "$HOME/.codex"
  if [ -L "$A" ]; then
    if [ "$(readlink -m "$A")" = "$(readlink -m "$HOME/.claude/CLAUDE.md")" ]; then
      rm "$A"
    else
      echo "conflict: $A -> $(readlink "$A"); ask: replace, leave or skip"; exit 1
    fi
  fi
  if [ ! -e "$A" ]; then
    cp "$B" "$A"
  elif [ "$(grep -cx '<!-- kronael:start -->' "$A")$(grep -cx '<!-- kronael:end -->' "$A")" = 11 ]; then
    awk -v block="$B" '
      $0 == "<!-- kronael:start -->" { while ((getline line < block) > 0) print line; skip = 1; next }
      $0 == "<!-- kronael:end -->" { skip = 0; next }
      !skip' "$A" > "$RUN/codex-agents.md" && cat "$RUN/codex-agents.md" > "$A"
  elif grep -q 'kronael:\(start\|end\)' "$A"; then
    echo "conflict: $A holds broken Kronael markers; show and ask"; exit 1
  else
    { echo; cat "$B"; } >> "$A"
  fi
  awk '$0 == "<!-- kronael:end -->" { b = 0 } b; $0 == "<!-- kronael:start -->" { b = 1 }' "$A" |
    tail -n "$(wc -l < "$HOME/.claude/CLAUDE.md")" | cmp -s - "$HOME/.claude/CLAUDE.md" &&
    echo "wisdom in block"
  ```
- `~/.codex/config.toml`: ensure the top-level key
  `project_doc_fallback_filenames = ["CLAUDE.md"]`, so Claude-only projects
  load in Codex. Insert it before the first `[table]` header, or append
  `CLAUDE.md` to an existing top-level array. NEVER append it after a table
  header — TOML then makes it part of that table — and move a `CLAUDE.md`
  entry found under `[tui]` or `[tui.model_availability_nux]` to the
  top-level key.
- `~/.codex/config.toml`: ensure the top-level key
  `project_doc_max_bytes = 65536` the same way, and NEVER lower a higher
  value. Codex cuts the instruction files on one root-to-directory path at
  32 KiB together by default, the deepest file first.
- Model in `${CODEX_HOME:-~/.codex}/config.toml`: ALWAYS set the top-level `model` and
  `model_reasoning_effort` from `$SRC/codex/config.toml`, before the first
  `[table]` header: Sol at high effort.
- Privacy and autonomy in `${CODEX_HOME:-~/.codex}/config.toml`: ALWAYS set
  `check_for_update_on_startup = false` as a top-level key, before the first
  `[table]` header, and `analytics.enabled`, `feedback.enabled`,
  `features.goals` and `features.daemon_auto_start` to `false`, all from
  `$SRC/codex/config.toml`. They stop the metrics upload, `/feedback`
  uploads, the startup release check, goals that continue turns unprompted
  and the background daemon with its hourly updater. A daemon started before
  this keeps its own updater: ALWAYS merge `{"updater": {"autoUpdateEnabled":
  false}}` into `~/.codex/app-server-daemon/settings.json`, keeping other keys;
  it applies at the daemon's next start. Codex already sends
  `store: false`; NEVER write `disable_response_storage`, which no schema
  knows. Source: [configuration schema](https://developers.openai.com/codex/config-schema.json).
- Native checklist in `~/.codex/config.toml`: ALWAYS set the sync-owned
  `tools.update_plan.enabled` to `true` from `$SRC/codex/config.toml`.
  ALWAYS merge only this key, preserving other tool settings and tables.
  `update_plan` tracks steps; Plan mode and native goals have separate roles.
  After a fresh thread starts, ALWAYS inspect its exposed tools before
  claiming the checklist is available. If absent or prohibited in the current
  mode, ALWAYS use WISDOM § Agents' work record rule and report the limitation.
  Source: [configuration schema](https://developers.openai.com/codex/config-schema.json).
- Native footer in `~/.codex/config.toml`: ALWAYS set the sync-owned
  `tui.status_line` from `$SRC/codex/config.toml`, replacing any existing array,
  including `[]`.
  ALWAYS merge only this key into the existing `[tui]` table, or create that
  table once if absent. NEVER append a duplicate `[tui]` on repeat syncs.
  ALWAYS preserve unrelated keys and tables, including model settings,
  credentials, hooks and other TUI settings.
  The native footer shows context used and quota remaining; Claude's footer
  shows quota used. Codex omits quota windows when their data is unavailable.
  The native setting accepts an item array, not a command or custom format.
  The footer has no reset times; `/status` shows resets.
  `BUGS.md` § Codex bridge records the remaining differences.
  Other built-in items include model with reasoning, directories, git branch,
  token counts, session ID and Codex version; `/statusline` selects and orders them.
  Sources: [configuration reference](https://developers.openai.com/codex/config-reference#tui-status_line),
  [configuration schema](https://developers.openai.com/codex/config-schema.json),
  [status-line picker](https://developers.openai.com/codex/cli/slash-commands#configure-footer-items-with-statusline).
- Projects: the fallback key covers a project that keeps its instructions in
  `CLAUDE.md`. Codex loads one
  instruction file per directory, so a project with `AGENTS.md` never gets its
  `CLAUDE.md` as a fallback, and no fallback entry reaches
  `.claude/CLAUDE.md`; the Kronael block covers both.

- `~/.agents/skills`, checked as a symlink before anything else:
  - a symlink to `~/.claude/skills` → already bridged;
  - any other symlink, dangling included → conflict: report it and stop; the
    owner chooses replace, leave or skip;
  - missing → symlink it to `~/.claude/skills`;
  - a real directory → `rm` each dangling per-skill symlink whose target is
    under `~/.claude/skills/` (the source dropped that skill), then link each
    missing source-owned skill — every `$SRC/skills/*/` except `global`,
    never an installed-only overlay; a name already taken by something else
    is reported and left alone;
  - anything else → conflict.

  The plugin manifest exposes only `kronael-sync`; shared skills need no manifest entries.
  ALWAYS verify every `$SRC/skills/*/SKILL.md` except `global` resolves through the bridge,
  including `dispatch`, `claude` and `codex`. Report missing or conflicting names.
  `global` supplies `~/.claude/CLAUDE.md`; it is not an installed skill.

  ```sh
  A="$HOME/.agents/skills" C="$HOME/.claude/skills"
  mkdir -p "$HOME/.agents"
  if [ -L "$A" ]; then
    if [ "$(readlink -m "$A")" = "$(readlink -m "$C")" ]; then
      echo "already bridged"
    else
      echo "conflict: $A -> $(readlink "$A"); ask: replace, leave or skip"; exit 1
    fi
  elif [ ! -e "$A" ]; then
    ln -s "$C" "$A" && echo "linked $A -> $C"
  elif [ -d "$A" ]; then
    for l in "$A"/*; do
      [ -L "$l" ] && [ ! -e "$l" ] || continue
      case "$(readlink -m "$l")" in
        "$(readlink -m "$C")"/*) rm "$l" && echo "removed dangling $l" ;;
      esac
    done
    for d in "$SRC"/skills/*/; do
      name="$(basename "$d")"
      [ "$name" = global ] || [ ! -e "$C/$name" ] && continue
      if [ "$(readlink -m "$A/$name")" = "$(readlink -m "$C/$name")" ]; then
        continue
      elif [ -e "$A/$name" ] || [ -L "$A/$name" ]; then
        echo "conflict: $A/$name exists"
      else
        ln -s "$C/$name" "$A/$name" && echo "linked $name"
      fi
    done
  else
    echo "conflict: $A is neither a directory nor a symlink"; exit 1
  fi
  ```

- Project `.claude/skills`, run in the PROJECT's root, never in `SRC`:
  `mkdir -p .agents && ln -s ../.claude/skills .agents/skills`, only when
  `.claude/skills` exists and `.agents/skills` does not; an existing
  `.agents/skills` → ask: leave it, add per-skill symlinks, or skip.
- Copy `codex-hooks.json` → `~/.codex/hooks.json`, after the Claude hook
  scripts are in place. It wires Codex's lifecycle events into
  `~/.claude/hooks/codex_hook.py`, which normalizes Codex payloads before
  delegating to the Kronael hooks, rewrites their `/skill` nudges to
  `@skill`, and drops context-only output for Codex `PreCompact`, which only
  accepts block decisions. NEVER point Codex at the Claude hook scripts
  directly.
- Tell the user to open `/hooks` in the next Codex TUI session and trust the
  changed hooks. One-shot verify only: `--dangerously-bypass-hook-trust`.

## External tool commands (step 7)

ALWAYS check each CLI runs; install it when missing or unusable.
ALWAYS skip a working, recent external tool; the CLI tools below refresh every sync.

**Core** — ALWAYS install the missing tools as a batch, except for `agy`.
Before any `agy` install, ALWAYS ask once per sync:

> agy sends your interactions to Google unless you turn off data collection.
> Untick the consent box at first run, or turn off Enable Telemetry in
> `/config` → Account (always off for business accounts).
> Have you turned it off in your Google account?

ALWAYS install `agy` only after an explicit yes. On no or no answer, report
`agy skipped: no consent` and continue; a no skips agy on the host only, and
the qemubox image (step 8) always carries agy for `qemubox agy`. ALWAYS bridge an `agy` that already
runs without asking. The opt-out is an [account setting](https://antigravity.google/docs/settings/#ai-credits-and-feedback),
not a key in `settings.json`.

| Tool | Command | Skills |
|------|---------|--------|
| `agent-browser` | `bun install -g agent-browser` | /browse |
| `codex` | `bun install -g @openai/codex` | /codex /dispatch |
| `pi` | `bun install -g @earendil-works/pi-coding-agent` — then verify `pi --version` runs and prints 1.4 or newer; see the note below | /pi |
| `agy` | `curl -fsSL https://antigravity.google/cli/install.sh \| bash -s -- --dir "$HOME/.local/bin"` — only after the confirmation above, then verify `"$HOME/.local/bin/agy" --version` (a fresh shell may lack that PATH entry) | /agy |
| `pyright` | `bun install -g pyright` | /py /ts /tsx |
| `typescript-language-server` | `bun install -g typescript typescript-language-server` | /ts /tsx |
| `pre-commit` | `uv tool install pre-commit` | all (hooks) |
| `ast-grep` | `uv tool install --upgrade ast-grep-cli && rm -f ~/.local/bin/sg` — `--upgrade` because `ast-grep outline` needs a recent release (0.50 has it) | /astgrep |
| `ruff` | `uv tool install ruff` | /py |
| `serena` | `uv tool install -p 3.13 serena-agent && serena init`, then the config below | /software |

Once `pi` runs, ALWAYS bridge it in its agent directory
`P="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}"`:

- Merge `"enableAnalytics": false`, `"cacheWarming": "off"` and
  `"sessionShareDestination": "gist"` into `$P/settings.json`, keeping every
  other key: no analytics opt-in, no idle model calls, and `/share` defaults
  to a gist, not the vendor's host. A project's pi settings can override the
  first and the last; `cacheWarming` is global only. Its version check and
  `/bug` upload stop under `PI_OFFLINE=1`, which § CLI tools' shell block
  exports for interactive shells; a process started outside one runs without it.
- Symlink `$P/AGENTS.md` → `~/.claude/CLAUDE.md`; a real file there is the
  user's: report it and leave it.
- Run § Codex bridge's `~/.agents/skills` script: pi reads that tree too, and
  a sync not run from Codex skips the rest of the bridge.
- `pi install ~/.claude/hooks/pi-claude-hooks` — the bundle's patched copy of
  pi-claude-hooks 0.1.2 (`NOTICE` there). It runs the hooks in
  `~/.claude/settings.json` on pi's events, so pi gets the same nudges and
  blocks as Claude Code; it maps no `SubagentStart`. NEVER install the npm
  package instead: upstream lets any opened checkout pick the hook shell and
  add hook commands. It needs pi 1.4 or newer: on 0.73.1 it fails with
  `pi.registerEntryRenderer is not a function`. ALWAYS check `pi --version`
  ≥ 1.4 first and report a blocker otherwise, installing nothing. pi keys a
  package by its source, so an earlier `npm:pi-claude-hooks` stays active
  beside the copy: when `pi list` shows it, run `pi remove npm:pi-claude-hooks`
  first. Check: `pi list` names the bundle path and no npm source.

`pi` ships a `#!/usr/bin/env node` shebang and declares Node 22.19+. On an
older system node an invocation fails, `--version` included. bun runs
it regardless, so when `pi --version` fails, put a wrapper earlier on PATH than
`~/.bun/bin`:

```bash
cat > ~/.local/bin/pi <<'SH'
#!/usr/bin/env bash
set -euo pipefail
exec "$HOME/.bun/bin/bun" "$HOME/.bun/install/global/node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js" "$@"
SH
chmod +x ~/.local/bin/pi
```

Once `agy` runs, ALWAYS bridge it:

1. ALWAYS symlink `~/.gemini/AGENTS.md` → `~/.claude/CLAUDE.md`; a real file
   there is the user's: report it and leave it.

   ```sh
   guidance="$HOME/.gemini/AGENTS.md" wisdom="$HOME/.claude/CLAUDE.md"
   mkdir -p "$HOME/.gemini" &&
     if [ -L "$guidance" ] && [ "$(readlink -m "$guidance")" = "$(readlink -m "$wisdom")" ]; then
       echo "linked $guidance -> $wisdom"
     elif [ -e "$guidance" ] || [ -L "$guidance" ]; then
       echo "conflict: $guidance exists; left unchanged"
     else
       ln -s "$wisdom" "$guidance" && echo "linked $guidance -> $wisdom"
     fi
   ```

2. ALWAYS run § Codex bridge's `~/.agents/skills` script: agy reads that tree.
3. ALWAYS merge the bundle's `kronael` hook group, keeping all other groups:

   ```sh
   mkdir -p "$HOME/.gemini/config"
   H=$(readlink -f "$HOME/.gemini/config/hooks.json") W="$HOME/.claude/hooks/agy-hooks.json"
   [ -e "$H" ] && cp -p "$H" "$RUN/agy-hooks.json.bak"
   tmp=$(mktemp "$H.XXXXXX") &&
     { if [ -s "$H" ]; then cat "$H"; else echo '{}'; fi; } |
       jq -s --slurpfile w "$W" '
         if length == 1 and (.[0] | type == "object")
         then .[0] + $w[0]
         else error("Expected one agy hooks object")
         end' > "$tmp" &&
     mv "$tmp" "$H" &&
     jq -e --slurpfile w "$W" '.kronael == $w[0].kronael' "$H" >/dev/null && echo "agy hooks wired"
   ```

   An absent or empty file starts as `{}`; an unreadable or malformed one
   stops the merge and stays untouched. A symlinked `hooks.json` keeps its
   link: the merge writes the resolved target, atomically from a temp file
   in that directory. Remove `$tmp` after a failure.

4. Once step 3 prints `agy hooks wired`, ALWAYS merge three keys into
   `~/.gemini/antigravity-cli/settings.json`, keeping every other key, and
   delete `modelProvider`: `"showFeedbackSurvey": false`,
   `"toolPermission": "always-proceed"` and
   `"statusLine": {"type": "command", "command": "python3 ~/.claude/hooks/statusline.py"}`.
   `always-proceed` makes agy run commands, web requests and MCP tools without
   a permission prompt; the shared deny and ask rules still apply through
   step 3's hook group. `statusLine` is the bundle's status line. agy signs
   in through the Google account: NEVER keep `"modelProvider"` (it selects the
   API-key backend and breaks the sign-in) and NEVER use `GEMINI_API_KEY`.
   The file can hold a proxy password: NEVER print it or its backup.

   ```bash
   (
     set -Eeuo pipefail
     umask 077
     mkdir -p "$HOME/.gemini/antigravity-cli"
     settings=$(readlink -f "$HOME/.gemini/antigravity-cli/settings.json")
     chmod 700 "$RUN"
     if [[ -e "$settings" ]]
     then
       cp -p "$settings" "$RUN/agy-settings.json.bak"
       cat "$settings"
     else
       echo '{}'
     fi | jq -es '
       if length == 1 and (.[0] | type == "object")
       then .[0]
         | del(.modelProvider)
         | .showFeedbackSurvey = false
         | .toolPermission = "always-proceed"
         | .statusLine = {type: "command", command: "python3 ~/.claude/hooks/statusline.py"}
       else error("Expected one agy settings object")
       end
     ' > "$RUN/agy-settings.json"
     tmp=$(mktemp "$settings.XXXXXX")
     trap 'rm -f "$tmp"' EXIT
     cat "$RUN/agy-settings.json" > "$tmp"
     mv "$tmp" "$settings"
   )
   ```

   A symlinked `settings.json` keeps its link: the write goes to the resolved
   target, through a temp file in that directory and an atomic `mv`.

5. ALWAYS check without credentials:
   `GEMINI_API_KEY=probe dispatch neon --settings '{"modelProvider":"gemini"}' -p /skills`
   lists `solve` and `dispatch`. With `-p /hooks` it prints four `kronael` lines.
   Before step 8 installs `dispatch`, run `agy` itself here and in 6.
   This does not contradict the sign-in rule: `--settings` lasts one run and
   is never saved, and the dummy key sends no request.

6. ALWAYS run `agy models </dev/null` first: exit 1 with `Please sign in`
   means report `agy not signed in`, leave the interactive sign-in (`agy`) to
   the user and skip the run below. On exit 0, ALWAYS check the signed-in agy
   with one real run from a neutral directory:

   ```sh
   dispatch helium -p 'Quote one rule from the Development Wisdom section of your global guidance and name one skill you can see.' \
     --output-format stream-json </dev/null
   ```

   The first output line is the `init` event: its `init.permission_mode` is
   `always-proceed`. The last line is the `result` event: its `result.response`
   quotes a wisdom rule and names a skill from `~/.agents/skills`. NEVER set
   `modelProvider` or `GEMINI_API_KEY` to get past a missing sign-in. The status line shows
   only in the TUI: its check is the user opening `agy` and seeing the
   bundle's line under the prompt box.

**Serena** — an MCP server over the installed language servers that also
edits. `software` → `serena.md` runs it one-shot over stdio for a rename; NEVER
register it with `claude mcp add` or in `~/.codex/config.toml` — a
registered server loads its tool list and manual into every session that
touches it. After `serena init`, set three keys in
`~/.serena/serena_config.yml`:

- `project_serena_folder_location: "<home>/.serena/projects/$projectFolderName"`,
  `<home>` written out as an absolute path. The default `$projectDir/.serena`
  writes Serena's cache and `project.yml` into every repo it opens — agent
  files NEVER live in a repo. Only `$projectDir` and `$projectFolderName`
  expand, so two checkouts with one folder name share one project folder.
- `web_dashboard: false` — else every one-shot start also starts a web
  dashboard server and opens a browser tab for it.
- `excluded_tools: [onboarding, list_memories, read_memory, write_memory, edit_memory, rename_memory, delete_memory]`
  — memory lives in Claude Code auto-memory and the diary; NEVER a second store.

**Security audit** — ALWAYS install the missing tools:

| Tool | Command | Skills |
|------|---------|--------|
| `bandit` | `uv tool install bandit` | /eval (red) |
| `pip-audit` | `uv tool install pip-audit` | /eval (red) |
| `semgrep` | `uv tool install semgrep` | /eval (red) |
| `govulncheck` | `GOBIN="$HOME/.local/bin" go install golang.org/x/vuln/cmd/govulncheck@latest` | /eval (red) |
| `trufflehog` | download `linux_amd64.tar.gz` from github.com/trufflesecurity/trufflehog/releases into `~/.local/bin` (NOT `go install` — its go.mod `replace` directives make `go install` refuse) | /eval (red) |
| `gitleaks` | download from github.com/gitleaks/gitleaks releases | /eval (red) |

**Video rendering** — ALWAYS install the missing tools and native dependencies:

| Tool | Command | Skills |
|------|---------|--------|
| `manim` | `uv tool install -p 3.13 manim`; native dependencies: `pkg-config`, Cairo and Pango development headers (apt `libcairo2-dev libpango1.0-dev`); `MathTex` needs `latex` and `dvisvgm` (apt `texlive-latex-base texlive-latex-recommended texlive-latex-extra dvisvgm`; the template needs `standalone.cls`), output needs `ffmpeg` | /create (manim) |
| `faster-whisper` | library, no CLI — the render script pulls it via `uv run --with faster-whisper`; NEVER `uv tool install` it (no entrypoints) | /create (video render) |

## ripwire — deterministic codebase maps for agents (step 7)

ALWAYS install ripwire when missing. `ripwire` (redhat-et, Apache-2.0) hands a coding
agent a ranked, deterministic call-graph map of a repo — relevant symbols,
callers, change-risk, tests to run — instead of blind grepping. Offline C++
binary: no API key, no embeddings, no daemon, no network calls. `software` →
`codemap.md` is its entry point. Install the prebuilt binary only, at the version
`codemap.md` was verified on (the installer verifies a mandatory sha256; its
`y/N` prompt reads nothing under Claude Code's `!`, so `RIPWIRE_INSTALL_YES=1`
stands in for it — running the command is the consent):

```sh
RIPWIRE_NO_ACTIVATE=1 RIPWIRE_INSTALL_YES=1 RIPWIRE_VERSION=v0.6.5 RIPWIRE_REPO=redhat-et/ripwire bash -c "$(curl -fsSL https://raw.githubusercontent.com/redhat-et/ripwire/main/scripts/install.sh)"
```

- Installs `ripwire` to `~/.local/bin` and touches no agent config.
- Without `RIPWIRE_NO_ACTIVATE=1` it also symlinks 16 of its 17 `ripwire-*`
  skills into `~/.claude/skills` (`ripwire-opt-remarks` stays staged unless
  `--contributor`) and activates for Codex when it finds `~/.codex` or
  `~/.agents`. Each adds an always-on listing entry that `codemap.md` already
  covers. As symlinks they survive a sync without a keep-list line.
- Its data-logging hooks stay OFF (gated behind an explicit `--hook`; even
  armed they log only a local hashed routing meter, never prompt/command/path
  text, `RIPWIRE_ROUTE_METER=0` to disable). Leave hooks off to keep it silent.
- NEVER register ripwire as an MCP server — ALWAYS let `codemap.md` run the
  CLI on demand.

## CLI tools (step 8)

Install the repo's standalone CLI tools so their `~/.local/bin` binaries track
the repo (a stale binary is the failure this prevents). ONLY when the tool's
source dir exists at the source root (clone/manual path; the Codex marketplace
snapshot carries them too). A plugin-only snapshot omits them — say so and
point to `cd <tool> && make install` from a clone. Each Makefile is idempotent,
so ALWAYS (re)install to refresh a stale binary. NEVER fail the whole sync if
one toolchain is missing — report that tool skipped and continue.

| Tool | Command | Notes |
|------|---------|-------|
| `rig` | `cd rig && make install` | git helpers: rig + rip/rif/rco/rir/rim; `rip -g` and `rif -g` push and fetch over HTTPS with the `gh` token |
| `kvs` | `cd kvs && make install` | key-value store on one SQLite file for scripts (`kvs/README.md`), and the memory of the `stop.py` hook: skipped, every Stop repeats its nudge (`hooks/flows.md` § stop.py); needs a Go toolchain |
| `dispatch` | `cd dispatch && make install` | model launchers: one symlink per model (`opus`, `gpt`, `neon`, ...) that cds into a directory argument and runs the model; qemubox reads its aliases from `dispatch models`; a headless worker of a Claude Code session needs `kvs` too |
| `udfix` | `cd udfix && make install` | needs a Go toolchain |
| `speclint` | `cd speclint && make install` | the `specs` skill's linter; uv manages Python 3.13+ |
| `ship` | `cd ship && make install` | the `ship` skill's CLI executor; uv manages Python 3.14+ |
| `diskclean` | `cd diskclean && make install` | frees disk space in two levels (`-1`, `-2`), removes as it finds, no dry run; bash only |
| `seccheck` | `cd seccheck && make install` | pinned gitleaks, zizmor and osv-scanner on the current git repo; Linux x86-64; downloads them on the first run |
| shell block | the block below, in `~/.bashrc` | `cd <project>` from `~/app`, `~/wk`, `~/sandbox`; `PI_OFFLINE=1` and `AGY_CLI_DISABLE_AUTO_UPDATE=true`; always |
| `qemubox` | `cd qemubox && make install` | builds and exports a VM image — needs Docker and the host dependencies in `qemubox/README.md`; refresh every sync |

The block's `CDPATH` is a plain shell variable, not exported: a
script that inherits CDPATH can `cd` somewhere unexpected. Its first entry is
empty, not `.`: the current directory still wins, and a `cd` into a local
directory prints nothing, so `$(cd sub && pwd)` stays one line. A root that does not exist is
skipped by `cd`. Write or replace the block; a symlinked `~/.bashrc` is edited
through the link:

```sh
python3 - <<'PY'
import os, re
p = os.path.expanduser('~/.bashrc')
BEGIN, END = '# >>> kronael shell >>>', '# <<< kronael shell <<<'
OLD = ('# >>> kronael cdpath >>>', '# <<< kronael cdpath <<<')
block = [BEGIN, 'CDPATH=:$HOME/app:$HOME/wk:$HOME/sandbox', 'export PI_OFFLINE=1',
         'export AGY_CLI_DISABLE_AUTO_UPDATE=true', END]
lines = open(p).read().splitlines() if os.path.exists(p) else []
pair = next(((b, e) for b, e in ((BEGIN, END), OLD) if b in lines), None)
if pair and pair[1] in lines[lines.index(pair[0]):]:
    i = lines.index(pair[0])
    lines[i:lines.index(pair[1], i) + 1] = block
elif pair or END in lines or OLD[1] in lines:
    raise SystemExit(f'{p}: a kronael shell marker without its pair; fix it by hand')
else:
    lines += ([''] if lines else []) + block
open(p, 'w').write('\n'.join(lines) + '\n')
others = [l for l in lines if re.match(r'\s*(export\s+)?CDPATH\b', l) and l != block[1]]
print('shell block written' + (f'; ~/.bashrc also sets CDPATH: {others}' if others else ''))
PY
```

## Server facts

For opted-in first syncs only, follow `skills/server-init/init.md` at the
source root after the bundle and tools are installed. It scans the host
read-only and writes `/etc/server/CLAUDE.md`, with sudo for that one file.
NEVER run it when `CLAUDE_SANDBOX` is set: the launcher writes the box's
sandbox note.
