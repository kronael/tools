from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import time
from fnmatch import fnmatchcase
from pathlib import Path

import pytest
from codex_hook import normalize
from pretool_nudge import extract_path
from pretool_nudge import format_markdown
from pretool_nudge import load_repo_rules
from pretool_nudge import main
from pretool_nudge import process
from pretool_nudge import read_rules
from pretool_nudge import skill_for
from pretool_nudge import work_dirs
from test_gh_text_lint import GOOD_COMMENT
from test_gh_text_lint import SUBMITS

HOOKS_DIR = Path.cwd()
LONG_LINE = '# Title\n\n' + 'word ' * 40 + '\n'


def rule_matches(command: str, pattern: str) -> bool:
    """Claude Code rule matching: `*` is the only wildcard, and a trailing ` *`
    also matches the bare command."""
    rule = pattern.replace('[', '[[]')
    if fnmatchcase(f'Bash({command})', rule):
        return True
    return rule.endswith(' *)') and fnmatchcase(f'Bash({command})', rule[:-3] + ')')


def test_recommended_permissions_ask_before_every_publish() -> None:
    permissions = json.loads((HOOKS_DIR.parent / 'settings-recommended.json').read_text())[
        'permissions'
    ]
    for command in (
        'git push origin master',
        'git push origin HEAD:refs/heads/main',
        'git push origin HEAD:main',
        'git push origin HEAD:master',
        'rip -g HEAD:refs/heads/master',
        'rig push -g HEAD:refs/heads/main',
        'gh pr merge 1 --merge',
        'gh pr review --approve',
        'gh pr review 1 --approve',
        'gh release create v1',
        'gh repo create x',
        'git pull origin',
        'rsync src dst',
    ):
        assert any(rule_matches(command, rule) for rule in permissions['ask']), command
        assert not any(rule_matches(command, rule) for rule in permissions['deny']), command
    for command in (
        'rip -g HEAD:refs/heads/20261201_domain_fix',
        'git push origin HEAD:refs/heads/20261201_maintenance',
        'rig fetch origin',
        'rig pull origin',
        'gh pr review 1 --comment',
    ):
        assert not any(rule_matches(command, rule) for rule in permissions['ask']), command
    for command in ('rip -g HEAD:refs/heads/20261201_x', 'git push origin HEAD:refs/heads/x'):
        assert any(rule_matches(command, rule) for rule in permissions['allow']), command
    assert any(rule_matches('rsync -a --delete src dst', rule) for rule in permissions['deny'])


def test_recommended_permissions_have_no_redundant_rule() -> None:
    permissions = json.loads((HOOKS_DIR.parent / 'settings-recommended.json').read_text())[
        'permissions'
    ]
    rules = [rule for kind in ('allow', 'ask', 'deny') for rule in permissions[kind]]
    assert len(rules) == len(set(rules))
    for kind in ('allow', 'ask', 'deny'):
        for rule in permissions[kind]:
            others = [other for other in permissions[kind] if other != rule]
            body = rule[rule.index('(') + 1 : -1]
            assert not any(rule_matches(body, other) for other in others), rule


SKILL_CASES = [
    ('foo.go', '/go'),
    ('foo.rs', '/rs'),
    ('foo.py', '/py'),
    ('foo.ts', '/ts'),
    ('foo.tsx', '/tsx'),
    ('foo.sql', '/sql'),
    ('foo.sh', '/sh'),
    ('foo.bash', '/sh'),
    ('foo.zsh', '/sh'),
    ('foo.html', '/htmx'),
    ('foo.htm', '/htmx'),
    ('tmpl.jinja', '/htmx'),
    ('tmpl.j2', '/htmx'),
    ('live.heex', '/htmx'),
    ('Makefile', '/mk'),
    ('GnuMakefile', '/mk'),
    ('build.mk', '/mk'),
    ('build.make', '/mk'),
    ('MAKEFILE', '/mk'),
    ('Dockerfile', '/ops'),
    ('Dockerfile.dev', '/ops'),
    ('Dockerfile.prod', '/ops'),
    ('docker-compose.yml', '/ops'),
    ('docker-compose.yaml', '/ops'),
    ('compose.yml', '/ops'),
    ('compose.yaml', '/ops'),
    ('/repo/.github/workflows/ci.yml', '/ops'),
    ('.github/workflows/ci.yml', '/ops'),
    ('/srv/ansible/playbook.yml', '/ops'),
    ('vault.ansible.yml', '/ops'),
    ('app.service', '/ops'),
    ('cron.timer', '/ops'),
    ('proxy.socket', '/ops'),
    ('SKILL.md', '/wisdom'),
    ('/repo/CLAUDE.md', '/wisdom'),
    ('AGENTS.md', '/wisdom'),
    ('/repo/skills/py/refine.md', '/wisdom'),
    ('skills/software/notes.md', '/wisdom'),
    ('/repo/skills/tool.py', '/py'),
    ('/repo/myskills/notes.md', None),
    ('/repo/docs/skills.md', None),
    ('/repo/app/pyproject.toml', '/py'),
    ('foo.xyz', None),
    ('foo', None),
    ('README', None),
    ('', None),
]

