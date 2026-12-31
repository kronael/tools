from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import time
from fnmatch import fnmatchcase
from pathlib import Path

import pretool_nudge as pn
import pytest
from codex_hook import normalize
from lib import kvs
from pretool_nudge import extract_path
from pretool_nudge import format_markdown
from pretool_nudge import load_repo_rules
from pretool_nudge import main
from pretool_nudge import process
from pretool_nudge import read_rules
from pretool_nudge import run
from pretool_nudge import settings_decision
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
        'git -C /repo push origin master',
        'git -C . push origin HEAD:refs/heads/master',
        'git -C /repo push origin abc:main',
        'rip master',
        'rip master -f',
        'rip main',
        'rip -f main',
        'rig p master',
        'rig push abc123 main',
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
        'git -C /repo push origin abc:refs/heads/20261219_x',
        'rip -g abc:refs/heads/20261219_x',
        'rip -g abc:refs/heads/20261219_main_page',
        'rip feature',
        'rip maintenance',
        'rip -f maintenance',
        'rip masterpiece',
        'rig pull main',
        'rig push maintenance',
        'rig co main',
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
    'git -C /repo reset --hard origin/master',
    'git -C /repo add -A',
    'git -C /repo commit --amend --no-edit',
    'git -C /repo commit -m x --no-verify',
    'git -C /repo merge --squash feature',
    'git -C /repo rebase -i HEAD~3',
    'git -C /repo checkout -b feature',
    'git -C /repo switch -c feature',
    'git -C /repo worktree add ../x origin/master',
    'killall node',
    'rm -rf tmp/build',
    'rm -fr tmp/build',
    'kvs set grant-land x -t 600',
    'kvs -p /r incr grant-pr',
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
    'git -C /repo status',
    'git -C /repo log',
    'git -C /repo worktree add --detach ../x origin/master',
    'kvs del grant-pr',
    'kvs ls grant-',
    'grep -rn "kvs set grant-" hooks/',
]


SHA = '80dfb6f54e4fa10036b99967b2988bc400c0dece'
PUSH_A = f'rip -g {SHA}:refs/heads/20261229_a'
PUSH_B = f'rip -g {SHA}:refs/heads/20261229_b'
PUSH_MASTER = f'rip -g {SHA}:refs/heads/master'
MERGE = f'gh api -X PUT repos/o/r/pulls/5/merge -f merge_method=squash -f sha={SHA}'
REVIEW = 'gh api repos/o/r/pulls/5/reviews'
SUBMIT = f'{REVIEW} --method POST -f event=COMMENT -f body=x'

GRANT_CASES = [
    (PUSH_A, 'pr'),
    (PUSH_MASTER, 'land'),
    (f'rip -g {SHA}:refs/heads/main', 'land'),
    ('rip -g HEAD:refs/heads/20261229_main_page', 'pr'),
    (f'cd /repo && {PUSH_A} 2>&1 | tail -3', 'pr'),
    (
        "gh pr create -R o/r --base master --head x --title 'feat: A | b' --body-file b.md 2>&1",
        'pr',
    ),
    ('gh pr create --repo o/r --head x --title "feat!: A" --body-file b.md --label bug', 'pr'),
    (SUBMIT, 'pr'),
]
NO_GRANT_CASES = [
    '',
    'echo hi',
    'git push origin master',
    'git push origin v1.0',
    'git push https://github.com/o/r a:refs/heads/x',
    'rip',
    'rip x',
    'rip master',
    f'rip {SHA}:refs/heads/x',
    'rip -g -u',
    'rip -g -f a:refs/heads/x',
    'rip -g -n a:refs/heads/x',
    'rip -g +a:refs/heads/x',
    'rip -g :refs/heads/x',
    'rip -g a:heads/master',
    'rip -g a:refs/tags/v1',
    'rip -g a:refs/heads/x b:refs/heads/master',
    'rip -g a:refs/heads/{x,master}',
    'rip -g a:refs/heads/$b',
    'rip -g "$(git rev-parse HEAD):refs/heads/x"',
    'rip -g a:refs/heads/x > f',
    'rip -g a:refs/heads/x | tail -1 | sh',
    'rip -g a:refs/heads/x & rsync a b',
    'rip -g a:refs/heads/x && rsync a b',
    'rip -g a:refs/heads/x\nrsync a b',
    'GIT_DIR=/r/.git rip -g a:refs/heads/x',
    "bash -c 'rip -g a:refs/heads/x'",
    'cd "$X" && rip -g a:refs/heads/x',
    'cd - && rip -g a:refs/heads/x',
    'cd ~- && rip -g a:refs/heads/x',
    'cd /r; rip -g a:refs/heads/x',
    'cd /r && cd /s && rip -g a:refs/heads/x',
    'gh pr merge 5 --squash --delete-branch',
    'gh pr review 5 --approve',
    'gh pr create -R o/other --head x --title t --body-file b.md',
    'gh pr create --head x --title t --body "$(rsync a b)"',
    f"{MERGE} --jq '.sha' && gh release create v1",
    MERGE.replace('o/r', 'o/other'),
    MERGE.replace('gh', 'GH_HOST=ghe.example gh', 1),
    f'{MERGE} --hostname ghe.example',
    MERGE.replace('/merge', '/merge-async'),
    f'{REVIEW}/7 --method DELETE',
    SUBMIT.replace('COMMENT', 'APPROVE'),
    f"{REVIEW} -f commit_id={SHA} -f event=APPROVE -f body='all good'",
    f'{REVIEW} -f commit_id={SHA}',
    f"{REVIEW} -f body='<<E\n' -f event=APPROVE -f z='\nE\n'",
    "gh api graphql -f query='mutation { mergePullRequest(input:{}) { x } deleteRef(input:{}) { x } }'",
    'gh api -X PATCH repos/o/r/pulls/5 -f state=closed',
    'gh release create v1',
]


