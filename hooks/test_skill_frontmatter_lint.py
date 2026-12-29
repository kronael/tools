import subprocess
import sys
from pathlib import Path

import pytest
from skill_frontmatter_lint import LOCAL_PATH
from skill_frontmatter_lint import Severity
from skill_frontmatter_lint import check_body
from skill_frontmatter_lint import check_leaks
from skill_frontmatter_lint import frontmatter
from skill_frontmatter_lint import name_forms
from skill_frontmatter_lint import parse_meta
from skill_frontmatter_lint import process
from skill_frontmatter_lint import run_git_ls_files
from skill_frontmatter_lint import skill_files

VALID = """---
name: demo
description: Do the demo thing. NOT for real work (use other).
when_to_use: demo, example, trigger words
---

# Demo

- ALWAYS do X.
- NEVER do Y.
"""


def make(tmp_path: Path, text: str, name: str = 'demo') -> Path:
    directory = tmp_path / name
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / 'SKILL.md'
    path.write_text(text)
    return path


def findings(path: Path) -> list:
    text = path.read_text()
    split = frontmatter(text)
    assert split is not None
    meta, body = split
    return check_body(path, text, parse_meta(meta), body)


def rules(items: list, severity: Severity) -> set[str]:
    return {item.rule for item in items if item.severity is severity}


def test_valid_skill_passes(tmp_path: Path) -> None:
    assert findings(make(tmp_path, VALID)) == []
    assert process(make(tmp_path, VALID), write=False) == 0


def test_missing_key_fails(tmp_path: Path) -> None:
    text = VALID.replace('when_to_use: demo, example, trigger words\n', '')
    assert 'skill-keys' in rules(findings(make(tmp_path, text)), Severity.ERROR)


def test_unknown_key_fails(tmp_path: Path) -> None:
    text = VALID.replace('when_to_use:', 'arg: <x>\nwhen_to_use:')
    assert 'skill-keys' in rules(findings(make(tmp_path, text)), Severity.ERROR)


def test_name_must_match_directory(tmp_path: Path) -> None:
    path = make(tmp_path, VALID, name='other')
    assert 'skill-name' in rules(findings(path), Severity.ERROR)
    assert process(path, write=False) == 2


def test_should_in_body_fails(tmp_path: Path) -> None:
    path = make(tmp_path, VALID + '\n- You SHOULD do X.\n')
    assert 'skill-should' in rules(findings(path), Severity.ERROR)
    assert process(path, write=False) == 2


def test_over_cap_warns_never_errors(tmp_path: Path) -> None:
    long_body = '\n'.join(f'- line {i}' for i in range(250))
    path = make(tmp_path, VALID + long_body)
    found = findings(path)
    assert 'skill-length' in rules(found, Severity.WARN)
    assert 'skill-length' not in rules(found, Severity.ERROR)


def test_over_listing_cap_warns(tmp_path: Path) -> None:
    text = VALID.replace(
        'when_to_use: demo, example, trigger words\n',
        'when_to_use: ' + ', '.join(f'phrase {i}' for i in range(200)) + '\n',
    )
    found = findings(make(tmp_path, text))
    assert 'skill-budget' in rules(found, Severity.WARN)
    assert 'skill-budget' not in rules(found, Severity.ERROR)


def test_allowlisted_skill_gets_higher_cap(tmp_path: Path) -> None:
    long_body = '\n'.join(f'- line {i}' for i in range(250))
    path = make(tmp_path, VALID + long_body, name='ship')
    assert 'skill-length' not in rules(findings(path), Severity.WARN)


def test_nested_skill_md_warns(tmp_path: Path) -> None:
    top = tmp_path / 'router'
    top.mkdir()
    (top / 'SKILL.md').write_text(VALID)
    nested_dir = top / 'mode'
    nested_dir.mkdir()
    nested = nested_dir / 'SKILL.md'
    nested.write_text(VALID)
    assert 'skill-router' in rules(findings(nested), Severity.WARN)


def test_missing_notfor_warns(tmp_path: Path) -> None:
    text = VALID.replace(' NOT for real work (use other).', '')
    assert 'skill-notfor' in rules(findings(make(tmp_path, text)), Severity.WARN)


def sibling(path: Path, rel: str, text: str = 'data\n') -> Path:
    doc = path.parent / rel
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text(text)
    return doc


def test_hidden_and_ignored_siblings_are_not_orphans(tmp_path: Path) -> None:
    """A pytest cache or ignored scratch inside a skill is state, not a sibling."""
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / '.gitignore').write_text('tmp/\n')
    path = make(tmp_path, VALID)
    for name in '.pytest_cache', 'tmp':
        (path.parent / name).mkdir()
        (path.parent / name / 'README.md').write_text('# state\n')
    assert findings(path) == []