PATH_CASES = [
    ({'tool_input': {'file_path': '/x.py'}}, '/x.py'),
    ({'tool_input': {'notebook_path': '/n.ipynb'}}, '/n.ipynb'),
    ({'tool_input': {'file_path': '/x.py', 'notebook_path': '/n.ipynb'}}, '/x.py'),
    ({'tool_input': None}, ''),
    ({'tool_input': 'not-a-dict'}, ''),
    ({'tool_input': {}}, ''),
    ({'tool_input': {'file_path': None}}, ''),
    (
        {
            'tool_name': 'apply_patch',
            'tool_input': {
                'patch': '*** Begin Patch\n*** Update File: src/app.py\n@@\n',
            },
        },
        'src/app.py',
    ),
    (
        {
            'tool_name': 'apply_patch',
            'tool_input': {
                'patch': '*** Begin Patch\n*** Add File: Dockerfile\n+FROM scratch\n',
            },
        },
        'Dockerfile',
    ),
    ({'tool_name': 'apply_patch', 'tool_input': {'patch': 'not a patch'}}, ''),
    ({}, ''),
    (None, ''),
    ('not-a-dict', ''),
]

PROCESS_CASES = [
    ({'tool_name': 'Read', 'tool_input': {'file_path': '/x.py'}}, '/py'),
    ({'tool_name': 'Edit', 'tool_input': {'file_path': '/x.go'}}, '/go'),
    ({'tool_name': 'Write', 'tool_input': {'file_path': '/x.rs'}}, '/rs'),
    ({'tool_name': 'MultiEdit', 'tool_input': {'file_path': '/x.tsx'}}, '/tsx'),
    ({'tool_name': 'NotebookEdit', 'tool_input': {'notebook_path': '/n.py'}}, '/py'),
    (
        {
            'tool_name': 'apply_patch',
            'tool_input': {'patch': '*** Begin Patch\n*** Update File: /x.py\n'},
        },
        '/py',
    ),
    ({'tool_name': 'Bash', 'tool_input': {'file_path': '/x.py'}}, None),
    ({'tool_name': 'Read'}, None),
    ({'tool_name': 'Read', 'tool_input': {'file_path': '/x.xyz'}}, None),
    ({'tool_name': None, 'tool_input': {'file_path': '/x.py'}}, None),
    ({}, None),
    ([], None),
    (None, None),
]

BLOCK_CASES = [
    'git reset --hard',
    'git add -A',
    'git add --all',
    'git commit --amend',
    'git commit -m fix --no-verify',
    'git commit -m "fix\n\nCo-Authored-By: A <a@b.c>"',
    'git merge --squash feature',
    'git rebase -i HEAD~3',
    'git checkout -b feature',
    'git switch -c feature',
    'git worktree add /repo/.wt origin/master',
    'cd /repo && git remote set-url origin https://github.com/owner/repo',
    'git -C /repo remote add fork "https://github.com/owner/repo.git"',
    'git config remote.origin.pushurl https://github.com/owner/repo.git',
    'killall node',
    'rm -rf tmp/build',
    'rm -fr tmp/build',
]

NONBLOCK_CASES = [
    'git push',
    'gh release create v1.0.0 --notes x',
    'git commit -m "normal message"',
    'git merge origin/master',
    'git rebase origin/master',
    'git checkout master',
    'git checkout -- file.py',
    'git worktree add --detach /repo/.wt origin/master',
    'git remote set-url origin git@github.com:owner/repo.git',
    'git config --get remote.origin.url && curl https://example.test',
    'git status',
]


@pytest.mark.parametrize(
    ('path', 'skill'), SKILL_CASES, ids=[c[0] or '<empty>' for c in SKILL_CASES]
)
def test_skill_for(path: str, skill: str | None) -> None:
    assert skill_for(path) == skill


@pytest.mark.parametrize(('payload', 'path'), PATH_CASES)
def test_extract_path(payload: object, path: str) -> None:
    assert extract_path(payload) == path


@pytest.mark.parametrize(('payload', 'expected_skill'), PROCESS_CASES)
def test_process(payload: object, expected_skill: str | None) -> None:
    result = process(payload)
    if expected_skill is None:
        assert result is None
    else:
        assert result is not None
        assert result['hookSpecificOutput']['hookEventName'] == 'PreToolUse'
        context = result['hookSpecificOutput']['additionalContext']
        assert f'follow {expected_skill} conventions.' in context


@pytest.mark.parametrize(('path', 'skill'), SKILL_CASES)
def test_process_names_code_md_for_code_skills(path: str, skill: str | None) -> None:
    result = process({'tool_name': 'Edit', 'tool_input': {'file_path': path}})
    if skill is None:
        assert result is None
        return
    context = result['hookSpecificOutput']['additionalContext']
    named = 'software/code.md' in context
    assert named == (skill not in ('/ops', '/wisdom'))