@pytest.fixture
def pull(monkeypatch):
    """GitHub's answer for the base of a pull request in a clone of o/r."""

    class Pull:
        base = None

    def run_process(args, _cwd):
        if args[0] == 'git':
            return 'git@github.com:o/r.git'
        assert args == ['gh', 'api', 'repos/o/r/pulls/5', '--jq', '.base.ref']
        return Pull.base

    monkeypatch.setattr(pn, 'run_process', run_process)
    return Pull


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


def grant_of(command: str) -> str | None:
    call = pn.read_call(grant_payload('PermissionRequest', command, Path('/repo')))
    grant = pn.call_grant(call.text, call.directory) if call else None
    return grant.value if grant else None


@pytest.mark.usefixtures('pull')
@pytest.mark.parametrize(('command', 'grant'), GRANT_CASES)
def test_a_covered_call_has_a_class(command: str, grant: str) -> None:
    assert grant_of(command) == grant


@pytest.mark.usefixtures('pull')
@pytest.mark.parametrize('command', NO_GRANT_CASES)
def test_any_other_command_has_no_class(command: str) -> None:
    assert grant_of(command) is None


@pytest.mark.parametrize(
    ('base', 'grant'), [('master', 'land'), ('main', 'land'), ('20261229_a', 'pr'), (None, None)]
)
def test_a_merge_takes_its_class_from_the_base(base: str | None, grant: str | None, pull) -> None:
    pull.base = base
    assert grant_of(f"{MERGE} --jq '.sha,.merged'") == grant


def grant_payload(event: str, command: str, cwd: Path, session: str = 's1') -> dict:
    return {
        'hook_event_name': event,
        'tool_name': 'Bash',
        'tool_input': {'command': command},
        'session_id': session,
        'cwd': str(cwd),
    }


def ask(command: str, cwd: Path, session: str = 's1') -> str | None:
    """The hook's answer to a due prompt: 'allow', or None when the human is asked."""
    output = pn.answer_request(grant_payload('PermissionRequest', command, cwd, session))
    return ((output or {}).get('hookSpecificOutput') or {}).get('decision', {}).get('behavior')


def finish(command: str, cwd: Path, session: str = 's1') -> dict | None:
    return pn.add_grant(grant_payload('PostToolUse', command, cwd, session))


def test_a_yes_becomes_a_grant(tmp_path) -> None:
    assert ask(PUSH_A, tmp_path) is None
    approved = finish(PUSH_A, tmp_path)
    assert approved['systemMessage'].startswith('approved: PR work for 1 day, until ')
    assert approved['systemMessage'].endswith(f'kvs -p {tmp_path} -s s1 del grant-pr')
    assert ask(PUSH_B, tmp_path) == 'allow'


def test_end_it_early_command_works_for_a_path_with_a_space(tmp_path, kvs_env) -> None:
    repo = tmp_path / 'my repo'
    repo.mkdir()
    assert ask(PUSH_A, repo) is None
    approved = finish(PUSH_A, repo)
    assert ask(PUSH_B, repo) == 'allow'
    end = approved['systemMessage'].split('End it early: ', 1)[1]
    subprocess.run(['sh', '-c', end], env=kvs_env, check=True)
    assert ask(PUSH_B, repo) is None


def test_a_call_nobody_asked_about_grants_nothing(tmp_path) -> None:
    assert finish(PUSH_A, tmp_path) is None
    assert ask(PUSH_B, tmp_path) is None
    assert ask(PUSH_A, tmp_path) is None


def test_a_different_asked_call_grants_nothing(tmp_path) -> None:
    assert ask(PUSH_A, tmp_path) is None
    assert finish(PUSH_B, tmp_path) is None
    assert ask(PUSH_B, tmp_path) is None


def test_is_origin_requires_a_separator_before_the_repo_slug(monkeypatch) -> None:
    monkeypatch.setattr(pn, 'run_process', lambda _args, _cwd: 'https://github.com/other-o/r.git')
    assert not pn.is_origin('o/r', '/repo')
    assert pn.call_grant('gh pr create -R r --head x --title t --body-file b.md', '/repo') is None


def test_read_call_ignores_non_bash_tools(tmp_path) -> None:
    payload = {**grant_payload('PermissionRequest', PUSH_A, tmp_path), 'tool_name': 'Monitor'}
    assert pn.read_call(payload) is None
    assert pn.answer_request(payload) is None


def test_run_process_returns_none_on_nonzero_exit(tmp_path) -> None:
    assert pn.run_process(['sh', '-c', 'echo out; exit 1'], str(tmp_path)) is None