def test_pointer_to_a_file_of_another_skill(tmp_path: Path) -> None:
    other = make(tmp_path, VALID.replace('demo', 'other') + '\n- Read `deep/plan.md`.\n', 'other')
    sibling(other, 'deep/plan.md')
    path = make(
        tmp_path, VALID + '\n- `other` → `plan.md` owns it, `other` →\n  `deep/plan.md` too.\n'
    )
    assert findings(path) == []


@pytest.mark.parametrize('pointer', ['`other` → `gone.md`', '`renamed` → `plan.md`'])
def test_pointer_to_nothing(tmp_path: Path, pointer: str) -> None:
    make(tmp_path, VALID.replace('demo', 'other'), 'other')
    path = make(tmp_path, VALID + f'\n- Read {pointer}.\n')
    assert rules(findings(path), Severity.ERROR) == {'skill-pointer'}


def test_pointer_never_resolves_in_the_checkout_around_a_worktree(tmp_path: Path) -> None:
    other = make(tmp_path / 'skills', VALID.replace('demo', 'other'), 'other')
    sibling(other, 'plan.md')
    worktree = tmp_path / 'worktree'
    (worktree / 'skills').mkdir(parents=True)
    (worktree / '.git').write_text('gitdir: elsewhere\n')
    path = make(worktree / 'skills', VALID + '\n- Read `other` → `plan.md`.\n')
    assert rules(findings(path), Severity.ERROR) == {'skill-pointer'}


def test_unnamed_sibling_is_an_orphan(tmp_path: Path) -> None:
    path = make(tmp_path, VALID)
    sibling(path, 'lonely.md')
    assert 'skill-orphan' in rules(findings(path), Severity.ERROR)
    assert process(path, write=False) == 2


def test_named_sibling_is_reachable(tmp_path: Path) -> None:
    path = make(tmp_path, VALID + '\n- Read `lonely.md` for the rest.\n')
    sibling(path, 'lonely.md')
    assert findings(path) == []


def test_reachability_chains_through_a_named_sibling(tmp_path: Path) -> None:
    path = make(tmp_path, VALID + '\n- Read `index.md`.\n')
    sibling(path, 'index.md', 'See `deep/leaf.md`.\n')
    sibling(path, 'deep/leaf.md')
    assert findings(path) == []


@pytest.mark.xfail(
    reason='SKILL-LINT-PATH-TOKEN-SKIPS-SPACED-NAMES: PATH_TOKEN admits only [\\w.-] and / in a name',
    strict=True,
)
@pytest.mark.parametrize('name', ['user guide.md', 'guide(v2).md'])
def test_named_sibling_with_a_space_or_parens_is_reachable(tmp_path: Path, name: str) -> None:
    path = make(tmp_path, VALID + f'\n- Read `{name}` for the rest.\n')
    sibling(path, name)
    assert findings(path) == []


def test_path_style_reference_names_the_basename(tmp_path: Path) -> None:
    """`render.md` writes the path from its own directory, not the skill root.

    So `render/flavors/remotion.md` appears in no text and only the basename
    form, preceded by a `/`, reaches the file.
    """
    path = make(tmp_path, VALID + '\n- Read `render.md`.\n')
    sibling(path, 'render.md', 'Read `flavors/remotion.md`.\n')
    sibling(path, 'render/flavors/remotion.md')
    assert findings(path) == []


def test_longer_name_does_not_satisfy_its_suffix(tmp_path: Path) -> None:
    """`contexts.md` must not count as a reference to `ts.md`."""
    path = make(tmp_path, VALID + '\n- Read `contexts.md`.\n')
    sibling(path, 'contexts.md')
    sibling(path, 'ts.md')
    messages = [f.message for f in findings(path) if f.rule == 'skill-orphan']
    assert len(messages) == 1
    assert 'ts.md' in messages[0]


def test_claude_md_needs_no_reference(tmp_path: Path) -> None:
    """Claude Code loads a directory's CLAUDE.md itself, at any depth."""
    path = make(tmp_path, VALID)
    sibling(path, 'CLAUDE.md')
    sibling(path, 'mode/CLAUDE.md')
    assert findings(path) == []


def test_agents_md_needs_no_reference(tmp_path: Path) -> None:
    """With AGENTS.md loaded beside CLAUDE.md, a directory's AGENTS.md is not cold."""
    path = make(tmp_path, VALID)
    sibling(path, 'AGENTS.md')
    sibling(path, 'mode/AGENTS.md')
    assert findings(path) == []