@pytest.mark.parametrize('command', BLOCK_CASES)
def test_process_blocks_unsafe_commands(command: str) -> None:
    result = process({'tool_name': 'Bash', 'tool_input': {'command': command}})
    assert result is not None
    assert result['decision'] == 'block'
    assert 'unsafe command blocked' in result['reason']


@pytest.mark.parametrize('command', NONBLOCK_CASES)
def test_process_allows_safe_commands(command: str) -> None:
    assert process({'tool_name': 'Bash', 'tool_input': {'command': command}}) is None


@pytest.mark.xfail(
    reason='PRETOOL-HTTPS-REMOTE-GUARD-READS-RAW-TEXT: a quoted key or path hides the write',
    strict=True,
)
@pytest.mark.parametrize(
    'command',
    [
        'git config "remote.origin.url" https://github.com/owner/repo.git',
        'git -C "repo with spaces" remote add origin https://github.com/owner/repo.git',
    ],
)
def test_process_blocks_a_quoted_https_remote_write(command: str) -> None:
    result = process({'tool_name': 'Bash', 'tool_input': {'command': command}})
    assert result is not None
    assert result['decision'] == 'block'


@pytest.mark.xfail(
    reason='PRETOOL-HTTPS-REMOTE-GUARD-READS-RAW-TEXT: a removal or a read is blocked as a write',
    strict=True,
)
@pytest.mark.parametrize(
    'command',
    [
        'git remote set-url --delete origin https://github.com/owner/repo.git',
        'git config --get remote.origin.url https://github.com/owner/repo.git',
    ],
)
def test_process_allows_an_https_remote_removal_or_read(command: str) -> None:
    assert process({'tool_name': 'Bash', 'tool_input': {'command': command}}) is None


ROBOT = '\U0001f916'
GOOD_PR = (
    f'{ROBOT} **TL;DR:** Deploys the collector through the service list.\n\n'
    '| Feature | Source | Tests | Docs |\n|---|---|---|---|\n| collector | +12 -30 | +8 | +2 |\n'
)


def test_process_refuses_a_pr_body_that_fails_the_github_text_lint(tmp_path) -> None:
    (tmp_path / 'body.md').write_text(
        f'## Summary\n\nStuff.\n\n{ROBOT} Generated with [Claude Code](https://claude.com/claude-code)\n',
        encoding='utf-8',
    )
    payload = {
        'tool_name': 'Bash',
        'tool_input': {'command': 'gh pr create --title "fix: X" --body-file body.md'},
        'cwd': str(tmp_path),
    }
    result = process(payload)
    assert result is not None
    assert result['decision'] == 'block'
    assert 'banned attribution' in result['reason']
    assert 'pr-draft' in result['reason']


def test_process_allows_a_pr_body_that_passes_the_github_text_lint(tmp_path) -> None:
    (tmp_path / 'body.md').write_text(GOOD_PR, encoding='utf-8')
    payload = {
        'tool_name': 'Bash',
        'tool_input': {'command': 'gh pr create --title "fix: X" --body-file body.md'},
        'cwd': str(tmp_path),
    }
    assert process(payload) is None


@pytest.fixture
def review_tree(tmp_path):
    (tmp_path / 'tmp').mkdir()
    body = json.dumps(
        {
            'commit_id': 'abc',
            'event': 'COMMENT',
            'comments': [{'path': 'a.py', 'line': 1, 'body': GOOD_COMMENT}],
        }
    )
    (tmp_path / 'tmp' / 'submit.json').write_text(body, encoding='utf-8')
    return tmp_path


@pytest.mark.parametrize('command', SUBMITS)
def test_process_asks_before_a_review_submit(command: str, review_tree) -> None:
    result = process(
        {'tool_name': 'Bash', 'tool_input': {'command': command}, 'cwd': str(review_tree)}
    )
    assert result is not None
    output = result['hookSpecificOutput']
    assert output['permissionDecision'] == 'ask'
    assert output['permissionDecisionReason'] == 'Approve this review submit command.'


@pytest.mark.parametrize('command', SUBMITS)
def test_process_denies_a_review_submit_on_codex(command: str, review_tree) -> None:
    result = process(
        {
            'tool_name': 'Bash',
            'tool_input': {'command': command},
            'cwd': str(review_tree),
            'harness': 'codex',
        }
    )
    assert result is not None
    output = result['hookSpecificOutput']
    assert output['permissionDecision'] == 'deny'
    assert 'this review submit is blocked' in output['permissionDecisionReason']
    assert command in output['permissionDecisionReason']


def test_process_lints_a_review_submit_body_before_asking(review_tree) -> None:
    result = process(
        {
            'tool_name': 'Bash',
            'tool_input': {'command': 'gh pr review 176 --comment --body "Looks good"'},
            'cwd': str(review_tree),
        }
    )
    assert result is not None
    assert result['decision'] == 'block'