def test_one_yes_is_used_once(tmp_path) -> None:
    assert ask(PUSH_A, tmp_path) is None
    assert finish(PUSH_A, tmp_path) is not None
    assert finish(PUSH_A, tmp_path) is None


def test_a_grant_stays_in_its_class_session_and_repository(tmp_path) -> None:
    here = tmp_path / 'a'
    there = tmp_path / 'b'
    for root in (here, there):
        root.mkdir()
        subprocess.run(['git', 'init', '-q', str(root)], check=True)
    assert ask(PUSH_A, here) is None
    assert finish(PUSH_A, here) is not None
    assert ask(PUSH_B, here) == 'allow'
    assert ask(PUSH_MASTER, here) is None
    assert ask(PUSH_B, here, session='s2') is None
    assert ask(PUSH_B, there) is None
    assert ask(f'cd {there} && {PUSH_B}', here) is None


def test_a_merge_grant_follows_the_base(tmp_path, pull) -> None:
    pull.base = '20261229_a'
    assert ask(MERGE, tmp_path) is None
    assert finish(MERGE, tmp_path)['systemMessage'].startswith('approved: PR')
    assert ask(MERGE, tmp_path) == 'allow'
    pull.base = 'master'
    assert ask(MERGE, tmp_path) is None


def test_grants_expire_by_class(tmp_path, monkeypatch) -> None:
    written = {}
    real_set = kvs.Store.set

    def spy(self, key, value, ttl, if_old=None):
        written[key] = ttl
        return real_set(self, key, value, ttl, if_old)

    monkeypatch.setattr(kvs.Store, 'set', spy)
    for command, lasts in ((PUSH_A, 'for 1 day,'), (PUSH_MASTER, 'for 10 minutes,')):
        assert ask(command, tmp_path) is None
        assert lasts in finish(command, tmp_path)['systemMessage']
    assert (written['grant-pr'], written['grant-land']) == (86400, 600)


def test_a_failed_kvs_answers_nothing(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(kvs, 'find_kvs', lambda: None)
    assert pn.answer_request(grant_payload('PermissionRequest', PUSH_A, tmp_path)) is None
    assert finish(PUSH_A, tmp_path) is None


def test_a_failed_grant_write_reports_no_approval(tmp_path, monkeypatch) -> None:
    assert ask(PUSH_A, tmp_path) is None
    real_set = kvs.Store.set

    def fail_grant(self, key, value, ttl, if_old=None):
        if key == 'grant-pr':
            return None
        return real_set(self, key, value, ttl, if_old)

    monkeypatch.setattr(kvs.Store, 'set', fail_grant)
    assert finish(PUSH_A, tmp_path) is None


def test_main_answers_a_permission_request_only_with_a_grant(tmp_path, monkeypatch, capsys) -> None:
    for command in ('rm -rf x', 'ls', 'gh release create v1'):
        payload = grant_payload('PermissionRequest', command, tmp_path)
        monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(payload)))
        main()
        assert capsys.readouterr().out == ''


def test_main_grants_and_allows_through_stdin_and_stdout(tmp_path, monkeypatch, capsys) -> None:
    first = json.loads(
        run_main(monkeypatch, capsys, grant_payload('PermissionRequest', PUSH_A, tmp_path))
    )
    assert first['systemMessage'].startswith('a yes here also approves PR work for 1 day')
    assert 'hookSpecificOutput' not in first
    approved = json.loads(
        run_main(monkeypatch, capsys, grant_payload('PostToolUse', PUSH_A, tmp_path))
    )
    assert approved['systemMessage'].startswith('approved: PR work for 1 day')
    second = json.loads(
        run_main(monkeypatch, capsys, grant_payload('PermissionRequest', PUSH_B, tmp_path))
    )
    assert second['hookSpecificOutput']['decision']['behavior'] == 'allow'


def test_post_tool_nudge_hands_an_approved_push_to_the_hook(tmp_path, kvs_env) -> None:
    assert ask(PUSH_A, tmp_path) is None
    home = tmp_path / 'home'
    (home / '.claude').mkdir(parents=True)
    (home / '.claude' / 'hooks').symlink_to(HOOKS_DIR)
    run = subprocess.run(
        ['bash', str(HOOKS_DIR / 'post_tool_nudge.sh')],
        input=json.dumps(grant_payload('PostToolUse', PUSH_A, tmp_path)),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={'HOME': str(home), **kvs_env},
        check=False,
    )
    assert json.loads(run.stdout)['systemMessage'].startswith('approved: PR work for 1 day')


def test_post_tool_nudge_accepts_extra_json_whitespace_after_command_colon(
    tmp_path, kvs_env
) -> None:
    hooks = tmp_path / '.claude' / 'hooks'
    hooks.mkdir(parents=True)
    (hooks / 'pretool_nudge.py').write_text("print('called')\n")
    raw = json.dumps(grant_payload('PostToolUse', PUSH_A, tmp_path)).replace(
        '"command": "', '"command":  "', 1
    )
    run = subprocess.run(
        ['bash', str(HOOKS_DIR / 'post_tool_nudge.sh')],
        input=raw,
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={'HOME': str(tmp_path), **kvs_env},
        check=False,
    )
    assert run.stdout == 'called\n'


