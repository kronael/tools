#!/usr/bin/env python3
"""Lint SKILL.md: frontmatter YAML (autofix) plus wisdom-skill body rules, and
scan every .md under the paths given for leaked home paths and secrets.

Body rules are sourced verbatim from the `wisdom` skill (the skill-authoring
spec). Each rule names itself and points back at wisdom so a failure teaches.
Errors block (exit 2); warnings only print (length and disambiguation are
fuzzy — a false hard-fail trains `--no-verify`).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from fnmatch import fnmatch
from pathlib import Path

import yaml

BOUNDARY = re.compile(r'^---\s*$', re.MULTILINE)
FIX_FIELDS = {'description', 'when_to_use'}

REQUIRED_KEYS = ('name', 'description', 'when_to_use')
# Keys Claude Code reads (code.claude.com/docs/en/skills). Anything else is
# ignored locally but rejected by other Agent Skills consumers, so it is an
# error here. Free-form provenance belongs under `metadata`.
KNOWN_KEYS = {
    'name',
    'description',
    'when_to_use',
    'argument-hint',
    'arguments',
    'disable-model-invocation',
    'user-invocable',
    'allowed-tools',
    'disallowed-tools',
    'model',
    'effort',
    'context',
    'agent',
    'background',
    'shell',
    'paths',
    'hooks',
    'metadata',
    'license',
    'compatibility',
}
SHOULD = re.compile(r'\bSHOULD\b')
DEFAULT_MAX_LINES = 200
# Workflow/runbook skills carry procedure and legitimately run long (wisdom
# tiered length). Keyed on the skill's directory name.
LONG_MAX_LINES = 500
LONG_SKILLS = frozenset({'ship'})
# Claude Code lists each skill as "<description> - <when_to_use>" and cuts that
# text at this many characters (its skillListingMaxDescChars default); a
# keyword past the cap never reaches the model.
LISTING_CAP = 1536
# Claude Code preloads SKILL.md and loads a directory's CLAUDE.md and AGENTS.md on its own.
# Every other sibling is cold until a chain of names reaches it.
PRELOADED = frozenset({'SKILL.md', 'CLAUDE.md', 'AGENTS.md'})
# A written `.md` path, whole: `flavors/manim.md` is one token, so it cannot
# stand for a root `manim.md`. The lookbehind keeps `contexts.md` from yielding
# `ts.md`; it admits `/` so a path still starts after `../` or `~/`.
PATH_TOKEN = re.compile(r'(?<![\w.-])[\w-][\w.-]*(?:/[\w.-]+)*\.md')
# "`dispatch` → `plan.md`": a file of another skill, the bundle's one form for it.
POINTER = re.compile(r'`([a-z][\w-]*)`\s+→\s+`([\w./-]+\.md)`')
# § 3 of `solve`, a category of its index, `- **Name** — ` and its wrapped lines,
# and a skill named in it.
INDEX_SECTION = re.compile(r'^## 3\. .*?(?=^## |\Z)', re.MULTILINE | re.DOTALL)
INDEX_ENTRY = re.compile(r'^- \*\*.+?(?=^\S|^\s*$|\Z)', re.MULTILINE | re.DOTALL)
INDEX_NAME = re.compile(r'`([\w-]+)`')
# Not skills to pick: `solve` holds the index, `global` installs as CLAUDE.md.
UNINDEXED = frozenset({'solve', 'global'})
LOCAL_PATH = re.compile(r'/(?:home|Users)/[A-Za-z0-9._-]{2,}')
HISTORICAL_CHANGELOG = Path('CHANGELOG.md').resolve()
HISTORICAL_HOMES = frozenset({'/home/dockbox', '/home/claude'})
SECRET = re.compile(
    r'sk-ant-[\w-]{8,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY'
)
# CLAUDE.md bans org-specific refs too. Nothing here checks them: a pattern
# would have to name the org, which is the ref it exists to keep out.
# A file whose point is a real-looking path (what to strip, where a slug comes
# from) opts out of the path rule with this marker on a line of its own, so
# quoting it in prose documents it without disarming the file. A fenced block
# holding that line still disarms; nothing parses fences. Secrets have no opt-out.
ALLOW_LOCAL_PATH = '<!-- lint: allow skill-local-path -->'


class Severity(Enum):
    ERROR = 'error'
    WARN = 'warn'


@dataclass(frozen=True)
class Finding:
    severity: Severity
    rule: str
    message: str


def run_git_ls_files(root: Path) -> set[Path]:
    absolute = root.absolute()
    ancestors = absolute, *absolute.parents
    top = next((ancestor for ancestor in ancestors if (ancestor / '.git').exists()), None)
    if top is None:
        return set()
    listing = subprocess.run(
        [
            'git',
            '-C',
            str(top),
            'ls-files',
            '-z',
            '--others',
            '--ignored',
            '--exclude-standard',
            '--directory',
        ],
        capture_output=True,
        env={**os.environ, 'LC_ALL': 'C'},
        text=True,
        check=False,
    )
    if listing.returncode == 128 and listing.stderr.startswith('fatal: not a git repository'):
        return set()
    listing.check_returncode()
    ignored: set[Path] = set()
    for entry in listing.stdout.split('\0'):
        path = top / entry.rstrip('/')
        if entry and path.is_relative_to(absolute):
            ignored.add(root / path.relative_to(absolute))
    return ignored


def visible_files(root: Path, pattern: str) -> list[Path]:
    """Files under `root` matching `pattern`, skipping hidden directories and
    what git ignores: they hold state such as `.cache/`, the `.git` store and
    `tmp/` scratch, not source.
    """
    ignored = run_git_ls_files(root)
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        directory = Path(dirpath)
        dirnames[:] = [
            d for d in dirnames if not d.startswith('.') and directory / d not in ignored
        ]
        found.extend(
            directory / name
            for name in filenames
            if fnmatch(name, pattern) and directory / name not in ignored
        )
    return found


def nearest_skill(directory: Path) -> Path | None:
    """The SKILL.md that owns `directory`: the closest one at or above it,
    looking no higher than the repository root.
    """
    for ancestor in directory, *directory.parents:
        if (ancestor / 'SKILL.md').is_file():
            return ancestor / 'SKILL.md'
        if (ancestor / '.git').exists():
            return None
    return None


def skill_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(visible_files(path, 'SKILL.md'))
        elif path.name == 'SKILL.md':
            files.append(path)
        else:
            owner = nearest_skill(path.parent)
            if owner is not None:
                files.append(owner)
    return sorted(set(files))


def leak_docs(paths: list[Path]) -> list[Path]:
    docs: list[Path] = []
    for path in paths:
        if path.is_file() and path.suffix == '.md':
            docs.append(path)
        elif path.is_dir():
            docs.extend(visible_files(path, '*.md'))
    return sorted(set(docs))


def frontmatter(text: str) -> tuple[str, str] | None:
    if not text.startswith('---\n'):
        return None
    match = BOUNDARY.search(text, 4)
    if match is None:
        return None
    return text[4 : match.start()], text[match.end() :].lstrip('\n')


def yaml_error(text: str) -> str | None:
    try:
        yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return str(exc).splitlines()[0]
    return None


def parse_meta(text: str) -> dict | None:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    return data if isinstance(data, dict) else None


def fix_value(key: str, value: str) -> str:
    value = value.strip()
    if not value or value[0] in '[{>|':
        return value
    if key == 'when_to_use':
        try:
            parts = next(csv.reader([value], skipinitialspace=True))
            value = ', '.join(x.strip() for x in parts if x.strip())
        except csv.Error:
            pass
    return json.dumps(value, ensure_ascii=False)


def fix_frontmatter(text: str) -> str:
    lines: list[str] = []
    for raw in text.splitlines():
        key, sep, value = raw.partition(':')
        fixed = f'{key}: {fix_value(key, value)}' if sep and key in FIX_FIELDS else raw
        lines.append(fixed)
    return '\n'.join(lines).rstrip() + '\n'


def check_keys(path: Path, meta: dict | None) -> list[Finding]:
    if meta is None:
        return []
    findings: list[Finding] = []
    missing = [key for key in REQUIRED_KEYS if not str(meta.get(key, '')).strip()]
    if missing:
        findings.append(
            Finding(
                Severity.ERROR,
                'skill-keys',
                f'{path}:1: [skill-keys] missing frontmatter key(s): {", ".join(missing)} '
                '— wisdom: name, description, when_to_use are required',
            )
        )
    unknown = sorted(set(meta) - KNOWN_KEYS)
    if unknown:
        findings.append(
            Finding(
                Severity.ERROR,
                'skill-keys',
                f'{path}:1: [skill-keys] unrecognised frontmatter key(s): {", ".join(unknown)} '
                '— wisdom: NEVER invent a key; provenance goes under `metadata`',
            )
        )
    return findings


def check_name(path: Path, meta: dict | None) -> list[Finding]:
    if meta is None:
        return []
    name = meta.get('name')
    if name is None or name == path.parent.name:
        return []
    return [
        Finding(
            Severity.ERROR,
            'skill-name',
            f'{path}:1: [skill-name] name {name!r} does not match directory '
            f'{path.parent.name!r} — wisdom: the directory name IS the skill name',
        )
    ]


def check_notfor(path: Path, meta: dict | None) -> list[Finding]:
    if meta is None:
        return []
    if 'NOT for' in str(meta.get('description', '')):
        return []
    return [
        Finding(
            Severity.WARN,
            'skill-notfor',
            f'{path}:1: [skill-notfor] description has no "NOT for <case> (use <skill>)" '
            'clause — wisdom: ALWAYS add it to disambiguate neighbors (warn)',
        )
    ]


def listing_text(meta: dict) -> str:
    description = str(meta.get('description', '') or '')
    when = meta.get('when_to_use', '') or ''
    if isinstance(when, list):
        when = ', '.join(str(item) for item in when)
    return f'{description} - {when}' if when else description


def check_budget(path: Path, meta: dict | None) -> list[Finding]:
    if meta is None:
        return []
    length = len(listing_text(meta))
    if length <= LISTING_CAP:
        return []
    return [
        Finding(
            Severity.WARN,
            'skill-budget',
            f'{path}:1: [skill-budget] description + when_to_use is {length} chars '
            f'(> {LISTING_CAP}) — wisdom: the listing cuts the rest, keywords past the cap '
            'never route (warn)',
        )
    ]


def check_should(path: Path, body: str, body_line0: int) -> list[Finding]:
    findings: list[Finding] = []
    for offset, line in enumerate(body.splitlines()):
        if SHOULD.search(line):
            findings.append(
                Finding(
                    Severity.ERROR,
                    'skill-should',
                    f'{path}:{body_line0 + offset}: [skill-should] body uses the directive '
                    'SHOULD — wisdom: NEVER use SHOULD (too soft); ALWAYS/NEVER only',
                )
            )
    return findings


def check_length(path: Path, body: str) -> list[Finding]:
    lines = len(body.splitlines())
    cap = LONG_MAX_LINES if path.parent.name in LONG_SKILLS else DEFAULT_MAX_LINES
    if lines <= cap:
        return []
    return [
        Finding(
            Severity.WARN,
            'skill-length',
            f'{path}: [skill-length] body is {lines} lines (> {cap}) '
            '— wisdom: ALWAYS keep under 200 lines; push overflow to sibling files (warn)',
        )
    ]


def check_router(path: Path) -> list[Finding]:
    enclosing = nearest_skill(path.parent.parent)
    if enclosing is None:
        return []
    return [
        Finding(
            Severity.WARN,
            'skill-router',
            f'{path}: [skill-router] nested under {enclosing} — wisdom: '
            'NEVER name a data file SKILL.md (it preloads); rename it (warn)',
        )
    ]


def sibling_docs(root: Path) -> set[str]:
    return {
        p.relative_to(root).as_posix()
        for p in visible_files(root, '*.md')
        if p.name not in PRELOADED
    }


def suffixes(rel: str) -> list[str]:
    parts = Path(rel).parts
    return ['/'.join(parts[i:]) for i in range(len(parts))]


def name_forms(docs: set[str]) -> dict[str, set[str]]:
    """Forms that name each doc: its path from the skill root, plus every
    shorter path suffix no other doc under the skill shares. A bare basename
    therefore counts only while it is unique; a doc whose every suffix is
    shared is named by its full path alone.
    """
    counts = Counter(form for rel in docs for form in suffixes(rel))
    return {rel: {rel, *(form for form in suffixes(rel) if counts[form] == 1)} for rel in docs}


def check_reachable(path: Path) -> list[Finding]:
    root = path.parent
    pending = sibling_docs(root)
    forms = name_forms(pending)
    frontier = [path]
    while frontier and pending:
        tokens = set(PATH_TOKEN.findall(frontier.pop().read_text()))
        for rel in sorted(pending):
            if forms[rel] & tokens:
                pending.discard(rel)
                frontier.append(root / rel)
    return [
        Finding(
            Severity.ERROR,
            'skill-orphan',
            f'{root / rel}: [skill-orphan] no chain of names from SKILL.md reaches it '
            '— wisdom: only SKILL.md preloads, so an unnamed sibling is dead weight; '
            'add a dispatch row (a path, when another file shares the basename) or '
            'delete the file',
        )
        for rel in sorted(pending)
    ]


def check_pointers(path: Path) -> list[Finding]:
    """A renamed skill or file leaves its pointers behind, and the reader finds
    nothing there. The skill stands beside this one or, for a skill outside the
    bundle such as `kronael/sync`, in the bundle's `skills/` above it. The
    search ends at the repository root: a worktree can sit inside another
    checkout.
    """
    above = list(path.absolute().parents)[1:]
    homes = [above[0]]
    for ancestor in above:
        homes.append(ancestor / 'skills')
        if (ancestor / '.git').exists():
            break
    findings: list[Finding] = []
    for doc in sorted([path, *(path.parent / rel for rel in sibling_docs(path.parent))]):
        for name, target in POINTER.findall(doc.read_text()):
            root = next((h / name for h in homes if (h / name / 'SKILL.md').is_file()), None)
            if root is None:
                problem = f'no skill `{name}`'
            elif not any(target in forms for forms in name_forms(sibling_docs(root)).values()):
                problem = f'`{name}` holds no `{target}`'
            else:
                continue
            findings.append(
                Finding(
                    Severity.ERROR,
                    'skill-pointer',
                    f'{doc}: [skill-pointer] `{name}` → `{target}`: {problem} — name the '
                    'file that holds the rule now, or drop the pointer',
                )
            )
    return findings


def check_index(path: Path, body: str) -> list[Finding]:
    if path.absolute().parent.name != 'solve':
        return []
    section = ''.join(INDEX_SECTION.findall(body))
    names = Counter(
        name for entry in INDEX_ENTRY.findall(section) for name in INDEX_NAME.findall(entry)
    )
    root = path.absolute().parents[1]
    skills = {
        skill.parent.name
        for skill in visible_files(root, 'SKILL.md')
        if skill.parent.parent == root
    } - UNINDEXED
    wrong = {
        'names no skill': names.keys() - skills - UNINDEXED,
        'is not a skill to pick': names.keys() & UNINDEXED,
        'is not in the index': skills - names.keys(),
        'is in the index twice': {name for name, count in names.items() if count > 1},
    }
    return [
        Finding(
            Severity.ERROR,
            'solve-index',
            f'{path}: [solve-index] `{name}` {problem} — the index holds every skill of '
            'the bundle once, in one category',
        )
        for problem, found in wrong.items()
        for name in sorted(found)
    ]


def check_leaks(doc: Path) -> list[Finding]:
    text = doc.read_text()
    is_historical = doc.resolve() == HISTORICAL_CHANGELOG
    rules = [('skill-secret', SECRET, 'a credential shape')]
    if ALLOW_LOCAL_PATH not in text.splitlines():
        rules.append(
            (
                'skill-local-path',
                LOCAL_PATH,
                (
                    'an absolute home path (an illustrative one takes a one-character '
                    f'account, or the file opts out with {ALLOW_LOCAL_PATH} on a line of its own)'
                ),
            )
        )
    findings: list[Finding] = []
    for offset, line in enumerate(text.splitlines(), start=1):
        for rule, pattern, why in rules:
            matches = list(pattern.finditer(line))
            if rule == 'skill-local-path' and is_historical:
                matches = [match for match in matches if match.group() not in HISTORICAL_HOMES]
            if matches:
                findings.append(
                    Finding(
                        Severity.ERROR,
                        rule,
                        f'{doc}:{offset}: [{rule}] {why} — CLAUDE.md: NEVER ship local '
                        'paths or secrets; they belong in ~/.claude/LOCAL.md',
                    )
                )
    return findings


def check_body(path: Path, text: str, meta: dict | None, body: str) -> list[Finding]:
    body_line0 = text.count('\n', 0, text.rindex(body)) + 1 if body else 1
    return [
        *check_keys(path, meta),
        *check_name(path, meta),
        *check_notfor(path, meta),
        *check_budget(path, meta),
        *check_should(path, body, body_line0),
        *check_length(path, body),
        *check_router(path),
        *check_reachable(path),
        *check_pointers(path),
        *check_index(path, body),
    ]


def process(path: Path, write: bool) -> int:
    text = path.read_text()
    split = frontmatter(text)
    if split is None:
        print(f'{path}: missing frontmatter', file=sys.stderr)
        return 2

    meta, body = split
    status = 0
    error = yaml_error(meta)
    if error is not None and write:
        fixed = fix_frontmatter(meta)
        if yaml_error(fixed) is not None:
            print(f'{path}: still invalid after fix: {error}', file=sys.stderr)
            return 2
        text = f'---\n{fixed}---\n\n{body}'
        path.write_text(text)
        print(f'fixed: {path}')
        meta = fixed
        status = 1
    elif error is not None:
        print(f'needs fix: {path} ({error})')
        status = 1

    for finding in check_body(path, text, parse_meta(meta), body):
        print(finding.message, file=sys.stderr)
        if finding.severity is Severity.ERROR:
            status = max(status, 2)
    return status


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('paths', nargs='+', type=Path)
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--fail-on-write', action='store_true')
    args = parser.parse_args()
    missing = [path for path in args.paths if not path.exists()]
    if missing:
        parser.error(f'no such file or directory: {", ".join(map(str, missing))}')

    status = 0
    for path in skill_files(args.paths):
        result = process(path, args.write)
        if result == 1 and args.write and not args.fail_on_write:
            result = 0
        status = max(status, result)
    for doc in leak_docs(args.paths):
        for finding in check_leaks(doc):
            print(finding.message, file=sys.stderr)
            status = max(status, 2)
    return status


if __name__ == '__main__':
    raise SystemExit(main())