@pytest.mark.parametrize(
    'command',
    [
        'codex exec resume --last',
        'codex exec resume --last --ephemeral',
        'codex resume --last',
        'codex e resume --last',
        'codex -C /repo -c model="example" exec resume --last',
        'true; codex exec resume --last',
        'true\ncodex exec resume --last',
        'env MODE=worker codex exec resume --last',
        'command /usr/bin/codex exec resume --last',
        'codex exec --color never resume --last --ephemeral',
        'env -i /usr/bin/codex exec resume --last --ephemeral',
        'env -u MODE codex exec resume --last',
        'command -p /usr/bin/codex exec resume --last --ephemeral',
        'codex exec resume --last -- --help',
        "printf ';'; codex exec resume --last",
        'codex \\\n exec resume --last',
    ],
)
def test_process_blocks_recursive_codex_inside_codex(command: str) -> None:
    payload = {'tool_name': 'exec_command', 'tool_input': {'cmd': command}}
    result = process(normalize(payload, 'PreToolUse'))
    assert result is not None
    assert result['decision'] == 'block'
    assert 'recursive codex' in result['reason']
    assert process(payload) is None


@pytest.mark.parametrize(
    'command',
    [
        'codex login status',
        'codex --version',
        'codex exec --help',
        'codex exec resume --help',
        'codex resume --help',
        'codex exec --ephemeral --dangerously-bypass-approvals-and-sandbox '
        '-m gpt-6.2-sol -c model_reasoning_effort="xhigh" '
        '"Start by invoking the solve skill on this request."',
        'codex exec --ephemeral --dangerously-bypass-approvals-and-sandbox '
        '-m gpt-6.2-sol -c model_reasoning_effort="high" task',
        'codex exec --ephemeral --dangerously-bypass-approvals-and-sandbox '
        '-m gpt-6.1-terra -c model_reasoning_effort="high" task',
        'codex exec --ephemeral --dangerously-bypass-approvals-and-sandbox '
        '-m gpt-6-luna -c model_reasoning_effort="high" task',
        'codex exec --ephemeral "Explain codex exec resume --last"',
        "printf '%s\\n' 'codex exec resume --last'",
        'echo codex exec resume --last',
        'codex -C resume exec --ephemeral task',
        "printf '%s\\n' ';' 'codex' 'exec' 'resume' '--last'",
        "cat <<'EOF'\ncodex exec resume --last\nEOF",
    ],
)
def test_process_allows_isolated_codex_and_status(command: str) -> None:
    payload = {'tool_name': 'exec_command', 'tool_input': {'cmd': command}}
    assert process(normalize(payload, 'PreToolUse')) is None


@pytest.mark.parametrize(
    'command',
    [
        'rm -r build',
        'rm -R build',
        'rm --recursive build',
        'sudo rm -r /srv/x',
        'echo done && rm -r tmp',
    ],
)
def test_process_blocks_recursive_removal_without_force(command: str) -> None:
    """Recursive removal deletes a tree with or without -f, so -r alone blocks."""
    result = process({'tool_name': 'Bash', 'tool_input': {'command': command}})
    assert result is not None, command
    assert result['decision'] == 'block'


@pytest.mark.parametrize(
    'command', ['rm -f stale.log', 'rm -i x', 'grep -r pat .', 'charm --version']
)
def test_process_allows_nonrecursive_and_lookalikes(command: str) -> None:
    assert process({'tool_name': 'Bash', 'tool_input': {'command': command}}) is None


@pytest.mark.parametrize(
    'command',
    [
        "cat > CLAUDE.md <<'EOF'\n# Rules\nEOF",
        "sed -i 's/a/b/' /repo/skills/py/refine.md",
        'git update-index --add --cacheinfo 100644,0123abc,AGENTS.md',
        'git show HEAD:CLAUDE.md',
    ],
)
def test_process_nudges_a_command_that_names_an_instruction_file(command: str) -> None:
    result = process({'tool_name': 'Bash', 'tool_input': {'command': command}})
    assert 'follow /wisdom conventions' in result['hookSpecificOutput']['additionalContext']


@pytest.mark.parametrize('command', ['cat README.md', 'ls skills', 'grep -r CLAUDE docs/guide.md'])
def test_process_is_silent_on_a_command_without_an_instruction_file(command: str) -> None:
    assert process({'tool_name': 'Bash', 'tool_input': {'command': command}}) is None


def test_main_nudges_a_command_once_per_session(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path))
    payload = json.dumps(
        {
            'tool_name': 'Bash',
            'session_id': 'same-session',
            'tool_input': {'command': 'tee -a CLAUDE.md'},
        }
    )
    monkeypatch.setattr('sys.stdin', io.StringIO(payload))
    main()
    assert '/wisdom' in capsys.readouterr().out
    monkeypatch.setattr('sys.stdin', io.StringIO(payload))
    main()
    assert capsys.readouterr().out == ''


