import io
import json
import os
import time

import codex_hook
import prompt_nudge
import pytest
from prompt_nudge import main
from prompt_nudge import route_with_trigger


@pytest.fixture(autouse=True)
def state_root(tmp_path, monkeypatch):
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(tmp_path / 'state'))
    monkeypatch.setenv('HOME', str(tmp_path))


def explicit_route(prompt):
    return route_with_trigger(prompt)[0]


def run(monkeypatch, capsys, prompt, session_id='sess'):
    data = {'prompt': prompt, 'session_id': session_id, 'cwd': '.'}
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(data)))
    with pytest.raises(SystemExit):
        main()
    out = capsys.readouterr().out.strip()
    return json.loads(out)['hookSpecificOutput']['additionalContext'] if out else ''


def test_code_does_not_route_to_codex() -> None:
    assert explicit_route('write code for this') is None


@pytest.mark.parametrize(
    ('prompt', 'route'),
    [
        ('dispatch implement this change', '/dispatch'),
        ('review this with dispatch', '/dispatch'),
        ('dispatch this to Astra for a second opinion', '/dispatch'),
        ('ask codex for a second opinion', '/dispatch'),
        ('use opus for a second opinion', '/dispatch'),
        ('ask Sol for a second opinion', '/dispatch'),
        ('/neon review this plan', '/dispatch'),
        ('@helium list the call sites', '/dispatch'),
        ('/carbon audit this change', '/dispatch'),
        ('ask codex about this design', '/codex'),
        ('use claude for this task', '/claude'),
        ('ask agy about this design', '/agy'),
        ('use Antigravity for this task', '/agy'),
        ('run agy for this task', '/agy'),
        ('invoke Antigravity for this task', '/agy'),
        ('ask agy for a second opinion', '/dispatch'),
        ('ask astra about this design', '/dispatch'),
        ('use Terra for this implementation', '/dispatch'),
        ('ask Terra for a second opinion', '/dispatch'),
        ('use fable for this', '/dispatch'),
        ('/astra handle this', '/dispatch'),
        ('/fable handle this', '/dispatch'),
        ('@luna inventory these files', '/dispatch'),
        ('@terra implement this change', '/dispatch'),
        ('do this with terra', '/dispatch'),
        ('luna can map these files', '/dispatch'),
        ('let sonnet do the fix', '/dispatch'),
        ('use astra db for vectors', '/dispatch'),
        ('sonnet is a poem', '/dispatch'),
        ('/refine this with Astra', '/refine'),
        ('@review this with Sol', '/review'),
        ('/review this with Terra', '/review'),
        ('/codex implement this', '/codex'),
        ('/agy implement this', '/agy'),
        ('@agy implement this', '/agy'),
        ('/custom2/data ask codex about this', '/codex'),
        ('@2custom.md use Terra for this', '/dispatch'),
    ],
)
def test_task_provider_and_opinion_routes(prompt, route) -> None:
    assert explicit_route(prompt) == route


def test_learn_in_prose_routes_to_learn() -> None:
    assert explicit_route('learn from sessions it also does not work') == '/learn'
    assert explicit_route('learn from this session') == '/learn'


@pytest.mark.parametrize(
    'prompt',
    [
        '/ans ask codex to explain this',
        '/ans ask agy to explain this',
        '@ans ask claude to explain this',
        '/fix use Sol for this bug',
        '@fix use Terra for this bug',
        '@fix use Astra for this bug',
        '/custom-workflow dispatch this review',
        '/custom2 ask codex to explain this',
        '@custom2 use Sol for this task',
        '/2custom ask claude to explain this',
        '@2custom use Terra for this task',
    ],
)
def test_other_leading_commands_suppress_conflicting_routes(prompt) -> None:
    assert explicit_route(prompt) is None


@pytest.mark.parametrize('harness', ['claude', 'codex'])
@pytest.mark.parametrize(
    'prompt',
    [
        '/ans ask codex to explain this',
        '/custom2 ask codex to explain this',
        '@custom2 use Sol for this task',
        '/2custom ask claude to explain this',
        '@2custom use Terra for this task',
    ],
)
def test_leading_workflow_receives_no_provider_nudge(
    monkeypatch, capsys, tmp_path, harness, prompt
):
    payload = {'prompt': prompt, 'harness': harness}
    expected = prompt_nudge.SOLVE_NUDGE
    if harness == 'codex':
        payload = codex_hook.normalize(payload, 'UserPromptSubmit')
        (tmp_path / 'solve').mkdir()
        (tmp_path / 'solve' / 'SKILL.md').write_text('')
        monkeypatch.setattr(codex_hook, 'SKILLS_DIR', tmp_path)
        expected = expected.replace('/solve', '@solve')
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit):
        main()
    output = capsys.readouterr().out
    if harness == 'codex':
        output = codex_hook.translate_output(output, 'UserPromptSubmit', 'prompt_nudge')
    output = json.loads(output)
    context = output['hookSpecificOutput']['additionalContext']
    assert context == expected