def test_absolute_home_path_fails(tmp_path: Path) -> None:
    """A real account segment trips bare, with a tail, and on macOS alike."""
    for leak in '/home/devuser', '/home/devuser/src', '/Users/alice':
        path = make(tmp_path, VALID + f'\n- Run it in {leak}.\n')
        assert 'skill-local-path' in rules(check_leaks(path), Severity.ERROR), leak


def test_hooks_tree_ships_no_home_path(pytestconfig: pytest.Config) -> None:
    """hooks/ runs on other machines, so a literal home path here is the leak."""
    home = str(Path.home())
    if not LOCAL_PATH.search(home):
        pytest.skip(f'{home} is a container HOME the lint exempts')
    tree = pytestconfig.rootpath
    leaking = [
        p.relative_to(tree).as_posix()
        for pattern in ('**/*.py', '**/*.md', '**/*.sh')
        for p in sorted(tree.glob(pattern))
        if home in p.read_text()
    ]
    assert leaking == []


def test_placeholder_home_path_passes(tmp_path: Path) -> None:
    path = make(tmp_path, VALID + '\n- The slug of /home/u/app/x is -home-u-app-x.\n')
    assert check_leaks(path) == []


def test_secret_in_a_sibling_fails(tmp_path: Path) -> None:
    path = make(tmp_path, VALID + '\n- Read `creds.md`.\n')
    creds = sibling(path, 'creds.md', 'export TOKEN=sk-ant-oat01-abcdefgh\n')
    assert 'skill-secret' in rules(check_leaks(creds), Severity.ERROR)


def test_duplicate_basename_needs_a_path_form(tmp_path: Path) -> None:
    """One `README.md` mention cannot stand for two files of that name."""
    path = make(tmp_path, VALID + '\n- Each mode ships a `README.md`.\n')
    sibling(path, 'art/p5js/README.md')
    sibling(path, 'video/manim/README.md')
    messages = [f.message for f in findings(path) if f.rule == 'skill-orphan']
    assert len(messages) == 2


def test_duplicate_basename_reached_by_a_path_suffix(tmp_path: Path) -> None:
    """A suffix with a directory in it is unique, so each file is reached."""
    path = make(tmp_path, VALID + '\n- Read `p5js/README.md` and `manim/README.md`.\n')
    sibling(path, 'art/p5js/README.md')
    sibling(path, 'video/manim/README.md')
    assert findings(path) == []


def test_root_file_keeps_its_name_beside_a_deeper_namesake(tmp_path: Path) -> None:
    """`manim.md` at the root and `render/flavors/manim.md` named from `render.md`."""
    path = make(tmp_path, VALID + '\n- Read `manim.md` or `render.md`.\n')
    sibling(path, 'manim.md')
    sibling(path, 'render.md', 'Read `flavors/manim.md`.\n')
    sibling(path, 'render/flavors/manim.md')
    assert findings(path) == []


def test_deeper_path_does_not_credit_a_shallower_namesake(tmp_path: Path) -> None:
    """`flavors/manim.md` in `render.md` names `render/flavors/manim.md`, not the root `manim.md`."""
    path = make(tmp_path, VALID + '\n- Read `render.md`.\n')
    sibling(path, 'manim.md')
    sibling(path, 'render.md', 'Read `flavors/manim.md`.\n')
    sibling(path, 'render/flavors/manim.md')
    messages = [f.message for f in findings(path) if f.rule == 'skill-orphan']
    assert len(messages) == 1
    assert messages[0].startswith(str(path.parent / 'manim.md'))


def test_root_name_does_not_credit_its_deeper_namesake(tmp_path: Path) -> None:
    """`README.md` is the root file's whole path; `deep/README.md` keeps needing its directory."""
    path = make(tmp_path, VALID + '\n- Read `README.md`.\n')
    sibling(path, 'README.md')
    sibling(path, 'deep/README.md')
    messages = [f.message for f in findings(path) if f.rule == 'skill-orphan']
    assert len(messages) == 1
    assert 'deep/README.md' in messages[0]


def test_every_doc_keeps_its_own_path_as_a_form() -> None:
    """Two docs sharing every suffix are each named by their full path alone."""
    docs = {'a/x/README.md', 'b/x/README.md'}
    assert name_forms(docs) == {rel: {rel} for rel in docs}