def test_main_blocks_every_time_not_only_once(tmp_path, monkeypatch, capsys) -> None:
    """A block is a ban, not a nudge: the dedup cache must never swallow it.

    A Bash call carries no file path, so every one shares a single dedup key.
    Routing blocks through that cache disarmed the ban after the first hit.
    """
    monkeypatch.setenv('HOME', str(tmp_path))
    payload = json.dumps(
        {
            'tool_name': 'Bash',
            'session_id': 'same-session',
            'tool_input': {'command': 'rm -r build'},
        }
    )
    for attempt in range(3):
        monkeypatch.setattr('sys.stdin', io.StringIO(payload))
        main()
        assert '"block"' in capsys.readouterr().out, f'attempt {attempt + 1} not blocked'


def opted_in_repo(root: Path, rumdl_script: str = 'printf "wrapped\\n" > "$3"\n') -> Path:
    """A repository root with `.rumdl.toml` and a pinned fake rumdl; `$3` is the
    file `rumdl fmt -- <file>` names."""
    (root / '.git').mkdir()
    (root / '.rumdl.toml').write_text('[MD013]\nline-length = 100\nreflow = true\n')
    binary = root / 'node_modules' / '.bin' / 'rumdl'
    binary.parent.mkdir(parents=True)
    binary.write_text('#!/bin/sh\n' + rumdl_script)
    binary.chmod(0o755)
    doc = root / 'docs' / 'a.md'
    doc.parent.mkdir()
    doc.write_text(LONG_LINE)
    return doc


def post_tool_payload(path: Path, tool_name: str = 'Write') -> dict:
    return {
        'hook_event_name': 'PostToolUse',
        'tool_name': tool_name,
        'tool_input': {'file_path': str(path)},
    }


def test_format_markdown_runs_the_pin_from_the_root_and_stays_silent(tmp_path) -> None:
    doc = opted_in_repo(tmp_path, 'printf "%s|%s\\n" "$PWD" "$*" > "$3"\n')
    assert format_markdown(post_tool_payload(doc, 'Edit')) is None
    assert doc.read_text() == f'{os.path.realpath(tmp_path)}|fmt -- docs/a.md\n'


@pytest.mark.skipif(shutil.which('rumdl') is None, reason='rumdl is not on PATH')
def test_format_markdown_wraps_a_long_line_with_the_real_rumdl(tmp_path) -> None:
    doc = opted_in_repo(tmp_path)
    (tmp_path / 'node_modules' / '.bin' / 'rumdl').unlink()
    assert format_markdown(post_tool_payload(doc)) is None
    text = doc.read_text()
    assert text.startswith('# Title\n\n')
    assert max(len(line) for line in text.splitlines()) <= 100


@pytest.mark.parametrize(
    'case', ['python file', 'read tool', 'no config', 'no repository', 'nested clone']
)
def test_format_markdown_leaves_a_file_alone_unless_its_repo_opted_in(tmp_path, case) -> None:
    doc = opted_in_repo(tmp_path)
    payload = post_tool_payload(doc)
    if case == 'python file':
        doc = doc.with_suffix('.py')
        doc.write_text(LONG_LINE)
        payload = post_tool_payload(doc)
    elif case == 'read tool':
        payload = post_tool_payload(doc, 'Read')
    elif case == 'no config':
        (tmp_path / '.rumdl.toml').unlink()
    elif case == 'no repository':
        (tmp_path / '.git').rmdir()
    elif case == 'nested clone':
        clone = tmp_path / 'vendor' / 'clone'
        (clone / '.git').mkdir(parents=True)
        doc = clone / 'README.md'
        doc.write_text(LONG_LINE)
        payload = post_tool_payload(doc)
    assert format_markdown(payload) is None
    assert doc.read_text() == LONG_LINE


def test_format_markdown_reports_a_failed_rumdl_in_one_line(tmp_path) -> None:
    doc = opted_in_repo(tmp_path, 'echo "Config error: bad .rumdl.toml" >&2\nexit 2\n')
    result = format_markdown(post_tool_payload(doc))
    assert result == {
        'hookSpecificOutput': {
            'hookEventName': 'PostToolUse',
            'additionalContext': 'rumdl exited 2 on docs/a.md: Config error: bad .rumdl.toml',
        },
    }
    assert doc.read_text() == LONG_LINE


def test_format_markdown_puts_the_written_bytes_back_after_a_timeout(tmp_path, monkeypatch) -> None:
    doc = opted_in_repo(tmp_path, 'printf "half" > "$3"\nsleep 5\n')
    monkeypatch.setattr('pretool_nudge.RUMDL_TIMEOUT_S', 1.0)
    result = format_markdown(post_tool_payload(doc))
    assert result is not None
    assert result['hookSpecificOutput']['additionalContext'].startswith(
        'rumdl failed on docs/a.md:'
    )
    assert doc.read_text() == LONG_LINE


