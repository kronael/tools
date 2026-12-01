#!/usr/bin/env python3
# PreToolUse hook: block unsafe commands, unlinted GitHub text and an unasked review submit,
# ask before an approving review or PR merge, and emit per-language file nudges.
# PostToolUse, fed by post_tool_nudge.sh: reflow a written Markdown file when
# its repository opted in with a root .rumdl.toml.
# Also injects a repository's AGENTS.md or CLAUDE.md once per session when a tool call
# works in a repository the session has not loaded (Claude Code loads nested files for Read only).
# Production: silent-fail on any error, except an unsafe command is blocked and the GitHub text gate refuses on its own error.
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

from gh_text_lint import Action
from gh_text_lint import command_action
from gh_text_lint import command_reason
from gh_text_lint import mark_heredocs
from lib.state import hook_event

MARKDOWN_TOOLS = frozenset({'Write', 'Edit', 'MultiEdit'})
RUMDL_TIMEOUT_S = 5
TOOLS_OF_INTEREST = frozenset({'Read', 'Edit', 'Write', 'NotebookEdit', 'MultiEdit', 'apply_patch'})
COMMAND_TOOLS = frozenset({'Bash', 'exec_command'})
UNSAFE_COMMAND_PATTERNS = (
    (r'(?<!\S)git\s+reset\s+--hard\b', 'git reset --hard'),
    (r'(?<!\S)git\s+add\s+(?:-A|--all)\b', 'broad git add'),
    (r'(?<!\S)git\s+commit\b[^\n;|&]*\s--amend\b', 'git commit --amend'),
    (r'(?<!\S)git\s+commit\b[^\n;|&]*\s--no-verify\b', 'git commit --no-verify'),
    (r'(?<!\S)git\s+commit\b[\s\S]*(?i:co-authored-by)', 'Co-Authored-By trailer'),
    (r'(?<!\S)git\s+merge\b[^\n;|&]*\s--squash\b', 'git merge --squash'),
    (r'(?<!\S)git\s+rebase\b[^\n;|&]*\s(?:-i|--interactive)\b', 'git rebase -i'),
    (r'(?<!\S)git\s+(?:checkout|switch)\b[^\n;|&]*\s-[bBcC]\b', 'git branch creation'),
    (r'(?<!\S)git\s+worktree\s+add\b(?![^\n;|&]*--detach)', 'git worktree add without --detach'),
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?remote\s+(?:add|set-url)\b[^\n;|&]*https://', 'HTTPS remote'),
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?config[^\n;|&]*\sremote\.\S+url\s+\S*https://', 'HTTPS remote'),
    (r'(?<!\S)killall\b', 'killall'),
    # -r, -R and --recursive, with or without -f: the deny rules ban all three.
    (r'(?<!\S)rm\s+(?:-[a-zA-Z]*[rR]|--recursive)', 'recursive rm'),
)

EXT_SKILLS = {
    '.go': '/go',
    '.rs': '/rs',
    '.py': '/py',
    '.ts': '/ts',
    '.tsx': '/tsx',
    '.sql': '/sql',
    '.sh': '/sh',
    '.bash': '/sh',
    '.zsh': '/sh',
    '.html': '/htmx',
    '.htm': '/htmx',
    '.jinja': '/htmx',
    '.j2': '/htmx',
    '.heex': '/htmx',
}
RULES_FILES = ('AGENTS.md', 'CLAUDE.md')
RULES_MAX_BYTES = 40_000
SHELL_TOKEN_RE = re.compile(
    r"""(?:'[^']*'|"(?:\\[\s\S]|[^"\\])*"|\\[\s\S]|[^\s;&|()'"\\])+|[;&|()\n]"""
)
SHELL_QUOTE_RE = re.compile(r"""'([^']*)'|"((?:\\[\s\S]|[^"\\])*)"|\\([\s\S])""")
SHELL_SEPARATORS = frozenset(';&|()\n')
SHELL_WRAPPERS = frozenset({'sudo', 'env', 'time', 'command', 'exec'})
SHELL_DIRS_MAX = 32
CD_FLAGS = frozenset({'-L', '-P', '-e', '-@', '--'})
CODE_SKILLS = frozenset({*EXT_SKILLS.values(), '/mk'})