def test_every_route_names_a_bundled_skill(pytestconfig) -> None:
    skills = pytestconfig.rootpath / '..' / 'skills'
    targets = {
        *prompt_nudge.SKILL_KEYWORDS.values(),
        *(route for _, route in prompt_nudge.MODEL_PATTERNS),
        explicit_route('ask codex about this design'),
        explicit_route('ask claude about this design'),
        explicit_route('ask agy about this design'),
    }
    missing = [
        target
        for target in targets
        if not (target and (skills / target.removeprefix('/') / 'SKILL.md').is_file())
    ]
    assert not missing


@pytest.mark.parametrize(
    'prompt',
    [
        'use SOL as collateral on the perp',
        'run sol through the swap simulator',
        'ls /sol/data',
        'cd /astra',
        '/astra/data contains vectors',
        '/codex/data contains files',
        '/agy/data contains files',
        'cd /claude',
        '/terra/data contains files',
        'sol configuration',
        'replace the neon sign colors',
        'carbon copy the list',
    ],
)
def test_model_like_names_and_paths_do_not_route(prompt) -> None:
    assert explicit_route(prompt) is None


@pytest.mark.parametrize('harness', ['claude', 'codex'])
@pytest.mark.parametrize(
    ('prompt', 'route'),
    [
        ('dispatch a fresh review using Sol high', '/dispatch'),
        ('use Terra for this implementation', '/dispatch'),
        ('ask codex for a second opinion', '/dispatch'),
        ('/refine the entire change with Astra', '/refine'),
    ],
)
def test_both_harnesses_receive_the_requested_workflow(monkeypatch, capsys, harness, prompt, route):
    payload = {'prompt': prompt, 'harness': harness, 'session_id': 'route-fixture'}
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit):
        main()
    output = json.loads(capsys.readouterr().out)
    context = output['hookSpecificOutput']['additionalContext']
    assert f'info: Invoke {route} (the prompt says ' in context
    assert 'the current Codex session' not in context


def test_continue_routes_to_continue_skill() -> None:
    assert explicit_route('continue') == '/continue'
    assert explicit_route('cont') == '/continue'
    assert explicit_route('pick up where we left off') is None


@pytest.mark.parametrize(
    'word',
    [
        'ceo',
        'cto',
        'eval',
        'novice',
        'pentest',
        'roi',
        'usability',
        'walkthrough',
    ],
)
def test_eval_lens_words_route_to_eval(word) -> None:
    assert explicit_route(f'run a {word} pass on the dashboard') == '/eval'


def test_interface_words_route_to_ui() -> None:
    assert explicit_route('think about the ux of the dashboard') == '/ui'
    assert explicit_route('the ui has too many badges') == '/ui'
    assert explicit_route('run a ui design audit on the dashboard') == '/eval'
    assert explicit_route('do an adversarial UX walkthrough') == '/eval'
    assert explicit_route('audit the ux of the dashboard') == '/eval'
    assert explicit_route('ask codex for a ui review') == '/codex'
    assert explicit_route('review the ui PR') == '/review'
    assert explicit_route('code review of the ui') == '/review'
    assert explicit_route('ui code review') == '/review'
    assert explicit_route('review the UI changes in this PR') == '/review'
    assert explicit_route('refine the pr review comments') == '/refine'
    assert explicit_route('refine the UI review comments') == '/refine'
    assert explicit_route('commit the UI audit fixes') == '/commit'
    assert explicit_route('ui eval') == '/eval'
    assert explicit_route('ui usability') == '/eval'
    assert explicit_route('ui pentest') == '/eval'
    assert explicit_route('evaluation of the ui') == '/eval'


def test_grill_routes_to_grill_me() -> None:
    for prompt in ('grill me on this plan', 'grill this design'):
        assert explicit_route(prompt) == '/grill-me', prompt