def test_format_markdown_names_a_missing_rumdl(tmp_path, monkeypatch) -> None:
    doc = opted_in_repo(tmp_path)
    (tmp_path / 'node_modules' / '.bin' / 'rumdl').unlink()
    monkeypatch.setenv('PATH', str(tmp_path / 'empty-path'))
    result = format_markdown(post_tool_payload(doc))
    assert result == {
        'hookSpecificOutput': {
            'hookEventName': 'PostToolUse',
            'additionalContext': 'rumdl is not installed; docs/a.md was not reflowed.',
        },
    }
    assert doc.read_text() == LONG_LINE


def test_main_routes_post_tool_use_to_the_formatter_only(tmp_path, monkeypatch, capsys) -> None:
    doc = opted_in_repo(tmp_path)
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(post_tool_payload(doc))))
    main()
    assert capsys.readouterr().out == ''
    assert doc.read_text() == 'wrapped\n'

    script = tmp_path / 'x.py'
    script.write_text('pass\n')
    for event, nudged in (('PostToolUse', False), ('PreToolUse', True)):
        payload = {**post_tool_payload(script), 'hook_event_name': event}
        monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(payload)))
        main()
        assert ('follow /py conventions' in capsys.readouterr().out) is nudged, event


def run_post_tool_nudge(tmp_path: Path, doc: Path) -> subprocess.CompletedProcess[str]:
    """The bash entry resolves ~/.claude/hooks, so a fake home links there."""
    home = tmp_path / 'home'
    (home / '.claude').mkdir(parents=True)
    (home / '.claude' / 'hooks').symlink_to(HOOKS_DIR)
    return subprocess.run(
        ['bash', str(HOOKS_DIR / 'post_tool_nudge.sh')],
        input=json.dumps(post_tool_payload(doc)),
        capture_output=True,
        text=True,
        cwd=doc.parent,
        env={'HOME': str(home), 'PATH': '/usr/bin:/bin'},
        check=False,
    )


def test_post_tool_nudge_feeds_a_markdown_write_through_the_installed_hook(tmp_path) -> None:
    repo = tmp_path / 'repo'
    repo.mkdir()
    doc = opted_in_repo(repo)
    run = run_post_tool_nudge(tmp_path, doc)
    assert (run.returncode, run.stdout, run.stderr) == (0, '', '')
    assert doc.read_text() == 'wrapped\n'


def test_post_tool_nudge_prints_a_note_as_its_only_output(tmp_path) -> None:
    repo = tmp_path / 'repo'
    repo.mkdir()
    doc = opted_in_repo(repo, 'echo "Config error: bad .rumdl.toml" >&2\nexit 2\n')
    run = run_post_tool_nudge(tmp_path, doc)
    assert (run.returncode, run.stderr) == (0, '')
    assert json.loads(run.stdout) == {
        'hookSpecificOutput': {
            'hookEventName': 'PostToolUse',
            'additionalContext': 'rumdl exited 2 on docs/a.md: Config error: bad .rumdl.toml',
        },
    }
    assert doc.read_text() == LONG_LINE


@pytest.mark.parametrize(
    ('mode', 'decision'),
    [
        (None, 'ask'),
        ('default', 'ask'),
        ('manual', 'ask'),
        ('acceptEdits', 'ask'),
        ('plan', 'ask'),
        ('auto', 'ask'),
        ('bypassPermissions', 'ask'),
        ('dontAsk', 'ask'),
        ('unknown', 'ask'),
    ],
)
def test_action_permission_modes(mode, decision):
    payload = {'tool_name': 'Bash', 'tool_input': {'command': 'gh pr merge 1'}}
    if mode is not None:
        payload['permission_mode'] = mode
    output = process(payload)['hookSpecificOutput']
    assert output['hookEventName'] == 'PreToolUse'
    assert output['permissionDecision'] == decision


@pytest.mark.parametrize('command', ['gh pr merge 1', 'gh pr review 1 --approve'])
def test_action_allowed_for_granted_arizuko_folder(command, monkeypatch):
    monkeypatch.setenv('ARIZUKO_GH_WRITE', '1')
    assert process({'tool_name': 'Bash', 'tool_input': {'command': command}}) is None
    monkeypatch.setenv('ARIZUKO_GH_WRITE', '0')
    output = process({'tool_name': 'Bash', 'tool_input': {'command': command}})
    assert output['hookSpecificOutput']['permissionDecision'] == 'ask'