def skill_for(path: str) -> str | None:
    """Pure: map a file path to its language skill, or None."""
    if not isinstance(path, str) or not path:
        return None
    lower = os.path.basename(path).lower()
    if lower == 'skill.md' or lower in ('claude.md', 'agents.md'):
        return '/wisdom'
    if lower.endswith('.md') and 'skills' in path.split('/')[:-1]:
        return '/wisdom'
    if lower == 'pyproject.toml':
        return '/py'
    if lower in ('makefile', 'gnumakefile') or lower.endswith(('.mk', '.make')):
        return '/mk'
    if lower == 'dockerfile' or lower.startswith('dockerfile.'):
        return '/ops'
    if lower in ('docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml'):
        return '/ops'
    if '.github/workflows/' in path or '/ansible/' in path:
        return '/ops'
    if lower.endswith(('.service', '.timer', '.socket', '.ansible.yml')):
        return '/ops'
    return EXT_SKILLS.get(os.path.splitext(lower)[1])


def extract_path(data: object) -> str:
    """Pure: pull file_path or notebook_path from a PreToolUse payload, '' if absent."""
    if not isinstance(data, dict):
        return ''
    ti = data.get('tool_input')
    if not isinstance(ti, dict):
        return ''
    if data.get('tool_name') == 'apply_patch':
        path = extract_apply_patch_path(ti)
        if path:
            return path
    return ti.get('file_path') or ti.get('notebook_path') or ''


APPLY_PATCH_HEADERS = (
    '*** Add File: ',
    '*** Update File: ',
    '*** Delete File: ',
    '*** Move to: ',
)


def apply_patch_paths(tool_input: dict) -> list[str]:
    """Pure: every path a Codex apply_patch names, in patch order, a rename's
    destination included."""
    patch = tool_input.get('patch')
    if not isinstance(patch, str):
        return []
    paths: list[str] = []
    for line in patch.splitlines():
        for prefix in APPLY_PATCH_HEADERS:
            if line.startswith(prefix):
                path = line[len(prefix) :].strip()
                if path and path not in paths:
                    paths.append(path)
    return paths


def extract_apply_patch_path(tool_input: dict) -> str:
    paths = apply_patch_paths(tool_input)
    return paths[0] if paths else ''


def extract_command(data: object) -> str:
    if not isinstance(data, dict):
        return ''
    ti = data.get('tool_input')
    if not isinstance(ti, dict):
        return ''
    value = ti.get('command') or ti.get('cmd')
    if isinstance(value, str):
        return value
    return ''


def unsafe_command_reason(command: str, harness: str | None = None) -> str | None:
    for pattern, reason in UNSAFE_COMMAND_PATTERNS:
        if re.search(pattern, command):
            return reason
    if harness != 'codex':
        return None
    code, _ = mark_heredocs(command)
    values = []
    parts = []
    offset = 0
    for match in re.finditer(r"""'[^']*'|"(?:\\[\s\S]|[^"\\])*"|\\[\s\S]""", code):
        parts.append(code[offset : match.start()])
        word = match.group()
        if word != '\\\n':
            parts.append(f'\x00q{len(values)}\x00')
            values.append(shlex.split(word)[0])
        offset = match.end()
    parts.append(code[offset:])
    lexer = shlex.shlex(''.join(parts), posix=True, punctuation_chars=';&|()\n')
    lexer.whitespace = ' \t\r'
    lexer.whitespace_split = True
    try:
        commands = [[]]
        for token in lexer:
            if token and not token.strip(';&|()\n'):
                commands.append([])
                continue
            word = token
            for index, value in enumerate(values):
                word = word.replace(f'\x00q{index}\x00', value)
            commands[-1].append(word)
    except ValueError:
        return None
    for tokens in commands:
        words = iter(tokens)
        for token in words:
            if token in {'env', 'command', 'exec', 'sudo', 'nohup', 'if', 'then', 'do', '!'}:
                continue
            if token in {'-u', '--unset', '--user', '-g', '--group', '--chdir'}:
                next(words, None)
                continue
            if token.startswith('-') or re.match(r'^[A-Za-z_]\w*=', token):
                continue
            break
        else:
            continue
        if os.path.basename(token) != 'codex':
            continue
        args = list(words)
        options = args[: args.index('--')] if '--' in args else args
        if any(arg in {'-h', '--help', '-V', '--version'} for arg in options):
            continue
        arguments = iter(args)
        execution = False
        for arg in arguments:
            if arg == '--':
                break
            if arg in {
                '-C',
                '--cd',
                '-c',
                '--config',
                '-m',
                '--model',
                '-p',
                '--profile',
                '-a',
                '--ask-for-approval',
                '-s',
                '--sandbox',
                '-i',
                '--image',
                '--add-dir',
                '--enable',
                '--disable',
                '--local-provider',
                '-o',
                '--output-last-message',
                '--output-schema',
                '--color',
                '--remote',
                '--remote-auth-token-env',
                '--thread-source',
                '--cyber-access-program',
            }:
                next(arguments, None)
                continue
            if arg.startswith('-'):
                continue
            if arg == 'resume':
                return 'recursive codex execution'
            if arg in {'exec', 'e'} and not execution:
                execution = True
                continue
            break
    return None