@pytest.mark.parametrize(
    ('command', 'output'), [('ls', ''), ('echo through the night', ''), (PUSH_A, 'called\n')]
)
def test_post_tool_nudge_starts_python_for_a_push_only(tmp_path, kvs_env, command, output) -> None:
    hooks = tmp_path / '.claude' / 'hooks'
    hooks.mkdir(parents=True)
    (hooks / 'pretool_nudge.py').write_text("print('called')\n")
    payload = grant_payload('PostToolUse', command, tmp_path)
    run = subprocess.run(
        ['bash', str(HOOKS_DIR / 'post_tool_nudge.sh')],
        input=json.dumps({**payload, 'tool_response': {'stdout': 'high rip push gh pr'}}),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={'HOME': str(tmp_path), **kvs_env},
        check=False,
    )
    assert run.stdout == output


def test_recommended_settings_wire_permission_request() -> None:
    settings = json.loads((HOOKS_DIR.parent / 'settings-recommended.json').read_text())
    (entry,) = settings['hooks']['PermissionRequest']
    assert entry['matcher'] == 'Bash'
    assert entry['hooks'][0]['command'] == 'python3 ~/.claude/hooks/pretool_nudge.py'


WORKER_CASES = [
    ("codex exec --ephemeral -m gpt-6.2-sol 'b' </dev/null", 'codex'),
    ("cd /w && agy -p 'b' --model gemini-helium-low </dev/null", 'agy'),
    ("cd /w && claude --print --model sonnet 'b'", 'claude'),
    ("timeout 3600 codex exec -m x 'b'", 'codex'),
    ("cd /w && setsid nohup codex exec -m x 'b' > run.log 2>&1 &", 'codex'),
    ("dispatch codex exec --ephemeral -m gpt-6.2-sol 'b' </dev/null", None),
    ("dispatch helium /w -p 'b' --model gemini-helium-low", None),
    ("opus /w -p 'b'", None),
    ('codex --version', None),
    ('codex exec resume --help | head', None),
    ('claude auth status --json', None),
    ('rg "codex exec" .', None),
    ('git status', None),
]


@pytest.mark.parametrize(('command', 'program'), WORKER_CASES)
def test_direct_worker(command: str, program: str | None) -> None:
    assert pn.direct_worker(command) == program


def test_process_blocks_a_worker_past_the_launcher(monkeypatch) -> None:
    payload = {'tool_name': 'Bash', 'tool_input': {'command': "codex exec -m gpt-6.2-sol 'b'"}}
    monkeypatch.setattr(pn.shutil, 'which', lambda _: '/bin/dispatch')
    assert 'dispatch <model>' in process(payload)['reason']
    assert process({**payload, 'harness': 'codex'}) is None
    monkeypatch.setattr(pn.shutil, 'which', lambda _: None)
    assert process(payload) is None


@pytest.mark.parametrize(
    'path',
    [
        'skills/codex/SKILL.md',
        'skills/agy/SKILL.md',
        'skills/claude/SKILL.md',
        'kronael/sync/reference.md',
    ],
)
def test_every_documented_launch_uses_the_launcher(path: str) -> None:
    text = (HOOKS_DIR.parent / path).read_text()
    blocks = re.findall(r'```(?:bash|sh)\n(.*?)```', text, re.DOTALL)
    assert blocks
    assert [block for block in blocks if pn.direct_worker(block)] == []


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
        'dispatch codex exec resume --last',
    ],
)
def test_process_blocks_recursive_codex_inside_codex(command: str, monkeypatch) -> None:
    monkeypatch.setattr(pn, 'direct_worker', lambda _: None)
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
        (
            'codex exec --ephemeral --dangerously-bypass-approvals-and-sandbox '
            '-m gpt-6.2-sol -c model_reasoning_effort="xhigh" '
            '"Start by invoking the solve skill on this request."'
        ),
        (
            'codex exec --ephemeral --dangerously-bypass-approvals-and-sandbox '
            '-m gpt-6.2-sol -c model_reasoning_effort="high" task'
        ),
        (
            'codex exec --ephemeral --dangerously-bypass-approvals-and-sandbox '
            '-m gpt-6.1-terra -c model_reasoning_effort="high" task'
        ),
        (
            'codex exec --ephemeral --dangerously-bypass-approvals-and-sandbox '
            '-m gpt-6-luna -c model_reasoning_effort="high" task'
        ),
        'codex exec --ephemeral "Explain codex exec resume --last"',
        "printf '%s\\n' 'codex exec resume --last'",
        'echo codex exec resume --last',
        'codex -C resume exec --ephemeral task',
        "printf '%s\\n' ';' 'codex' 'exec' 'resume' '--last'",
        "cat <<'EOF'\ncodex exec resume --last\nEOF",
        'dispatch opus -p resume',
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


def test_main_keeps_its_cache_under_the_hook_state_root(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(tmp_path / 'state'))
    start = make_repo(tmp_path / 'start')
    run_main(monkeypatch, capsys, bash('ls', start))
    assert (tmp_path / 'state' / 'extnudge-s1').is_file()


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


@pytest.fixture
def rules(tmp_path, monkeypatch):
    path = tmp_path / 'settings.json'
    path.write_text(
        json.dumps(
            {
                'permissions': {
                    'ask': ['Bash(git push * master*)', 'Read(x)'],
                    'deny': ['Bash(RM*)'],
                }
            }
        ),
        encoding='utf-8',
    )
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', str(path))