def test_ship_phrasings_route_to_ship() -> None:
    for prompt in ('ship this', 'ship it', "let's ship", 'and ship it'):
        assert explicit_route(prompt) == '/ship', prompt


def test_commit_routes_to_commit() -> None:
    assert explicit_route('commit this') == '/commit'


@pytest.mark.parametrize(
    'prompt',
    [
        'fix the failing test',
        'design the schema',
        'create a config file',
        'run it in the background',
        'add the security headers',
        'draft the email',
        'the inline comment is wrong',
    ],
)
def test_plain_verbs_do_not_route(prompt) -> None:
    assert explicit_route(prompt) is None


def test_continuation_without_a_route_is_silent(monkeypatch, capsys) -> None:
    run(monkeypatch, capsys, 'add a health endpoint')
    assert run(monkeypatch, capsys, 'now wire it into main') == ''


def test_output_reaches_the_model(monkeypatch, capsys) -> None:
    # Only hookSpecificOutput.additionalContext is added to the model's context;
    # systemMessage is rendered for the user alone.
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps({'prompt': 'ship it'})))
    with pytest.raises(SystemExit):
        main()
    out = json.loads(capsys.readouterr().out)
    assert 'systemMessage' not in out
    assert out['hookSpecificOutput']['hookEventName'] == 'UserPromptSubmit'
    assert 'info: Invoke /ship (the prompt says ' in out['hookSpecificOutput']['additionalContext']


def test_first_prompt_nudges_solve(monkeypatch, capsys) -> None:
    assert prompt_nudge.SOLVE_NUDGE in run(monkeypatch, capsys, 'add a health endpoint')


def test_continuation_does_not_nudge_solve(monkeypatch, capsys) -> None:
    run(monkeypatch, capsys, 'add a health endpoint')
    assert prompt_nudge.SOLVE_NUDGE not in run(monkeypatch, capsys, 'now wire it into main')


def test_solve_nudge_precedes_route_on_first_prompt(monkeypatch, capsys) -> None:
    text = run(monkeypatch, capsys, 'ship this feature')
    assert text.startswith(prompt_nudge.SOLVE_NUDGE)
    assert '/ship' in text


def test_explicit_solve_prompt_is_not_nudged(monkeypatch, capsys) -> None:
    # User already invoked /solve: no nudge, and first-prompt status is still
    # consumed so the next prompt is a silent continuation.
    assert prompt_nudge.SOLVE_NUDGE not in run(monkeypatch, capsys, '/solve this request')
    assert prompt_nudge.SOLVE_NUDGE not in run(monkeypatch, capsys, 'now do the work')


def test_empty_prompt_is_not_consumed(monkeypatch, capsys) -> None:
    # A whitespace payload is not a task: no nudge, and it does not burn the
    # session's first-prompt status.
    assert prompt_nudge.SOLVE_NUDGE not in run(monkeypatch, capsys, '   ')
    assert prompt_nudge.SOLVE_NUDGE in run(monkeypatch, capsys, 'add a feature')


def test_meta_first_prompt_is_transparent(monkeypatch, capsys) -> None:
    # A hook-debugging prompt is skipped without consuming first-prompt status;
    # the next real prompt still gets the solve nudge.
    assert prompt_nudge.SOLVE_NUDGE not in run(monkeypatch, capsys, 'debug the hook')
    assert prompt_nudge.SOLVE_NUDGE in run(monkeypatch, capsys, 'add a feature')


def test_nudge_is_keyed_by_session_not_cwd(monkeypatch, capsys) -> None:
    run(monkeypatch, capsys, 'add a feature', session_id='a')
    assert prompt_nudge.SOLVE_NUDGE in run(monkeypatch, capsys, 'add a feature', session_id='b')


def age_previous_prompt(session_id='sess', minutes=prompt_nudge.IDLE_MINUTES + 1) -> None:
    marker = prompt_nudge.session_state('solve-nudge', session_id)
    old = time.time() - minutes * 60
    os.utime(marker, (old, old))


def test_prompt_after_idle_gap_nudges_solve(monkeypatch, capsys) -> None:
    run(monkeypatch, capsys, 'add a health endpoint')
    age_previous_prompt()
    text = run(monkeypatch, capsys, 'study this library, could we use it?')
    assert prompt_nudge.IDLE_NUDGE in text
    assert prompt_nudge.SOLVE_NUDGE not in text