def process(data: object) -> dict | None:
    """Pure: parsed hook JSON → hookSpecificOutput dict, or None for silent."""
    if isinstance(data, dict) and data.get('tool_name') in COMMAND_TOOLS:
        command = extract_command(data)
        reason = unsafe_command_reason(command, data.get('harness'))
        if reason:
            return {
                'decision': 'block',
                'reason': f'block: unsafe command blocked ({reason}).',
            }
        refused = command_reason(command, data.get('cwd'), data.get('transcript_path'))
        if refused:
            return {'decision': 'block', 'reason': f'block: {refused}'}
        try:
            action = command_action(command, data.get('cwd'))
        except Exception as err:
            return {'decision': 'block', 'reason': f'block: cannot inspect GitHub action ({err})'}
        if action in {Action.APPROVE, Action.MERGE}:
            label = 'approving review' if action is Action.APPROVE else 'PR merge'
            if data.get('harness') == 'codex':
                decision = 'deny'
                reason = (
                    'Codex PreToolUse hooks cannot request command approval; '
                    f'this {label} is blocked. A human can run it directly or '
                    'use a supported interactive Claude session. '
                    f'Pending command: {command}'
                )
            else:
                decision = 'ask'
                reason = f'Approve this {label} command.'
            return {
                'hookSpecificOutput': {
                    'hookEventName': 'PreToolUse',
                    'permissionDecision': decision,
                    'permissionDecisionReason': reason,
                }
            }
        words = re.split(r'[\s\'"`=<>|;&(){},:]+', command)
        if any(skill_for(word) == '/wisdom' for word in words):
            return {
                'hookSpecificOutput': {
                    'hookEventName': 'PreToolUse',
                    'additionalContext': 'The command names an instruction file — follow /wisdom conventions before changing it.',
                },
            }
        return None

    if not isinstance(data, dict) or data.get('tool_name') not in TOOLS_OF_INTEREST:
        return None
    path = extract_path(data)
    skill = skill_for(path)
    if not skill:
        return None
    code = ' Read ~/.claude/skills/software/code.md first.' if skill in CODE_SKILLS else ''
    return {
        'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'additionalContext': f'Editing/reading {os.path.basename(path)} — follow {skill} conventions.{code}',
        },
    }


def find_repo_root(path: str) -> str | None:
    """Pure: the nearest directory above the file that holds `.git` (a
    worktree's `.git` file included), or None outside a repository."""
    directory = os.path.dirname(os.path.abspath(path))
    while True:
        if os.path.lexists(os.path.join(directory, '.git')):
            return directory
        parent = os.path.dirname(directory)
        if parent == directory:
            return None
        directory = parent


def find_rumdl(root: str) -> str | None:
    """Side-effecting: the repository's pinned binary, else the one on PATH."""
    pinned = os.path.join(root, 'node_modules', '.bin', 'rumdl')
    if os.access(pinned, os.X_OK):
        return pinned
    return shutil.which('rumdl')


def post_tool_context(text: str) -> dict:
    return {
        'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': text},
    }