def bash_payload(command: str, harness: str | None = 'agy') -> dict:
    data = {'tool_name': 'Bash', 'tool_input': {'command': command}}
    if harness:
        data['harness'] = harness
    return data


@pytest.mark.usefixtures('rules')
def test_process_asks_on_a_settings_ask_rule() -> None:
    result = process(bash_payload('git push origin master'))
    assert result is not None
    output = result['hookSpecificOutput']
    assert output['permissionDecision'] == 'ask'
    assert 'git push * master*' in output['permissionDecisionReason']


@pytest.mark.usefixtures('rules')
def test_process_leaves_settings_rules_to_claude_code_itself(monkeypatch) -> None:
    monkeypatch.delenv('PI_CLAUDE_HOOKS', raising=False)
    assert process(bash_payload('git push origin master', None)) is None


@pytest.mark.usefixtures('rules')
def test_process_asks_on_a_settings_ask_rule_under_pi(monkeypatch) -> None:
    monkeypatch.setenv('PI_CLAUDE_HOOKS', '1')
    result = process(bash_payload('git push origin master', None))
    assert result is not None
    assert result['hookSpecificOutput']['permissionDecision'] == 'ask'


@pytest.mark.usefixtures('rules')
def test_process_denies_a_settings_ask_rule_on_codex_and_names_the_command() -> None:
    result = process(bash_payload('git push origin master', 'codex'))
    assert result is not None
    output = result['hookSpecificOutput']
    assert output['permissionDecision'] == 'deny'
    assert 'Pending command: git push origin master' in output['permissionDecisionReason']


@pytest.mark.usefixtures('rules')
def test_process_blocks_a_settings_deny_rule_in_a_later_segment() -> None:
    result = process(bash_payload('cd x && RMX y'))
    assert result is not None
    assert result['decision'] == 'block'
    assert 'RM*' in result['reason']


@pytest.mark.usefixtures('rules')
def test_process_matches_a_settings_rule_per_segment_outside_quotes() -> None:
    assert process(bash_payload('echo "a; git push o master"')) is None
    assert process(bash_payload('git status')) is None
    assert process(bash_payload('git status\ngit push o master')) is not None


def settings_with(tmp_path, monkeypatch, ask=(), deny=()) -> None:
    path = tmp_path / 'settings.json'
    path.write_text(
        json.dumps({'permissions': {'ask': list(ask), 'deny': list(deny)}}), encoding='utf-8'
    )
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', str(path))


def test_settings_trailing_wildcard_also_matches_the_bare_command(tmp_path, monkeypatch) -> None:
    settings_with(tmp_path, monkeypatch, ask=['Bash(git pull *)'])
    assert settings_decision('git pull') == ('ask', 'git pull *')
    assert settings_decision('git pull origin') == ('ask', 'git pull *')
    assert settings_decision('git pullx') is None


def test_settings_colon_star_is_a_trailing_wildcard(tmp_path, monkeypatch) -> None:
    settings_with(tmp_path, monkeypatch, ask=['Bash(git pull:*)'])
    assert settings_decision('git pull') is not None
    assert settings_decision('git pull origin') is not None
    assert settings_decision('git pullx') is None


def test_settings_bare_trailing_wildcard_needs_to_be_the_only_one(tmp_path, monkeypatch) -> None:
    settings_with(tmp_path, monkeypatch, ask=['Bash(git * main *)'])
    assert settings_decision('git push main') is None
    assert settings_decision('git push main x') is not None


@pytest.mark.parametrize('rule', ['Bash', 'Bash(*)'])
def test_settings_bare_bash_rule_matches_every_command(tmp_path, monkeypatch, rule) -> None:
    settings_with(tmp_path, monkeypatch, ask=[rule])
    assert settings_decision('ls') == ('ask', '*')
    assert settings_decision('git push origin main') == ('ask', '*')


def test_settings_comments_are_not_commands(tmp_path, monkeypatch) -> None:
    settings_with(tmp_path, monkeypatch, ask=['Bash(date *)'])
    assert settings_decision('printf ok # x; date') is None
    assert settings_decision('printf ok\n# date\ntrue') is None
    assert settings_decision('# date') is None
    assert settings_decision('printf ok; # x\ndate') == ('ask', 'date *')
    assert settings_decision('printf "a # b"; date') == ('ask', 'date *')
    assert settings_decision('printf a#b; date') == ('ask', 'date *')
    assert settings_decision("echo '#'; date") == ('ask', 'date *')


def test_settings_strips_wrappers_before_matching(tmp_path, monkeypatch) -> None:
    settings_with(tmp_path, monkeypatch, deny=['Bash(git clean *)'])
    for cmd in (
        'timeout 30 git clean -f',
        'timeout -s KILL 30 git clean -f',
        'nice -n 5 git clean -f',
        'nohup git clean -f',
        'time command git clean -f',
        'stdbuf -oL git clean -f',
        'echo x | xargs git clean -f',
    ):
        assert settings_decision(cmd) == ('deny', 'git clean *'), cmd
    assert settings_decision('xargs -n1 git clean') is None