def run_lint(*paths: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, 'skill_frontmatter_lint.py', *map(str, paths)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_leak_scan_reaches_a_doc_outside_any_skill(tmp_path: Path) -> None:
    """CLAUDE.md bans local paths in source, not only under a SKILL.md."""
    (tmp_path / 'README.md').write_text('Clone it into /home/devuser/src.\n')
    result = run_lint(tmp_path)
    assert result.returncode == 2, result
    assert 'skill-local-path' in result.stderr


def test_hidden_directories_are_not_scanned(tmp_path: Path) -> None:
    """Ignored state such as .cache/ lives in hidden directories."""
    cache = tmp_path / '.cache'
    cache.mkdir()
    (cache / '20261010.md').write_text('Edit /home/devuser/src/x.py.\n')
    assert run_lint(tmp_path).returncode == 0


def test_invalid_repository_marker_does_not_hide_a_leak(tmp_path: Path) -> None:
    (tmp_path / '.git').mkdir()
    (tmp_path / 'README.md').write_text('Clone it into /home/devuser/src.\n')
    result = run_lint(tmp_path)
    assert result.returncode == 2, result
    assert 'skill-local-path' in result.stderr


def test_invalid_git_config_remains_an_error(tmp_path: Path) -> None:
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / '.git' / 'config').write_text('[broken\n')
    with pytest.raises(subprocess.CalledProcessError) as exc:
        run_git_ls_files(tmp_path)
    assert exc.value.returncode == 128
    assert 'bad config' in exc.value.stderr


def test_git_ignored_directories_are_not_scanned(tmp_path: Path) -> None:
    """A research checkout under the ignored tmp/ is scratch, not the bundle."""
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / '.gitignore').write_text('tmp/\n/notes.md\n')
    scratch = tmp_path / 'tmp' / 'checkout'
    scratch.mkdir(parents=True)
    make(scratch, '---\nname: other\n---\n\nNo keys.\n')
    (scratch / 'notes.md').write_text('Edit /home/devuser/src/x.py.\n')
    kept = make(tmp_path, VALID)
    (tmp_path / 'notes.md').write_text('Edit /home/devuser/src/x.py.\n')
    assert skill_files([tmp_path]) == [kept]
    assert run_lint(tmp_path).returncode == 0


def test_root_inside_an_ignored_directory_is_scanned(tmp_path: Path) -> None:
    """Naming a path under the ignored tmp/ lints it rather than crashing git."""
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / '.gitignore').write_text('tmp/\n')
    scratch = tmp_path / 'tmp' / 'checkout'
    scratch.mkdir(parents=True)
    (scratch / 'notes.md').write_text('Edit /home/devuser/src/x.py.\n')
    result = run_lint(scratch)
    assert result.returncode == 2, result
    assert 'skill-local-path' in result.stderr


def test_marker_opts_a_file_out_of_the_path_rule(tmp_path: Path) -> None:
    """A doc that shows a real-looking path as the thing to strip opts out."""
    doc = tmp_path / 'README.md'
    doc.write_text('<!-- lint: allow skill-local-path -->\nStrip /home/devuser/wk/.\n')
    assert check_leaks(doc) == []


@pytest.mark.parametrize(
    'home', ['/Users/claude', '/Users/dockbox', '/home/claude', '/home/dockbox']
)
def test_leak_scan_flags_retired_container_accounts_in_active_docs(
    tmp_path: Path, home: str
) -> None:
    doc = tmp_path / 'README.md'
    doc.write_text(f'Clone it into {home}/src.\n')
    assert check_leaks(doc) != []


def test_marker_counts_only_on_a_line_of_its_own(tmp_path: Path) -> None:
    """skills/CLAUDE.md documents the marker in prose; quoting it must not disarm the file."""
    doc = tmp_path / 'README.md'
    for smuggled in (
        'Opt out with `<!-- lint: allow skill-local-path -->`.',
        '> <!-- lint: allow skill-local-path -->',
        'The <!-- lint: allow skill-local-path --> marker, mid-sentence.',
    ):
        doc.write_text(f'{smuggled}\nWork in /home/devuser/app/x.\n')
        assert 'skill-local-path' in rules(check_leaks(doc), Severity.ERROR), smuggled


def test_secret_has_no_opt_out(tmp_path: Path) -> None:
    doc = tmp_path / 'README.md'
    doc.write_text('<!-- lint: allow skill-local-path -->\nexport TOKEN=sk-ant-oat01-abcdefgh\n')
    assert 'skill-secret' in rules(check_leaks(doc), Severity.ERROR)