def format_markdown(data: object) -> dict | None:
    """Side-effecting: `rumdl fmt` on the `.md` a write tool touched, from its
    repository root so the config's `exclude` applies, when that root holds
    `.rumdl.toml`. Silent when rumdl ran: Claude Code itself reports a file a
    hook changed. One line when rumdl is missing, fails or times out; a
    timed-out run gets the bytes the tool wrote put back."""
    if not isinstance(data, dict) or data.get('tool_name') not in MARKDOWN_TOOLS:
        return None
    path = extract_path(data)
    if not isinstance(path, str) or not path.lower().endswith('.md') or not os.path.isfile(path):
        return None
    path = os.path.realpath(path)
    root = find_repo_root(path)
    if root is None or not os.path.isfile(os.path.join(root, '.rumdl.toml')):
        return None
    name = os.path.relpath(path, root)
    rumdl = find_rumdl(root)
    if rumdl is None:
        return post_tool_context(f'rumdl is not installed; {name} was not reflowed.')
    with open(path, 'rb') as fh:
        written = fh.read()
    try:
        result = subprocess.run(
            [rumdl, 'fmt', '--', name],
            cwd=root,
            capture_output=True,
            encoding='utf-8',
            errors='replace',
            timeout=RUMDL_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as err:
        with open(path, 'wb') as fh:
            fh.write(written)
        return post_tool_context(f'rumdl failed on {name}: {err}')
    if result.returncode != 0:
        lines = (result.stderr + result.stdout).strip().splitlines()
        first = lines[0] if lines else ''
        return post_tool_context(f'rumdl exited {result.returncode} on {name}: {first}')
    return None


def has_seen(cache_file: str, key: str) -> bool:
    """Side-effecting: True if key is in cache. Silent on OSError."""
    try:
        with open(cache_file, encoding='utf-8', errors='replace') as fh:
            return key in {line.rstrip('\n') for line in fh}
    except OSError:
        return False


def remember(cache_file: str, key: str) -> None:
    """Side-effecting: append key to cache. Silent on OSError."""
    with contextlib.suppress(OSError), open(cache_file, 'a', encoding='utf-8') as fh:
        fh.write(key + '\n')


def resolve_dir(arg: str, base: str) -> str | None:
    """Pure: an absolute real path for a `cd` or `git -C` argument, None when the
    shell would expand it (`$VAR`, backticks, `-`) or it is empty."""
    if not arg or arg == '-' or '$' in arg or '`' in arg:
        return None
    return os.path.realpath(os.path.join(base, os.path.expanduser(arg)))


def unquote_word(word: str) -> str:
    def unquote(m: re.Match[str]) -> str:
        if m.group(1) is not None:
            return m.group(1)
        if m.group(2) is not None:
            return re.sub(r'\\(["\\$`])', r'\1', m.group(2))
        return '' if m.group(3) == '\n' else m.group(3)

    return SHELL_QUOTE_RE.sub(unquote, word)


def segment_dirs(words: list[str], current: str, dirs: list[str]) -> str:
    """Pure: add the directories one simple command works in to dirs and return
    the directory the shell is in afterwards."""
    start = 0
    while start < len(words) and (words[start] in SHELL_WRAPPERS or '=' in words[start]):
        start += 1
    if start >= len(words):
        return current
    if words[start] == 'cd':
        rest = [word for word in words[start + 1 :] if word not in CD_FLAGS]
        target = resolve_dir(rest[0], current) if rest else None
        if not target:
            return current
        dirs.append(target)
        return target
    if words[start] == 'git':
        target = current
        i = start + 1
        while i < len(words) and words[i].startswith('-'):
            if words[i] == '-C' and i + 1 < len(words):
                resolved = resolve_dir(words[i + 1], target)
                if not resolved:
                    return current
                target = resolved
            i += 2 if words[i] in ('-C', '-c') else 1
        if target != current:
            dirs.append(target)
    return current


def shell_dirs(command: str, current: str) -> list[str]:
    """Pure: the `cd` and `git -C` targets of a shell command, in one linear
    pass. Quoted text and heredoc bodies are data; a `( … )` group restores
    the directory it started in."""
    with contextlib.suppress(ValueError):
        command, _ = mark_heredocs(command)
    dirs: list[str] = []
    outer: list[str] = []
    words: list[str] = []
    for part in [*SHELL_TOKEN_RE.findall(command), ';']:
        if part not in SHELL_SEPARATORS:
            words.append(unquote_word(part))
            continue
        current = segment_dirs(words, current, dirs)
        if len(dirs) >= SHELL_DIRS_MAX:
            break
        words = []
        if part == '(':
            outer.append(current)
        elif part == ')' and outer:
            current = outer.pop()
    return dirs


def work_dirs(data: dict) -> list[str]:
    """Pure: the directories a tool call works in: its cwd, a command's
    `workdir`, each `cd` and `git -C` target of a shell command, the directory
    of a file path. The cwd is first."""
    cwd = data.get('cwd')
    if not isinstance(cwd, str) or not cwd:
        return []
    dirs = [os.path.realpath(cwd)]
    if data.get('tool_name') in COMMAND_TOOLS:
        tool_input = data.get('tool_input')
        workdir = tool_input.get('workdir') if isinstance(tool_input, dict) else None
        current = dirs[0]
        if isinstance(workdir, str):
            current = resolve_dir(workdir, current) or current
            dirs.append(current)
        dirs += shell_dirs(extract_command(data), current)
    elif data.get('tool_name') in TOOLS_OF_INTEREST:
        ti = data.get('tool_input')
        paths = (
            apply_patch_paths(ti)
            if data.get('tool_name') == 'apply_patch'
            else [extract_path(data)]
        )
        for path in paths:
            target = resolve_dir(path, dirs[0]) if path else None
            if target:
                dirs.append(os.path.dirname(target))
    return list(dict.fromkeys(dirs))


def repo_rules_file(root: str) -> str | None:
    for name in RULES_FILES:
        path = os.path.join(root, name)
        if os.path.isfile(path):
            return path
    return None


def read_rules(path: str) -> tuple[int, bytes | None]:
    """Side-effecting: the file's size and its bytes, None when over the limit
    (not read)."""
    size = os.stat(path).st_size
    if size > RULES_MAX_BYTES:
        return size, None
    with open(path, 'rb') as fh:
        return size, fh.read(RULES_MAX_BYTES)


def load_repo_rules(data: object, cache_file: str) -> str | None:
    """Side-effecting: the text of the AGENTS.md (else CLAUDE.md) of each
    repository this call works in that the session has not loaded, else None.
    The first call of a session marks its own cwd's repository loaded: Claude
    Code read that file at start. A worktree whose file is byte-identical to
    one already injected adds nothing. Silent on any error."""
    try:
        if not isinstance(data, dict):
            return None
        dirs = work_dirs(data)
        if not dirs:
            return None
        # Codex sends each command's own directory as cwd, not the launch directory.
        if data.get('harness') != 'codex' and not has_seen(cache_file, 'start'):
            remember(cache_file, 'start')
            start_root = find_repo_root(os.path.join(dirs[0], 'x'))
            if start_root:
                remember(cache_file, f'rules\t{start_root}')
                start_file = repo_rules_file(start_root)
                with contextlib.suppress(OSError):
                    _, raw = read_rules(start_file) if start_file else (0, None)
                    if raw is not None:
                        remember(cache_file, f'rules-hash\t{hashlib.sha256(raw).hexdigest()}')
        global_file = os.path.realpath(os.path.expanduser('~/.claude/CLAUDE.md'))
        texts = []
        for directory in dirs:
            root = find_repo_root(os.path.join(directory, 'x'))
            if not root or has_seen(cache_file, f'rules\t{root}'):
                continue
            path = repo_rules_file(root)
            if path and os.path.realpath(path) != global_file:
                try:
                    size, raw = read_rules(path)
                except OSError:
                    continue
                name = os.path.basename(path)
                if raw is None:
                    texts.append(
                        f'This session works in {root}; read its {name} ({size} bytes) before acting there.'
                    )
                else:
                    digest = hashlib.sha256(raw).hexdigest()
                    if not has_seen(cache_file, f'rules-hash\t{digest}'):
                        remember(cache_file, f'rules-hash\t{digest}')
                        body = raw.decode('utf-8', errors='replace')
                        texts.append(
                            f'This session works in {root}; its {name} applies there:\n\n{body}'
                        )
            remember(cache_file, f'rules\t{root}')
        return '\n\n'.join(texts) or None
    except Exception:
        return None


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError):
        return
    if isinstance(data, dict) and hook_event(data) == 'PostToolUse':
        result = format_markdown(data)
        if result:
            with contextlib.suppress(OSError, ValueError):
                print(json.dumps(result))
        return
    result = process(data)
    if not isinstance(data, dict):
        return

    # A block is a ban and must fire on EVERY unsafe command. The dedup cache
    # below keys on (skill, path); a Bash call carries neither, so all of them
    # share one key and the second unsafe command in a session goes through.
    hook_output = (result or {}).get('hookSpecificOutput', {})
    if result and (result.get('decision') == 'block' or 'permissionDecision' in hook_output):
        with contextlib.suppress(OSError, ValueError):
            print(json.dumps(result))
        return

    session = str(data.get('session_id') or 'default').replace('/', '_').replace('\\', '_')
    cache_dir = os.path.expanduser('~/.claude/tmp/extnudge')
    cache_file = os.path.join(cache_dir, f'{session}.txt')
    with contextlib.suppress(OSError):
        os.makedirs(cache_dir, exist_ok=True)
    texts = []
    if result:
        path = extract_path(data)
        key = f'{skill_for(path) or ""}\t{path}'
        if not has_seen(cache_file, key):
            remember(cache_file, key)
            texts.append(hook_output.get('additionalContext') or '')
    rules = load_repo_rules(data, cache_file)
    if rules:
        texts.append(rules)
    texts = [text for text in texts if text]
    if not texts:
        return
    out = {
        'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'additionalContext': '\n\n'.join(texts),
        }
    }
    with contextlib.suppress(OSError, ValueError):
        print(json.dumps(out))


if __name__ == '__main__':
    # Hooks must never crash a tool call.
    with contextlib.suppress(Exception):
        main()
    sys.exit(0)
