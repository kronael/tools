#!/usr/bin/env python3
# PreToolUse hook: block unsafe commands, unlinted GitHub text and an unasked review submit,
# ask before an approving review or PR merge, and emit per-language file nudges.
# PostToolUse, fed by post_tool_nudge.sh: reflow a written Markdown file when
# its repository opted in with a root .rumdl.toml.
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
import time
from enum import Enum

from gh_text_lint import HEREDOC
from gh_text_lint import MARKED
from gh_text_lint import Action
from gh_text_lint import command_action
from gh_text_lint import command_reason
from gh_text_lint import find_posts
from gh_text_lint import github_action
from gh_text_lint import mark_heredocs
from gh_text_lint import shell_substitutions
from lib import kvs
from lib.state import hook_event
from lib.state import session_state

MARKDOWN_TOOLS = frozenset({'Write', 'Edit', 'MultiEdit'})
RUMDL_TIMEOUT_S = 5
TOOLS_OF_INTEREST = frozenset({'Read', 'Edit', 'Write', 'NotebookEdit', 'MultiEdit', 'apply_patch'})
COMMAND_TOOLS = frozenset({'Bash', 'exec_command'})
SETTINGS_PATH = '~/.claude/settings.json'
UNSAFE_COMMAND_PATTERNS = (
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?reset\s+--hard\b', 'git reset --hard'),
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?add\s+(?:-A|--all)\b', 'broad git add'),
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?commit\b[^\n;|&]*\s--amend\b', 'git commit --amend'),
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?commit\b[^\n;|&]*\s--no-verify\b', 'git commit --no-verify'),
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?commit\b[\s\S]*(?i:co-authored-by)', 'Co-Authored-By trailer'),
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?merge\b[^\n;|&]*\s--squash\b', 'git merge --squash'),
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?rebase\b[^\n;|&]*\s(?:-i|--interactive)\b', 'git rebase -i'),
    (
        r'(?<!\S)git\s+(?:-C\s+\S+\s+)?(?:checkout|switch)\b[^\n;|&]*\s-[bBcC]\b',
        'git branch creation',
    ),
    (
        r'(?<!\S)git\s+(?:-C\s+\S+\s+)?worktree\s+add\b(?![^\n;|&]*--detach)',
        'git worktree add without --detach',
    ),
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?remote\s+(?:add|set-url)\b[^\n;|&]*https://', 'HTTPS remote'),
    (r'(?<!\S)git\s+(?:-C\s+\S+\s+)?config[^\n;|&]*\sremote\.\S+url\s+\S*https://', 'HTTPS remote'),
    (r'(?<!\S)killall\b', 'killall'),
    # -r, -R and --recursive, with or without -f: the deny rules ban all three.
    (r'(?<!\S)rm\s+(?:-[a-zA-Z]*[rR]|--recursive)', 'recursive rm'),
    (r'(?<!\S)kvs\b[^\n;|&]*\b(?:set|incr)\b[^\n;|&]*\bgrant-', 'grant write'),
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


def substitutions(code: str) -> list[str]:
    """Bodies of $(...), `...` and (...) subshells outside single quotes."""
    found: list[str] = []
    stack: list[int] = []
    quote = ''
    tick = -1
    i = 0
    while i < len(code):
        ch = code[i]
        if ch == '\\' and quote != "'":
            i += 2
            continue
        if quote == "'":
            if ch == "'":
                quote = ''
        elif ch == "'" and quote != '"':
            quote = ch
        elif ch == '"':
            quote = '' if quote == '"' else '"'
        elif ch == '`':
            if tick < 0:
                tick = i + 1
            else:
                found.append(code[tick:i])
                tick = -1
        elif ch == '(' and (quote != '"' or code[i - 1 : i] == '$'):
            stack.append(i + 1)
        elif ch == ')' and stack:
            found.append(code[stack.pop() : i])
        i += 1
    return found


def strip_comments(code: str) -> str:
    """Drop each unquoted # at word start and the rest of its line; keep the newline."""
    out: list[str] = []
    quote = ''
    i = 0
    while i < len(code):
        ch = code[i]
        if ch == '\\' and quote != "'" and i + 1 < len(code):
            out.append(code[i : i + 2])
            i += 2
            continue
        if quote:
            if ch == quote:
                quote = ''
        elif ch in '\'"':
            quote = ch
        elif ch == '#' and (not out or out[-1].isspace() or out[-1] in ';|&('):
            while i < len(code) and code[i] != '\n':
                i += 1
            continue
        out.append(ch)
        i += 1
    return ''.join(out)


def heredoc_substitutions(code: str, docs: list[str]) -> list[str]:
    """Bodies of $(...) and backticks in unquoted heredocs, which the shell runs."""
    found: list[str] = []
    for marker in MARKED.finditer(code):
        line_start = code.rfind('\n', 0, marker.start() - 1) + 1
        header = HEREDOC.search(code, line_start, marker.start())
        if header and not any(c in header.group(1) for c in '\'"\\'):
            doc = docs[int(marker.group(1))]
            found.extend(body for _, body in shell_substitutions(doc, heredoc=True)[1])
    return found


def command_segments(command: str) -> list[str]:
    """The simple commands: split on && || ; | |& & and newlines outside quotes,
    plus those nested in $(...), backticks and subshells; comments are not commands."""
    code, docs = mark_heredocs(command)
    code = strip_comments(code)
    segments: list[str] = []
    current: list[str] = []
    quote = ''
    i = 0
    while i < len(code):
        ch = code[i]
        if quote:
            if ch == '\\' and quote == '"' and i + 1 < len(code):
                current.append(code[i : i + 2])
                i += 2
                continue
            if ch == quote:
                quote = ''
        elif ch in '\'"':
            quote = ch
        elif ch == '\\' and i + 1 < len(code):
            current.append(code[i : i + 2])
            i += 2
            continue
        elif ch in ';|&\n' and not (ch == '&' and '>' in code[max(i - 1, 0) : i + 2]):
            segments.append(''.join(current).strip())
            current = []
            i += 1
            continue
        current.append(ch)
        i += 1
    segments.append(''.join(current).strip())
    out = [seg.lstrip('( ') for seg in segments if seg]
    for inner in [*substitutions(code), *heredoc_substitutions(code, docs)]:
        out.extend(command_segments(inner))
    return [seg for seg in out if seg]


ASSIGNMENT = re.compile(r"""[A-Za-z_]\w*=(?:'[^']*'|"[^"]*"|\\.|[^\s'"\\])*\s+""")
SHELL_KEYWORDS = {'if', 'then', 'elif', 'else', 'do', 'while', 'until', '!', '{'}
WRAPPER_FLAG_ARGS = {'timeout': {'-s', '-k', '--signal', '--kill-after'}, 'nice': {'-n'}}


def strip_wrapper(words: list[str]) -> list[str] | None:
    """The words after a leading wrapper or shell keyword, as Claude Code strips them."""
    name = words[0]
    if name in SHELL_KEYWORDS:
        return words[1:]
    if name == 'xargs':
        return words[1:] if len(words) > 1 and not words[1].startswith('-') else None
    if name not in {'timeout', 'time', 'nice', 'nohup', 'stdbuf', 'command', 'builtin', 'noglob'}:
        return None
    rest = words[1:]
    takes = WRAPPER_FLAG_ARGS.get(name, set()) | ({'-i', '-o', '-e'} if name == 'stdbuf' else set())
    while rest and rest[0].startswith('-'):
        rest = rest[2:] if rest[0] in takes else rest[1:]
    if name == 'timeout' and rest:
        rest = rest[1:]
    return rest


def segment_variants(segment: str) -> list[str]:
    """The segment and each form left after stripping assignments and wrappers."""
    variants = [segment]
    current = segment
    while True:
        match = ASSIGNMENT.match(current)
        if match:
            current = current[match.end() :]
        else:
            words = current.split()
            rest = strip_wrapper(words) if words else None
            if rest is None:
                return variants
            current = ' '.join(rest)
        if not current:
            return variants
        variants.append(current)


def settings_rules(kind: str) -> list[str]:
    try:
        with open(os.path.expanduser(SETTINGS_PATH), encoding='utf-8') as fh:
            rules = json.load(fh)['permissions'][kind]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    if not isinstance(rules, list):
        return []
    return [
        '*' if rule in ('Bash', 'Bash(*)') else rule[len('Bash(') : -1]
        for rule in rules
        if isinstance(rule, str)
        and (rule == 'Bash' or (rule.startswith('Bash(') and rule.endswith(')')))
    ]


def rule_matches(rule: str, segment: str) -> bool:
    """Claude Code's Bash rule grammar: * is the only wildcard; a lone trailing
    ' *' or ':*' also matches the bare command."""
    if rule.count('*') == 1 and rule.endswith((' *', ':*')):
        prefix = rule[:-2]
        return segment == prefix or segment.startswith(prefix + ' ')
    pattern = '.*'.join(re.escape(part) for part in rule.split('*'))
    return re.fullmatch(pattern, segment, re.DOTALL) is not None


def settings_decision(command: str) -> tuple[str, str] | None:
    """The Claude settings Bash rule a command hits: ('deny'|'ask', rule), first deny wins."""
    segments = [v for seg in command_segments(command) for v in segment_variants(seg)]
    for kind in ('deny', 'ask'):
        for rule in settings_rules(kind):
            if any(rule_matches(rule, seg) for seg in segments):
                return kind, rule
    return None


class Grant(str, Enum):
    PR = 'pr'
    LAND = 'land'


GRANT_TTL_S = {Grant.PR: 86400, Grant.LAND: 600}
GRANT_TEXT = {
    Grant.PR: 'PR work for 1 day',
    Grant.LAND: 'writes to the default head for 10 minutes',
}
ASKED_TTL_S = 86400
GH_TIMEOUT_S = 3
DEFAULT_HEADS = frozenset({'master', 'main'})
PUSH_FLAGS = frozenset(
    {
        '-u',
        '--set-upstream',
        '-q',
        '--quiet',
        '-v',
        '--verbose',
        '-n',
        '--dry-run',
        '-g',
        '-o',
        '--push-option',
        '--porcelain',
        '--progress',
    }
)
UNREAD_REF = re.compile(r'^[+:]|[$`*?]|refs/tags/|^(?:HEAD|@)$')
PULL_MERGE = re.compile(r'(.*/pulls/[^/\s]+)/merge(?:-async)?/?(?:\?\S*)?')
MERGE_VALUE_FLAGS = frozenset(
    {
        '-b',
        '--body',
        '-F',
        '--body-file',
        '-t',
        '--subject',
        '-A',
        '--author-email',
        '--match-head-commit',
    }
)


def push_refs(words: list[str]) -> list[str] | None:
    """Pure: the arguments of a `git push`, `rip` or `rig p|push` without the remote;
    None when the words are not a push."""
    name = os.path.basename(words[0])
    if name == 'rip':
        return words[1:]
    if name == 'rig' and words[1:2] in (['p'], ['push'], ['rip']):
        return words[2:]
    if name != 'git':
        return None
    i = 1
    while i < len(words) and words[i] in ('-C', '-c'):
        i += 2
    if words[i : i + 1] != ['push']:
        return None
    rest = words[i + 1 :]
    remote = next((n for n, word in enumerate(rest) if not word.startswith('-')), len(rest))
    return rest[:remote] + rest[remote + 1 :]


def push_grant(refs: list[str]) -> Grant | None:
    """Pure: LAND when a ref names master or main on either side of its colon, else PR;
    None for a flag it does not know, a delete, a tag or a destination the text does not name."""
    names: set[str] = set()
    for ref in refs:
        if ref.startswith('-'):
            if ref.split('=')[0] not in PUSH_FLAGS:
                return None
            continue
        if UNREAD_REF.search(ref):
            return None
        names.update(part.removeprefix('refs/heads/') for part in ref.split(':'))
    if not names:
        return None
    return Grant.LAND if names & DEFAULT_HEADS else Grant.PR


def run_gh(args: list[str], cwd: str) -> str | None:
    """Side-effecting: the output of one `gh` read; None when it fails or takes longer
    than GH_TIMEOUT_S."""
    try:
        done = subprocess.run(
            ['gh', *args],
            cwd=cwd,
            capture_output=True,
            encoding='utf-8',
            errors='replace',
            timeout=GH_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def merge_base(words: list[str], directory: str) -> str | None:
    """Side-effecting: the base branch of the PR that a `gh pr merge` or a REST merge
    names, from one `gh` read; None for a GraphQL merge and when GitHub does not answer."""
    found = next((m for m in map(PULL_MERGE.fullmatch, words) if m), None)
    if found:
        return run_gh(['api', found.group(1), '--jq', '.base.ref'], directory)
    if 'merge' not in words:
        return None
    selector: list[str] = []
    repo: list[str] = []
    rest = iter(words[1:])
    for word in rest:
        if word in ('-R', '--repo'):
            repo = ['--repo', next(rest, '')]
        elif word.startswith(('--repo=', '-R')):
            repo = [word]
        elif word in MERGE_VALUE_FLAGS:
            next(rest, None)
        elif not selector and not word.startswith('-') and word not in ('pr', 'merge'):
            selector = [word]
    view = ['pr', 'view', *selector, *repo, '--json', 'baseRefName', '--jq', '.baseRefName']
    return run_gh(view, directory)


def segment_grant(segment: str, docs: list[str], directory: str) -> Grant | None:
    variant = segment_variants(segment)[-1]
    words = shlex.split(variant)
    refs = push_refs(words)
    if refs is not None:
        return push_grant(refs)
    if words[0] != 'gh':
        return None
    action = github_action(variant, docs, directory)
    if action is Action.APPROVE:
        return Grant.LAND
    if action is Action.MERGE:
        hidden = ASSIGNMENT.match(segment) or '--hostname' in words
        base = None if hidden else merge_base(words, directory)
        return Grant.PR if base and base not in DEFAULT_HEADS else Grant.LAND
    if action is Action.SUBMIT or find_posts(variant):
        return Grant.PR
    return None


def command_grant(command: str, directory: str) -> Grant | None:
    """The grant that covers the whole command; None when one of its simple commands is
    not a `cd`, a push or a `gh` call a grant covers. Raises what `github_action` and
    `shlex.split` raise."""
    _, docs = mark_heredocs(command)
    grants = set()
    for segment in command_segments(command):
        if segment.startswith('cd '):
            continue
        grant = segment_grant(segment, docs, directory)
        if grant is None:
            return None
        grants.add(grant)
    if not grants:
        return None
    return Grant.LAND if Grant.LAND in grants else Grant.PR


def grant_place(data: dict) -> tuple[kvs.Store, str, str] | None:
    """The store of a shell call's session and repository, the key that marks the call
    as asked, and the directory the call works in; None without a session or a cwd."""
    session = data.get('session_id')
    dirs = work_dirs(data)
    if data.get('tool_name') not in COMMAND_TOOLS or not session or not dirs:
        return None
    digest = hashlib.sha256(extract_command(data).encode()).hexdigest()[:16]
    return kvs.Store(dirs[-1], session), f'grant-asked-{digest}', dirs[-1]


def answer_request(data: dict) -> dict | None:
    """Side-effecting, PermissionRequest: allow a call a live grant covers; else mark it
    asked, so that add_grant can tell a yes from a call nobody was asked about."""
    place = grant_place(data)
    if place is None:
        return None
    store, asked, directory = place
    try:
        grant = command_grant(extract_command(data), directory)
    except Exception:
        return None
    if grant is None:
        return None
    until = store.get(f'grant-{grant.value}')
    if until:
        return {
            'systemMessage': f'allowed by the approval of {GRANT_TEXT[grant]}, {until}',
            'hookSpecificOutput': {
                'hookEventName': 'PermissionRequest',
                'decision': {'behavior': 'allow'},
            },
        }
    if not store.set(asked, grant.value, ASKED_TTL_S):
        return None
    text = f'a yes here also approves {GRANT_TEXT[grant]} in this session and repository'
    return {'systemMessage': text}


def add_grant(data: dict) -> dict | None:
    """Side-effecting, PostToolUse: the call was marked asked and it ran, so its prompt
    got a yes. Write the grant of the mark's class, once per mark."""
    place = grant_place(data)
    if place is None:
        return None
    store, asked, directory = place
    try:
        grant = Grant(store.get(asked))
    except ValueError:
        return None
    if not store.set(asked, 'used', 1, if_old=grant.value):
        return None
    ttl = GRANT_TTL_S[grant]
    until = time.strftime('until %Y-%m-%d %H:%M', time.localtime(time.time() + ttl))
    store.set(f'grant-{grant.value}', until, ttl)
    end = f'kvs -p {directory} del grant-{grant.value}'
    return {'systemMessage': f'approved: {GRANT_TEXT[grant]}, {until}. End it early: {end}'}


def ask_output(data: dict, label: str, command: str) -> dict:
    """An ask for the harness; Codex PreToolUse cannot ask, so it gets a deny."""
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
        native = data.get('harness') is None and os.environ.get('PI_CLAUDE_HOOKS') != '1'
        decided = None if native else settings_decision(command)
        if decided and decided[0] == 'deny':
            return {
                'decision': 'block',
                'reason': f'block: denied by settings rule {decided[1]}',
            }
        refused = command_reason(command, data.get('cwd'))
        if refused:
            return {'decision': 'block', 'reason': f'block: {refused}'}
        try:
            action = command_action(command, data.get('cwd'))
        except Exception as err:
            return {'decision': 'block', 'reason': f'block: cannot inspect GitHub action ({err})'}
        if (
            action in {Action.APPROVE, Action.MERGE, Action.SUBMIT}
            and os.environ.get('ARIZUKO_GH_WRITE') != '1'
        ):
            label = {
                Action.APPROVE: 'approving review',
                Action.MERGE: 'PR merge',
                Action.SUBMIT: 'review submit',
            }[action]
            return ask_output(data, label, command)
        if decided:
            return ask_output(data, f'settings-rule ({decided[1]})', command)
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
    size = os.stat(path).st_size
    if size > RULES_MAX_BYTES:
        return size, None
    with open(path, 'rb') as fh:
        return size, fh.read(RULES_MAX_BYTES)


def load_repo_rules(data: dict, cache_file: str) -> str | None:
    try:
        dirs = work_dirs(data)
        if not dirs:
            return None
        # Codex sends each command's own directory as cwd, not the launch directory.
        if data.get('harness') is None and not has_seen(cache_file, 'start'):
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
    event = hook_event(data) if isinstance(data, dict) else ''
    if event in ('PermissionRequest', 'PostToolUse'):
        if event == 'PermissionRequest':
            result = answer_request(data)
        else:
            result = add_grant(data) or format_markdown(data)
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

    cache_file = session_state('extnudge', data.get('session_id')) or os.devnull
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


def run() -> int:
    """Exit status of the hook: an internal error exits 1 with a stderr line, which
    Claude Code reads as a non-blocking error and the agy adapter turns into a deny."""
    try:
        main()
    except Exception as err:
        print(f'pretool_nudge: internal error: {err!r}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(run())