def test_action_fires_each_time(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('HOME', str(tmp_path))
    payload = json.dumps(
        {
            'tool_name': 'Bash',
            'session_id': 'same',
            'tool_input': {'command': 'gh pr review 1 --approve'},
        }
    )
    for _ in range(2):
        monkeypatch.setattr('sys.stdin', io.StringIO(payload))
        main()
        assert (
            json.loads(capsys.readouterr().out)['hookSpecificOutput']['permissionDecision'] == 'ask'
        )


def test_action_does_not_override_text_lint():
    output = process(
        {
            'tool_name': 'Bash',
            'tool_input': {'command': 'gh pr review 1 --approve --body "invalid body"'},
        }
    )
    assert output['decision'] == 'block'
    assert 'text refused' in output['reason']


@pytest.mark.parametrize('command', ['{ gh pr merge 1; }', 'cat <<EOF\n$(gh pr merge 1)\nEOF'])
@pytest.mark.parametrize(('mode', 'decision'), [('default', 'ask'), ('bypassPermissions', 'ask')])
def test_grouped_action_permission(command, mode, decision):
    output = process(
        {'tool_name': 'Bash', 'tool_input': {'command': command}, 'permission_mode': mode}
    )
    assert output['hookSpecificOutput']['permissionDecision'] == decision


def make_repo(root: Path, rules: str = '# Rules\nNever push a branch.\n') -> Path:
    root.mkdir(parents=True)
    (root / '.git').mkdir()
    (root / 'AGENTS.md').write_text(rules)
    return root


def run_main(monkeypatch, capsys, payload: dict) -> str:
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps({'session_id': 's1', **payload})))
    main()
    return capsys.readouterr().out


def bash(command: str, cwd: Path) -> dict:
    return {'tool_name': 'Bash', 'cwd': str(cwd), 'tool_input': {'command': command}}