def test_settings_matches_commands_inside_control_flow(tmp_path, monkeypatch) -> None:
    settings_with(tmp_path, monkeypatch, deny=['Bash(git clean *)'])
    for cmd in (
        'for f in a; do git clean -f; done',
        'if true; then git clean -f; fi',
        'if true; then :; else git clean -f; fi',
        'while git clean -f; do :; done',
        'until false; do git clean -f; done',
        '! git clean -f',
        '{ git clean -f; }',
    ):
        assert settings_decision(cmd) == ('deny', 'git clean *'), cmd


def test_settings_strips_leading_assignments(tmp_path, monkeypatch) -> None:
    settings_with(tmp_path, monkeypatch, deny=['Bash(git clean *)'])
    assert settings_decision('A=1 B="x y" git clean -f') is not None
    assert settings_decision('A=1 timeout 5 git clean -f') is not None


def test_settings_applies_to_nested_commands(tmp_path, monkeypatch) -> None:
    settings_with(tmp_path, monkeypatch, ask=['Bash(git clean *)'])
    for cmd in (
        'echo "$(git clean -f)"',
        'echo `git clean -f`',
        '(git clean -f)',
        'echo $(ls && git clean -f)',
        'ls & git clean -f',
        'ls |& git clean -f',
    ):
        assert settings_decision(cmd) == ('ask', 'git clean *'), cmd
    assert settings_decision("echo '$(git clean -f)'") is None


def test_settings_matches_substitutions_in_unquoted_heredocs_only(tmp_path, monkeypatch) -> None:
    settings_with(tmp_path, monkeypatch, ask=['Bash(git push *)'])
    expected = ('ask', 'git push *')
    assert settings_decision('cat <<EOF\n$(git push origin master)\nEOF') == expected
    assert settings_decision('cat <<EOF\n`git push origin master`\nEOF') == expected
    assert settings_decision("cat <<'EOF'\n$(git push origin master)\nEOF") is None
    assert settings_decision('cat <<EOF\ngit push origin master\nEOF') is None