def test_prompt_within_the_gap_is_silent(monkeypatch, capsys) -> None:
    run(monkeypatch, capsys, 'add a health endpoint')
    age_previous_prompt(minutes=prompt_nudge.IDLE_MINUTES - 1)
    assert prompt_nudge.IDLE_NUDGE not in run(
        monkeypatch, capsys, 'study this library, could we use it?'
    )


@pytest.mark.parametrize(
    'prompt',
    [
        'cont and fin',
        'commit this',
        '/goal finish the migration',
        'This session is being continued from a previous conversation that ran out of context.',
    ],
)
def test_routed_prompt_after_idle_gap_is_silent(monkeypatch, capsys, prompt) -> None:
    run(monkeypatch, capsys, 'add a health endpoint')
    age_previous_prompt()
    assert prompt_nudge.IDLE_NUDGE not in run(monkeypatch, capsys, prompt)


def test_every_prompt_restamps_the_gap(monkeypatch, capsys) -> None:
    # A routed "cont" is silent but still the previous prompt: a task-shaped
    # prompt one minute after it is inside the gap.
    run(monkeypatch, capsys, 'add a health endpoint')
    age_previous_prompt()
    run(monkeypatch, capsys, 'cont')
    assert prompt_nudge.IDLE_NUDGE not in run(monkeypatch, capsys, 'now study this library')


def run_subagent_start(monkeypatch, capsys, agent_type, session_id='sess'):
    data = {
        'hook_event_name': 'SubagentStart',
        'session_id': session_id,
        'agent_id': 'agent-1',
        'agent_type': agent_type,
    }
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(data)))
    with pytest.raises(SystemExit):
        main()
    out = capsys.readouterr().out.strip()
    return json.loads(out) if out else None


def test_subagent_start_nudges_solve(monkeypatch, capsys) -> None:
    out = run_subagent_start(monkeypatch, capsys, 'sonnet')
    assert out['hookSpecificOutput']['hookEventName'] == 'SubagentStart'
    assert out['hookSpecificOutput']['additionalContext'] == prompt_nudge.SUBAGENT_NUDGE


def test_subagent_start_does_not_consume_the_parent_first_prompt(monkeypatch, capsys) -> None:
    # The payload carries the parent's session id.
    run_subagent_start(monkeypatch, capsys, 'sonnet')
    assert prompt_nudge.SOLVE_NUDGE in run(monkeypatch, capsys, 'add a feature')


def test_harness_agent_start_is_silent(monkeypatch, capsys) -> None:
    assert run_subagent_start(monkeypatch, capsys, 'Explore') is None


def test_route_names_the_text_that_triggered_it() -> None:
    assert route_with_trigger('do this with terra') == ('/dispatch', 'terra')
    assert route_with_trigger('cd /astra') == (None, None)


def select_caveman(tmp_path):
    (tmp_path / '.claude').mkdir()
    (tmp_path / '.claude' / 'settings.json').write_text('{"outputStyle": "caveman"}')


def test_caveman_style_adds_the_caveman_line_to_every_prompt(monkeypatch, capsys, tmp_path) -> None:
    select_caveman(tmp_path)
    run(monkeypatch, capsys, 'add a health endpoint')
    assert run(monkeypatch, capsys, 'now wire it into main') == prompt_nudge.CAVEMAN_NUDGE


def test_other_style_gets_no_caveman_line(monkeypatch, capsys, tmp_path) -> None:
    (tmp_path / '.claude').mkdir()
    (tmp_path / '.claude' / 'settings.json').write_text('{"outputStyle": "default"}')
    run(monkeypatch, capsys, 'add a health endpoint')
    assert prompt_nudge.CAVEMAN_NUDGE not in run(monkeypatch, capsys, 'now wire it into main')


@pytest.mark.parametrize('prompt', ['now wire it into main', 'fix the stop hook'])
@pytest.mark.parametrize('installed', [True, False])
def test_codex_caveman_line_follows_the_bridged_style(
    monkeypatch, capsys, tmp_path, prompt, installed
) -> None:
    styles = tmp_path / '.claude' / 'output-styles'
    styles.mkdir(parents=True)
    (tmp_path / '.claude' / 'settings.json').write_text('{"outputStyle": "default"}')
    if installed:
        (styles / 'caveman.md').write_text('Shared style')
    data = codex_hook.normalize({'prompt': prompt, 'session_id': 's'}, 'UserPromptSubmit')
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(data)))
    with pytest.raises(SystemExit):
        main()
    out = capsys.readouterr().out.strip()
    translated = codex_hook.translate_output(out, 'UserPromptSubmit', 'prompt_nudge')
    text = json.loads(translated)['hookSpecificOutput']['additionalContext'] if out else ''
    assert (prompt_nudge.CAVEMAN_NUDGE in text) is installed
    if installed and prompt == 'fix the stop hook':
        assert text == prompt_nudge.CAVEMAN_NUDGE