def test_rules_loader_injects_a_cd_target_repo_once(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    start = make_repo(tmp_path / 'start', 'start rules\n')
    other = make_repo(tmp_path / 'other')
    assert run_main(monkeypatch, capsys, bash('ls', start)) == ''
    first = run_main(monkeypatch, capsys, bash(f'cd {other} && git status', start))
    assert 'Never push a branch.' in json.loads(first)['hookSpecificOutput']['additionalContext']
    assert run_main(monkeypatch, capsys, bash(f'git -C {other} log', start)) == ''


def test_rules_loader_follows_git_c_and_relative_cd(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    (tmp_path / 'app').mkdir()
    make_repo(tmp_path / 'app' / 'one', 'rules one\n')
    make_repo(tmp_path / 'app' / 'two', 'rules two\n')
    run_main(monkeypatch, capsys, bash('ls', tmp_path / 'app'))
    out = run_main(monkeypatch, capsys, bash('cd one; git -C ../two status', tmp_path / 'app'))
    text = json.loads(out)['hookSpecificOutput']['additionalContext']
    assert 'rules one' in text
    assert 'rules two' in text


def test_rules_loader_injects_for_a_read_in_a_new_repo(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    start = make_repo(tmp_path / 'start', 'start rules\n')
    other = make_repo(tmp_path / 'other')
    (other / 'src').mkdir()
    payload = {
        'tool_name': 'Read',
        'cwd': str(start),
        'tool_input': {'file_path': str(other / 'src' / 'x.txt')},
    }
    out = run_main(monkeypatch, capsys, payload)
    assert 'Never push a branch.' in json.loads(out)['hookSpecificOutput']['additionalContext']


def test_rules_loader_skips_the_start_cwd_repo(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    start = make_repo(tmp_path / 'start', 'start rules\n')
    (start / 'sub').mkdir()
    assert run_main(monkeypatch, capsys, bash('cd sub', start)) == ''
    assert run_main(monkeypatch, capsys, bash(f'cd {start}', start)) == ''


def test_rules_loader_injects_claude_md_without_agents_md(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    start = make_repo(tmp_path / 'start', 'start rules\n')
    other = make_repo(tmp_path / 'other')
    (other / 'AGENTS.md').rename(other / 'CLAUDE.md')
    run_main(monkeypatch, capsys, bash('ls', start))
    out = run_main(monkeypatch, capsys, bash(f'cd {other}', start))
    text = json.loads(out)['hookSpecificOutput']['additionalContext']
    assert 'its CLAUDE.md applies there' in text
    assert 'Never push a branch.' in text


def test_rules_loader_skips_a_worktree_with_identical_rules(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    start = make_repo(tmp_path / 'start', 'start rules\n')
    main_tree = make_repo(tmp_path / 'main')
    worktree = make_repo(tmp_path / 'wt')
    (worktree / '.git').rmdir()
    (worktree / '.git').write_text('gitdir: elsewhere\n')
    run_main(monkeypatch, capsys, bash('ls', start))
    assert run_main(monkeypatch, capsys, bash(f'cd {main_tree}', start))
    assert run_main(monkeypatch, capsys, bash(f'cd {worktree}', start)) == ''


def test_rules_loader_points_at_an_oversized_file(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    start = make_repo(tmp_path / 'start', 'start rules\n')
    other = make_repo(tmp_path / 'other', 'x' * 50_000)
    run_main(monkeypatch, capsys, bash('ls', start))
    out = run_main(monkeypatch, capsys, bash(f'cd {other}', start))
    text = json.loads(out)['hookSpecificOutput']['additionalContext']
    assert len(text) < 500
    assert 'AGENTS.md' in text


def test_rules_loader_skips_the_global_claude_md(tmp_path, monkeypatch, capsys) -> None:
    home = tmp_path / 'home'
    monkeypatch.setenv('HOME', str(home))
    start = make_repo(tmp_path / 'start', 'start rules\n')
    (home / '.claude').mkdir(parents=True)
    (home / '.claude' / '.git').mkdir()
    (home / '.claude' / 'CLAUDE.md').write_text('global\n')
    run_main(monkeypatch, capsys, bash('ls', start))
    assert run_main(monkeypatch, capsys, bash(f'cd {home / ".claude"}', start)) == ''


def test_rules_loader_prints_nothing_on_error(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    start = make_repo(tmp_path / 'start', 'start rules\n')
    other = make_repo(tmp_path / 'other')
    run_main(monkeypatch, capsys, bash('ls', start))

    def fail(_root: str) -> str:
        raise OSError('boom')

    monkeypatch.setattr('pretool_nudge.repo_rules_file', fail)
    assert run_main(monkeypatch, capsys, bash(f'cd {other}', start)) == ''


def test_rules_loader_follows_codex_workdir(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    start = make_repo(tmp_path / 'start', 'start rules\n')
    other = make_repo(tmp_path / 'other')
    run_main(monkeypatch, capsys, bash('ls', start))
    payload = {
        'tool_name': 'exec_command',
        'cwd': str(start),
        'tool_input': {'cmd': 'git status', 'workdir': str(other)},
    }
    assert 'Never push a branch.' in run_main(monkeypatch, capsys, payload)


def test_rules_loader_retries_a_root_whose_read_failed(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    start = make_repo(tmp_path / 'start', 'start rules\n')
    other = make_repo(tmp_path / 'other')
    run_main(monkeypatch, capsys, bash('ls', start))
    (other / 'AGENTS.md').chmod(0)
    if os.access(other / 'AGENTS.md', os.R_OK):
        pytest.skip('permissions not enforced')
    assert run_main(monkeypatch, capsys, bash(f'cd {other}', start)) == ''
    (other / 'AGENTS.md').chmod(0o644)
    assert 'Never push a branch.' in run_main(monkeypatch, capsys, bash(f'cd {other}', start))


def test_rules_loader_skips_a_worktree_matching_the_startup_rules(
    tmp_path, monkeypatch, capsys
) -> None:
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    start = make_repo(tmp_path / 'start')
    twin = make_repo(tmp_path / 'twin')
    run_main(monkeypatch, capsys, bash('ls', start))
    assert run_main(monkeypatch, capsys, bash(f'cd {twin}', start)) == ''


def test_oversized_rules_are_not_read(tmp_path, monkeypatch) -> None:
    other = make_repo(tmp_path / 'other', 'x' * 50_000)

    def fail(*_args, **_kwargs) -> None:
        raise AssertionError('read an oversized file')

    monkeypatch.setattr('builtins.open', fail)
    assert read_rules(str(other / 'AGENTS.md')) == (50_000, None)


@pytest.mark.parametrize(
    ('command', 'expected'),
    [
        ('cd -- /repo', ['/repo']),
        ('git -C /parent -C child log', ['/parent/child']),
        ('(cd /one); cd /two', ['/one', '/two']),
        ('cd /repo\\ with\\ spaces', ['/repo with spaces']),
        ('cat <<EOF\ncd /one\nEOF\ncd /two', ['/two']),
        ('echo "git -C /repo status"', []),
        ("echo 'cd /one'; cd /two", ['/two']),
        ('cd /a && git -C b status', ['/a', '/a/b']),
        ('git -c k=v -C /r status', ['/r']),
    ],
)
def test_work_dirs_parses_shell_commands(command, expected) -> None:
    data = {'tool_name': 'Bash', 'cwd': '/', 'tool_input': {'command': command}}
    assert work_dirs(data) == ['/', *expected]


def test_work_dirs_parses_a_64kb_command_fast() -> None:
    data = {'tool_name': 'Bash', 'cwd': '/', 'tool_input': {'command': 'git ' * 16_384}}
    start = time.perf_counter()
    work_dirs(data)
    assert time.perf_counter() - start < 0.5


def test_rules_loader_injects_codex_first_command_repo(tmp_path: Path) -> None:
    repo = tmp_path / 'b'
    (repo / '.git').mkdir(parents=True)
    (repo / 'AGENTS.md').write_text('rules of b\n')
    cache = str(tmp_path / 'cache.txt')
    data = {
        'harness': 'codex',
        'tool_name': 'Bash',
        'cwd': str(repo),
        'tool_input': {'command': 'ls'},
    }
    text = load_repo_rules(data, cache)
    assert text is not None
    assert 'rules of b' in text