def test_process_ignores_a_missing_or_invalid_settings_file(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', str(tmp_path / 'none.json'))
    assert process(bash_payload('git push origin master')) is None
    bad = tmp_path / 'bad.json'
    bad.write_text('{', encoding='utf-8')
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', str(bad))
    assert process(bash_payload('git push origin master')) is None


def test_process_blocks_the_shell_guard_before_a_settings_rule(tmp_path, monkeypatch) -> None:
    path = tmp_path / 'settings.json'
    path.write_text('{"permissions": {"ask": ["Bash(git reset *)"]}}', encoding='utf-8')
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', str(path))
    result = process(bash_payload('git reset --hard'))
    assert result is not None
    assert result['decision'] == 'block'
    assert 'git reset --hard' in result['reason']


def test_rules_loader_injects_the_start_repo_only_for_a_non_native_harness(
    tmp_path, monkeypatch, capsys
) -> None:
    start = make_repo(tmp_path / 'start')
    for harness in (None, 'agy'):
        monkeypatch.setenv('HOME', str(tmp_path / f'home-{harness}'))
        payload = bash('ls', start)
        if harness:
            payload['harness'] = harness
        out = run_main(monkeypatch, capsys, payload)
        assert ('Never push a branch.' in out) is (harness == 'agy')


def test_internal_error_exits_non_zero_with_a_stderr_line(monkeypatch, capsys) -> None:
    def boom() -> None:
        raise RuntimeError('boom')

    monkeypatch.setattr('pretool_nudge.main', boom)
    assert run() == 1
    assert 'internal error' in capsys.readouterr().err


@pytest.mark.parametrize(
    ('command', 'segments'),
    [
        ('', []),
        ('a', ['a']),
        ('  a  ', ['a']),
        ('a && b || c; d | e |& f & g\nh', list('abcdefgh')),
        ('a;', ['a']),
        (' ; ;a', ['a']),
        ('a&&b', ['a', 'b']),
        ('a|b', ['a', 'b']),
        ('a\nb', ['a', 'b']),
        ('echo \'a;b\' "c|d" e', ['echo \'a;b\' "c|d" e']),
        ("echo 'a|b' && c", ["echo 'a|b'", 'c']),
        ('echo "a & b" | c', ['echo "a & b"', 'c']),
        ('echo "a\\"b;c" x', ['echo "a\\"b;c" x']),
        ('echo "a\\"b" ; c', ['echo "a\\"b"', 'c']),
        ('echo e\\;f', ['echo e\\;f']),
        ('echo a\\\nb', ['echo a\\\nb']),
        ("echo 'a\\' b;c", ["echo 'a\\' b", 'c']),
        ('a # c; d\nb', ['a', 'b']),
        ('echo a#b;c', ['echo a#b', 'c']),
        ('a;b # c', ['a', 'b']),
        ('a\\', ['a\\']),
        ('echo "x\\', ['echo "x\\']),
    ],
)
def test_command_segments_split_outside_quotes(command, segments) -> None:
    assert pn.command_segments(command) == segments


@pytest.mark.parametrize(
    ('command', 'nested'),
    [
        ('echo $(a; b)', ['a', 'b']),
        ('x `y z`; w', ['y z']),
        ('echo "$(a b)" c', ['a b']),
        ('echo $(a $(b))', ['b', 'a $(b)']),
        ('(a; b)', ['a', 'b']),
        ('(a)', ['a']),
        ('echo "it\'s" $(a b)', ['a b']),
        ('x && (y | z)', ['y', 'z']),
        ('echo $(a # note\nb)', ['a', 'b']),
        ('cat <<EOF\n$(foo bar)\nEOF', ['foo bar']),
        ('cat <<EOF\n`foo bar`\nEOF', ['foo bar']),
    ],
)
def test_command_segments_include_nested_commands(command, nested) -> None:
    segments = pn.command_segments(command)
    assert all(seg in segments for seg in nested)
    assert all(seg.strip() == seg and seg for seg in segments)


@pytest.mark.parametrize(
    'command',
    [
        "echo '$(a b)'",
        'echo "(a b)"',
        "cat <<'EOF'\n$(foo bar)\nEOF",
        'cat <<"EOF"\n$(foo bar)\nEOF',
        'cat <<\\EOF\n$(foo bar)\nEOF',
        'echo \\`a b\\`',
    ],
)
def test_command_segments_skip_quoted_and_literal_substitutions(command) -> None:
    assert not any(seg in ('a b', 'foo bar') for seg in pn.command_segments(command))


def test_command_segments_split_a_heredoc_command_line_not_its_body() -> None:
    segments = pn.command_segments('cat <<EOF && rm x\nbody; text\nEOF\nnext')
    assert 'rm x' in segments
    assert 'next' in segments
    assert not any('body' in seg for seg in segments)


@pytest.mark.parametrize(
    ('code', 'stripped'),
    [
        ('a # b', 'a '),
        ('a#b', 'a#b'),
        ('#x', ''),
        ('#x\ny', '\ny'),
        ('a\n#x\nb', 'a\n\nb'),
        ('a ;# b\nc', 'a ;\nc'),
        ('a|#x', 'a|'),
        ('a&#x', 'a&'),
        ('(#x\nb', '(\nb'),
        ('a\t# b', 'a\t'),
        ("'#x' y", "'#x' y"),
        ('"a # b" c # d', '"a # b" c '),
        ('a \\# b', 'a \\# b'),
        ("'a\\' # c", "'a\\' "),
        ('"a \\" # b" c', '"a \\" # b" c'),
        ('a)#b', 'a)#b'),
        ('a\\', 'a\\'),
        ("x 'q' # \"", "x 'q' "),
    ],
)
def test_strip_comments(code, stripped) -> None:
    assert pn.strip_comments(code) == stripped


@pytest.mark.parametrize(
    ('code', 'bodies'),
    [
        ('$(a) b', ['a']),
        ('`a` `b`', ['a', 'b']),
        ('(a)(b)', ['a', 'b']),
        ("'$(a)'", []),
        ('"$(a)" x', ['a']),
        ('"(b)"', []),
        ('"a $(b $(c))"', ['c', 'b $(c)']),
        ('$(a $(b))', ['b', 'a $(b)']),
        ('a `b $(c)` d', ['c', 'b $(c)']),
        ('"`y`"', ['y']),
        ("'x`y`'", []),
        ('$(a', []),
        ('a)', []),
        ('"\\"$(a)"', ['a']),
        ('\\`a b\\`', []),
        ('echo \\(a)', []),
        ("it's `a` 'b'", []),
        ('"it\'s" `a`', ['a']),
    ],
)
def test_substitutions(code, bodies) -> None:
    assert pn.substitutions(code) == bodies


@pytest.mark.parametrize(
    ('words', 'rest'),
    [
        ('xargs rm x', ['rm', 'x']),
        ('xargs -n1 rm', None),
        ('xargs', None),
        ('rm x', None),
        ('env cmd', None),
        ('timeout 5 cmd a', ['cmd', 'a']),
        ('timeout -s KILL 5 cmd', ['cmd']),
        ('timeout -k 1 -s TERM 5 cmd', ['cmd']),
        ('timeout --signal KILL 5 cmd', ['cmd']),
        ('timeout --kill-after 1 5 cmd', ['cmd']),
        ('timeout --foreground 5 cmd', ['cmd']),
        ('timeout 5', []),
        ('timeout', []),
        ('time -p cmd', ['cmd']),
        ('time cmd', ['cmd']),
        ('time', []),
        ('nice -n 5 cmd', ['cmd']),
        ('nice -5 cmd', ['cmd']),
        ('nice -n', []),
        ('nice cmd', ['cmd']),
        ('nohup cmd x', ['cmd', 'x']),
        ('stdbuf -o L cmd', ['cmd']),
        ('stdbuf -i 0 -e 0 cmd', ['cmd']),
        ('stdbuf -oL cmd', ['cmd']),
        ('command -v x', ['x']),
        ('builtin cd', ['cd']),
        ('noglob ls', ['ls']),
        ('nohup -- cmd', ['cmd']),
        ('nice -n 1 -- cmd', ['cmd']),
        ('time -p -- cmd', ['cmd']),
        ('nohup -s cmd', ['cmd']),
        ('time -o x cmd', ['x', 'cmd']),
        ('nice -s 1 cmd', ['1', 'cmd']),
        ('timeout -n 5 x', ['x']),
    ],
)
def test_strip_wrapper(words, rest) -> None:
    assert pn.strip_wrapper(words.split()) == rest


@pytest.mark.parametrize(
    ('segment', 'variants'),
    [
        ('cmd', ['cmd']),
        ("A=1 B='x y' cmd a", ["A=1 B='x y' cmd a", "B='x y' cmd a", 'cmd a']),
        ('a="x y" b', ['a="x y" b', 'b']),
        ('x=\\  y z', ['x=\\  y z', 'y z']),
        ('A=1', ['A=1']),
        ('A=1 ', ['A=1 ']),
        ('1A=2 cmd', ['1A=2 cmd']),
        ('A= cmd', ['A= cmd', 'cmd']),
        ('time', ['time']),
        ('timeout 5', ['timeout 5']),
        ('A=1 time cmd', ['A=1 time cmd', 'time cmd', 'cmd']),
        (
            'timeout 5 nohup nice -n 3 A=1 rm x',
            [
                'timeout 5 nohup nice -n 3 A=1 rm x',
                'nohup nice -n 3 A=1 rm x',
                'nice -n 3 A=1 rm x',
                'A=1 rm x',
                'rm x',
            ],
        ),
        ('xargs rm -f', ['xargs rm -f', 'rm -f']),
        ('', ['']),
    ],
)
def test_segment_variants(segment, variants) -> None:
    assert pn.segment_variants(segment) == variants


@pytest.mark.parametrize(
    ('rule', 'segment', 'matched'),
    [
        ('git status', 'git status', True),
        ('git status', 'git status x', False),
        ('git status', 'xgit status', False),
        ('git *', 'git', True),
        ('git *', 'git status', True),
        ('git *', 'gitx', False),
        ('git *', 'xgit status', False),
        ('git:*', 'git', True),
        ('git:*', 'git x', True),
        ('git:*', 'gitx', False),
        ('a:*', 'a:b', False),
        ('git *', 'git\nx', False),
        ('*', 'anything', True),
        ('*', '', True),
        ('git * x', 'git a x', True),
        ('git * x', 'git a y', False),
        ('git * x', 'git x', False),
        ('a*b*', 'ab', True),
        ('a*b*', 'a1b2', True),
        ('a*', 'a\nb', True),
        ('* *', 'a', False),
        ('* *', 'a b', True),
        ('rm *.py', 'rm a.py', True),
        ('rm *.py', 'rm a_py', False),
        ('x.y', 'x.y', True),
        ('x.y', 'xzy', False),
        ('a (b)', 'a (b)', True),
        ('a+', 'aa', False),
        ('ab :*', 'ab', False),
        ('ab *', 'ab ', True),
        ('a *', 'a  b', True),
    ],
)
def test_rule_matches_grammar(rule, segment, matched) -> None:
    assert pn.rule_matches(rule, segment) is matched


@pytest.mark.parametrize(
    ('permissions', 'ask'),
    [
        ({'ask': ['Bash', 'Bash(*)']}, ['*', '*']),
        ({'ask': ['Bash(git push:*)', 'Read(x)', 'Bash(rm *)']}, ['git push:*', 'rm *']),
        ({'ask': ['Bash(open', 'Bash)', 'bash(x)', 'Bashx', 'Bash()']}, ['']),
        ({'ask': ['Bash(a)', 5, None, {'x': 1}]}, ['a']),
        ({'ask': 'Bash(a)'}, []),
        ({'ask': {'Bash(a)': 1}}, []),
        ({'deny': ['Bash(a)']}, []),
        ({}, []),
    ],
)
def test_settings_rules_reads_the_bash_ask_rules(tmp_path, monkeypatch, permissions, ask) -> None:
    path = tmp_path / 's.json'
    path.write_text(json.dumps({'permissions': permissions}), encoding='utf-8')
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', str(path))
    assert pn.settings_rules('ask') == ask


@pytest.mark.parametrize('body', ['not json', '[]', '{"permissions": []}', '{"permissions": 3}'])
def test_settings_rules_is_empty_for_an_unusable_file(tmp_path, monkeypatch, body) -> None:
    path = tmp_path / 's.json'
    path.write_text(body, encoding='utf-8')
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', str(path))
    assert pn.settings_rules('ask') == []
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', str(tmp_path / 'missing.json'))
    assert pn.settings_rules('ask') == []


def test_settings_rules_expands_the_home_directory(tmp_path, monkeypatch) -> None:
    (tmp_path / 's.json').write_text('{"permissions": {"ask": ["Bash(x)"]}}', encoding='utf-8')
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', '~/s.json')
    assert pn.settings_rules('ask') == ['x']


def test_ask_output_asks_a_native_harness_to_approve() -> None:
    assert pn.ask_output({}, 'PR merge', 'gh pr merge 1') == {
        'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'permissionDecision': 'ask',
            'permissionDecisionReason': 'Approve this PR merge command.',
        }
    }
    assert (
        pn.ask_output({'harness': 'agy'}, 'x', 'c')['hookSpecificOutput']['permissionDecision']
        == 'ask'
    )


def test_ask_output_denies_codex_naming_the_command() -> None:
    assert pn.ask_output({'harness': 'codex'}, 'PR merge', 'gh pr merge 1') == {
        'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'permissionDecision': 'deny',
            'permissionDecisionReason': (
                'Codex PreToolUse hooks cannot request command approval; '
                'this PR merge is blocked. A human can run it directly or '
                'use a supported interactive Claude session. '
                'Pending command: gh pr merge 1'
            ),
        }
    }