def test_codex_reaches_the_skill_without_an_output_style(pytestconfig) -> None:
    root = pytestconfig.rootpath / '..'
    agents = (root / 'codex' / 'AGENTS.md').read_text()
    skill = (root / 'skills' / 'caveman' / 'SKILL.md').read_text()
    hook_output = {
        'hookSpecificOutput': {
            'hookEventName': 'UserPromptSubmit',
            'additionalContext': prompt_nudge.CAVEMAN_NUDGE,
        }
    }
    translated = codex_hook.translate_output(
        json.dumps(hook_output), 'UserPromptSubmit', 'prompt_nudge'
    )
    context = json.loads(translated)['hookSpecificOutput']['additionalContext']
    assert context == prompt_nudge.CAVEMAN_NUDGE
    assert 'Skill tool' not in context
    assert '`caveman` skill' in agents
    assert '`~/.claude/output-styles/caveman.md` exists' in agents
    assert skill.startswith('---\nname: caveman\ndescription: ')


def test_caveman_line_and_style_point_at_the_skill_that_holds_the_rules(pytestconfig) -> None:
    root = pytestconfig.rootpath / '..'
    skill = (root / 'skills' / 'caveman' / 'SKILL.md').read_text()
    style = (root / 'output-styles' / 'caveman.md').read_text()
    assert 'name: caveman\n' in skill
    assert '## Budget' in skill
    assert 'caveman skill' in prompt_nudge.CAVEMAN_NUDGE
    assert '`caveman` skill' in style
    assert '## ' not in style


def test_caveman_line_follows_the_other_nudges(monkeypatch, capsys, tmp_path) -> None:
    select_caveman(tmp_path)
    text = run(monkeypatch, capsys, 'ship this feature')
    assert text.startswith(prompt_nudge.SOLVE_NUDGE)
    assert '/ship' in text
    assert text.endswith(prompt_nudge.CAVEMAN_NUDGE)


def test_meta_prompt_gets_only_the_caveman_line(monkeypatch, capsys, tmp_path) -> None:
    select_caveman(tmp_path)
    assert run(monkeypatch, capsys, 'fix the stop hook') == prompt_nudge.CAVEMAN_NUDGE


def test_malformed_settings_give_no_caveman_line(monkeypatch, capsys, tmp_path) -> None:
    (tmp_path / '.claude').mkdir()
    (tmp_path / '.claude' / 'settings.json').write_text('[')
    run(monkeypatch, capsys, 'add a health endpoint')
    assert prompt_nudge.CAVEMAN_NUDGE not in run(monkeypatch, capsys, 'now wire it into main')


def test_mobile_screen_names_its_ceiling_in_the_caveman_line(monkeypatch, capsys, tmp_path) -> None:
    select_caveman(tmp_path)
    monkeypatch.setenv('CAVEMAN_SCREEN', 'mobile')
    run(monkeypatch, capsys, 'add a health endpoint')
    line = run(monkeypatch, capsys, 'now wire it into main')
    assert line == f'{prompt_nudge.CAVEMAN_NUDGE} Screen: mobile, ≤50 words and ≤6 lines.'
    assert len(line) <= 120


def test_caveman_line_is_one_short_pointer() -> None:
    assert '\n' not in prompt_nudge.CAVEMAN_NUDGE
    assert len(prompt_nudge.CAVEMAN_NUDGE) <= 120


def test_adapter_harness_takes_style_file_caveman_branch(monkeypatch, capsys, tmp_path) -> None:
    styles = tmp_path / '.claude' / 'output-styles'
    styles.mkdir(parents=True)
    (styles / 'caveman.md').write_text('')
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('KRONAEL_HOOK_STATE', str(tmp_path / 'state'))
    payload = {'prompt': '/ans explain this', 'harness': 'agy', 'session_id': 's'}
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit):
        main()
    context = json.loads(capsys.readouterr().out)['hookSpecificOutput']['additionalContext']
    assert prompt_nudge.CAVEMAN_NUDGE in context