def test_root_changelog_preserves_exact_historical_homes(tmp_path: Path, monkeypatch) -> None:
    doc = tmp_path / 'CHANGELOG.md'
    monkeypatch.setattr('skill_frontmatter_lint.HISTORICAL_CHANGELOG', doc)
    doc.write_text('`/home/dockbox/.claude` and `/home/claude/.local/bin`.\n')
    assert check_leaks(doc) == []
    nested = tmp_path / 'tool' / 'CHANGELOG.md'
    nested.parent.mkdir()
    nested.write_text(doc.read_text())
    assert 'skill-local-path' in rules(check_leaks(nested), Severity.ERROR)


def test_root_changelog_exempts_no_other_homes_or_secrets(tmp_path: Path, monkeypatch) -> None:
    doc = tmp_path / 'CHANGELOG.md'
    monkeypatch.setattr('skill_frontmatter_lint.HISTORICAL_CHANGELOG', doc)
    for leak in (
        '/home/claude-user',
        '/home/claude.local',
        '/home/dockbox-2',
        '/home/dockbox.old',
        '/Users/dockbox',
        '/Users/claude',
        '/home/devuser',
    ):
        doc.write_text(f'Work in {leak}/src.\n')
        assert 'skill-local-path' in rules(check_leaks(doc), Severity.ERROR), leak
    doc.write_text('/home/dockbox/.claude and /home/devuser/src.\n')
    assert 'skill-local-path' in rules(check_leaks(doc), Severity.ERROR)
    doc.write_text('/home/dockbox/.claude and sk-ant-oat01-abcdefgh\n')
    assert 'skill-secret' in rules(check_leaks(doc), Severity.ERROR)


def test_sibling_path_lints_its_owning_skill(tmp_path: Path) -> None:
    """A commit touching only `deep/leaf.md` still has to reach it from SKILL.md."""
    path = make(tmp_path, VALID)
    leaf = sibling(path, 'deep/leaf.md')
    assert skill_files([leaf]) == [path]


def test_direct_sibling_lints_its_owning_skill(tmp_path: Path) -> None:
    """`skills/create/web.md` sits beside SKILL.md, not under a subdirectory."""
    path = make(tmp_path, VALID)
    web = sibling(path, 'web.md')
    assert skill_files([web]) == [path]


def test_doc_without_an_owner_lints_no_skill(tmp_path: Path) -> None:
    doc = tmp_path / 'README.md'
    doc.write_text('notes\n')
    assert skill_files([doc]) == []


def test_missing_path_fails_loud(tmp_path: Path) -> None:
    result = run_lint(tmp_path / 'nope.md')
    assert result.returncode != 0
    assert 'nope.md' in result.stderr


INDEX = (
    VALID.replace('demo', 'solve')
    + '\n## 3. Dispatch\n\n- **Languages** — `go`; `rs`: Rust,\n  Cargo\n- **Git** — `commit`\n'
)


def index_problems(tmp_path: Path, text: str) -> list[str]:
    for name in 'go', 'rs', 'commit', 'global':
        make(tmp_path, VALID.replace('demo', name), name)
    items = findings(make(tmp_path, text, 'solve'))
    return [item.message for item in items if item.rule == 'solve-index']


def test_a_complete_solve_index_passes(tmp_path: Path) -> None:
    assert index_problems(tmp_path, INDEX) == []


def test_solve_index_reports_a_missing_an_unknown_and_a_double_name(tmp_path: Path) -> None:
    messages = index_problems(tmp_path, INDEX.replace('`commit`', '`go`, `gone`'))
    assert [
        ('`commit` is not in' in m, '`gone` names no' in m, '`go` is in' in m) for m in messages
    ] == [
        (False, True, False),
        (True, False, False),
        (False, False, True),
    ]


def test_solve_index_counts_only_its_own_section(tmp_path: Path) -> None:
    moved = (
        INDEX.replace('- **Git** — `commit`', '- **Git** — `fake2`')
        + '\n## 4. Act\n\n- **Git** — `commit`\n'
    )
    messages = index_problems(tmp_path, moved)
    assert ['`fake2` names no' in messages[0], '`commit` is not in' in messages[1]] == [True, True]


def test_solve_index_rejects_unindexed_skills(tmp_path: Path) -> None:
    messages = index_problems(tmp_path, INDEX.replace('`commit`', '`commit`, `solve`, `global`'))
    assert len(messages) == 2
    assert any('`global`' in m for m in messages)
    assert any('`solve`' in m for m in messages)


def test_solve_index_ignores_skills_in_hidden_directories(tmp_path: Path) -> None:
    make(tmp_path, VALID.replace('demo', '.hidden'), '.hidden')
    assert index_problems(tmp_path, INDEX) == []
