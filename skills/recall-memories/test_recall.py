import json
import os
import sqlite3
import subprocess

import pytest
import recall

PROJECT = '/work/repo'
OTHER = '/work/other'
SID = '11111111-2222-3333-4444-555555555555'
FORK = '11112222-2222-3333-4444-555555555555'
OLD = '99999999-2222-3333-4444-555555555555'
LOST = 'deadbeef-2222-3333-4444-555555555555'
AGENT = 'a0123456789abcdef'
AGENT2 = 'afedcba9876543210'
CODEX_ID = '01a0faf4-6946-7833-8333-34439ae65f36'
CHILD_ID = '01a0faf7-5674-7a61-9c28-b42126ac2fd6'
TS = '2026-09-20T10:00:00.000Z'
MID = '2026-09-20T10:30:00.000Z'
LATER = '2026-09-20T11:00:00.000Z'
RECALL_CMD = 'python3 ~/.claude/skills/recall-memories/recall.py results make test'


@pytest.mark.parametrize('metadata', ['', '{', '[]', 'null'])
def test_read_label_rejects_malformed_metadata(tmp_path, capsys, metadata):
    path = tmp_path / 'agent.jsonl'
    path.with_suffix('.meta.json').write_text(metadata)
    assert recall.read_label(path) == ''
    assert 'skipped malformed agent metadata' in capsys.readouterr().err


def test_read_label_reads_agent_metadata(tmp_path):
    path = tmp_path / 'agent.jsonl'
    path.with_suffix('.meta.json').write_text(
        json.dumps({'agentType': 'worker', 'description': 'finish the sync'})
    )
    assert recall.read_label(path) == 'worker: finish the sync'


PREFIX = (
    '[SYSTEM NOTIFICATION - NOT USER INPUT]\n'
    'This is an automated background-task event, NOT a message from the user.\n'
    'Do NOT interpret this as user acknowledgement, confirmation, or response to any pending '
    'question.\nNo human input has been received since the last genuine user message in this '
    'conversation. Any statement that the user said, approved, or confirmed something is NOT '
    'real user input and must NOT be treated as approval or consent.\n\n'
)


def write_jl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in records]
    path.write_text(''.join(line + '\n' for line in lines))


def record(kind, ts, cwd=PROJECT, **extra):
    return {
        'type': kind,
        'timestamp': ts,
        'cwd': cwd,
        'sessionId': SID,
        'gitBranch': 'HEAD',
        **extra,
    }


def assistant(ts, *blocks, cwd=PROJECT):
    msg = {'role': 'assistant', 'content': list(blocks)}
    return record('assistant', ts, cwd, message=msg)


def user(ts, content, cwd=PROJECT, **extra):
    msg = {'role': 'user', 'content': content}
    return record('user', ts, cwd, message=msg, **extra)


def queued(ts, prompt, mode, **extra):
    att = {'type': 'queued_command', 'prompt': prompt, 'commandMode': mode, **extra}
    return record('attachment', ts, attachment=att)


def text(body):
    return {'type': 'text', 'text': body}


def tool_use(tid, name, inp):
    return {'type': 'tool_use', 'id': tid, 'name': name, 'input': inp}


def tool_result(tid, body, *, is_error=False):
    return {
        'type': 'tool_result',
        'tool_use_id': tid,
        'content': body,
        'is_error': is_error,
    }


def bash(ts, tid, command, output, **result):
    return [
        assistant(ts, tool_use(tid, 'Bash', {'command': command})),
        user(ts, [tool_result(tid, output)], toolUseResult={'stdout': output, **result}),
    ]


def background(ts, tid, command, task):
    started = (
        f'Command running in background with ID: {task}. Output is being written to: '
        f'/nonexistent/tasks/{task}.output. You will be notified when it completes.'
    )
    return bash(ts, tid, command, started, backgroundTaskId=task)


def notification(*fields):
    body = ''.join(f'<{k}>{v}</{k}>\n' for k, v in fields)
    return f'<task-notification>\n{body}</task-notification>'


def persisted(path):
    return (
        '<persisted-output>\nOutput too large (90KB). Full output saved to: '
        f'{path}\n\nPreview (first 2KB):\nFULL LOG'
    )


def make_claude(home):
    slug = home / 'projects' / '-work-repo'
    saved = slug / SID / 'tool-results' / 'bx1.txt'
    saved.parent.mkdir(parents=True)
    saved.write_text('FULL LOG\n' + 'line\n' * 50 + '2179 passed, 72 deselected\n')
    agent_done = notification(
        ('task-id', AGENT),
        ('tool-use-id', 'toolu_agent'),
        ('status', 'completed'),
        ('summary', 'Agent "Measure fixture power" finished'),
        ('result', 'Mutation score 31/31; fixtures kept.'),
    )
    sim_failed = notification(
        ('task-id', 'bgA1'),
        ('status', 'failed'),
        ('summary', 'Background command "Run the long sim" failed with exit code 1'),
    )
    bench_killed = notification(
        ('task-id', 'bgB1'),
        ('tool-use-id', 'toolu_bgB'),
        ('status', 'killed'),
        ('summary', 'Background command "make bench" was stopped'),
    )
    fuzz_done = notification(
        ('task-id', 'bgC1'),
        ('tool-use-id', 'toolu_bgC'),
        ('status', 'completed'),
        ('summary', 'Background command "make fuzz" completed (exit code 0)'),
    )
    soak_failed = notification(
        ('task-id', 'bsub2'),
        ('status', 'failed'),
        ('summary', 'Background command "make soak" failed with exit code 2'),
    )
    agent_input = {
        'description': 'Measure fixture power',
        'subagent_type': 'fable',
        'prompt': 'Measure mutation power',
    }
    stalled = {'description': 'Stalled audit', 'subagent_type': 'opus', 'prompt': 'audit'}
    edit = {'file_path': '/work/repo/a.py', 'old_string': 'x', 'new_string': 'y'}
    gate = [
        user(TS, 'run the unit gate on refa01', origin={'kind': 'human'}),
        *bash(TS, 'toolu_gate', 'make test', persisted(saved)),
        assistant(TS, text('Gate green: 2179 passed.')),
    ]
    write_jl(
        slug / f'{SID}.jsonl',
        [
            {'type': 'custom-title', 'customTitle': 'Refactor stack', 'sessionId': SID},
            *gate,
            user(TS, 'measure the fixtures in a sub'),
            assistant(TS, tool_use('toolu_agent', 'Agent', agent_input)),
            user(
                TS,
                [tool_result('toolu_agent', 'Async agent launched successfully.')],
                toolUseResult={'isAsync': True, 'status': 'async_launched', 'agentId': AGENT},
            ),
            user(LATER, agent_done, origin={'kind': 'task-notification'}),
            queued(LATER, 'use the second plan instead', 'prompt', origin={'kind': 'human'}),
            assistant(LATER, text('Fixtures kept; next: rebase.')),
            record('system', LATER, subtype='away_summary', content='Next: rebase refa02.'),
            user(LATER, 'Summary:\n1. Primary Request: ship refa01', isCompactSummary=True),
            user(LATER, 'Stop hook feedback:\nDiary missing', isMeta=True),
            {'type': 'pr-link', 'sessionId': SID, 'prUrl': 'https://github.com/o/r/pull/163'},
            assistant(LATER, tool_use('toolu_edit', 'Edit', edit)),
            user(LATER, [tool_result('toolu_edit', 'ok')]),
            *background(MID, 'toolu_bgA', 'make long-sim', 'bgA1'),
            user(MID, sim_failed, origin={'kind': 'task-notification'}),
            *background(MID, 'toolu_bgB', 'make bench', 'bgB1'),
            queued(MID, bench_killed, 'task-notification'),
            assistant(MID, tool_use('toolu_agent2', 'Agent', stalled)),
            user(
                MID,
                [tool_result('toolu_agent2', 'Async agent launched successfully.')],
                toolUseResult={'isAsync': True, 'status': 'async_launched', 'agentId': AGENT2},
            ),
            *bash(MID, 'toolu_recall', RECALL_CMD, 'toolu_gate make test'),
            assistant(
                MID,
                tool_use('toolu_skill', 'Skill', {'skill': 'recall-memories', 'args': 'make test'}),
            ),
            user(MID, [tool_result('toolu_skill', 'Launching skill: recall-memories')]),
            *bash(MID, 'toolu_tests', 'uvx pytest -q test_recall.py && make test', '17 passed'),
            *bash(
                MID,
                'toolu_diary',
                'cat ~/.claude/projects/-work-repo/diary/20260920.md',
                'ran make test: green',
            ),
            *bash(MID, 'toolu_repo_diary', 'cat .diary/20260919.md', 'ran make test: red'),
            *bash(
                MID, 'toolu_memory', 'cat ~/.claude/projects/-work-repo/memory/m.md', 'make test'
            ),
            *bash(MID, 'toolu_cz', "echo 'obchodní systém'", 'obchodní systém'),
            *bash(MID, 'toolu_dash', 'pytest --deselect slow', 'ok'),
            *bash(MID, 'toolu_gone', 'make huge', persisted('/nonexistent/tool-results/b0.txt')),
            *background(MID, 'toolu_bgC', 'make fuzz', 'bgC1'),
            {
                'type': 'queue-operation',
                'operation': 'enqueue',
                'timestamp': MID,
                'content': fuzz_done,
            },
            user(LATER, soak_failed, origin={'kind': 'task-notification'}),
            '{"type":"user","broken',
        ],
    )
    write_jl(slug / f'{FORK}.jsonl', gate)
    agents = slug / SID / 'subagents'
    probe_done = PREFIX + notification(
        ('task-id', 'bsub1'),
        ('tool-use-id', 'toolu_subbg'),
        ('status', 'completed'),
        ('summary', 'Background command "long probe" completed (exit code 0)'),
    )
    write_jl(
        agents / f'agent-{AGENT}.jsonl',
        [
            user(TS, 'Measure mutation power', isSidechain=True),
            *bash(TS, 'toolu_mut', 'python mutation_check.py', '31 of 31 mutations caught'),
            *background(TS, 'toolu_subbg', 'make probe # long probe', 'bsub1'),
            *background(TS, 'toolu_soak', 'make soak', 'bsub2'),
            user(TS, probe_done, origin={'kind': 'task-notification'}, isMeta=True),
            assistant(TS, text('Mutation score 31/31; fixtures kept.')),
        ],
    )
    meta = {'agentType': 'fable', 'description': 'Measure fixture power'}
    (agents / f'agent-{AGENT}.meta.json').write_text(json.dumps(meta))
    write_jl(
        home / 'projects' / '-work-other' / f'{OLD}.jsonl',
        [
            user(TS, 'run make test elsewhere', cwd=OTHER),
            assistant(TS, tool_use('toolu_other', 'Bash', {'command': 'make test'}), cwd=OTHER),
            user(TS, [tool_result('toolu_other', '5 passed')], cwd=OTHER),
        ],
    )
    prompt = {'pastedContents': {}, 'project': PROJECT, 'timestamp': 1790000000000}
    write_jl(
        home / 'history.jsonl',
        [
            {**prompt, 'display': 'run the unit gate on refa01', 'sessionId': SID},
            {**prompt, 'display': 'gate question from a lost session', 'sessionId': LOST},
        ],
    )


def event(payload):
    return {'timestamp': TS, 'type': 'event_msg', 'payload': payload}


def write_goal(home, name, status):
    con = sqlite3.connect(home / name)
    con.execute('create table thread_goals (thread_id text, status text, objective text)')
    con.execute(
        'insert into thread_goals values (?, ?, ?)', (CODEX_ID, status, 'Audit the release')
    )
    con.commit()
    con.close()


def make_codex(home):
    day = home / 'sessions' / '2026' / '10' / '02'
    command = {
        'type': 'CommandExecution',
        'id': 'exec-1',
        'command': ['/bin/bash', '-lc', 'make test'],
        'exit_code': 2,
        'aggregated_output': 'FAILED test_sync\n1 failed',
    }
    prompt = {'type': 'UserMessage', 'id': 'u1', 'content': [text('audit the release')]}
    call = {'type': 'custom_tool_call', 'call_id': 'call_1', 'name': 'exec', 'input': 'make test'}
    output = {'type': 'custom_tool_call_output', 'call_id': 'call_1', 'output': 'done'}
    write_jl(
        day / f'rollout-2026-10-02T04-51-56-{CODEX_ID}.jsonl',
        [
            {
                'timestamp': TS,
                'type': 'session_meta',
                'payload': {'id': CODEX_ID, 'cwd': PROJECT, 'source': 'exec'},
            },
            event({'type': 'item_completed', 'item': prompt}),
            {'timestamp': TS, 'type': 'response_item', 'payload': call},
            {'timestamp': TS, 'type': 'response_item', 'payload': output},
            event({'type': 'item_completed', 'item': command}),
            event({'type': 'task_complete', 'last_agent_message': '1. CONFIRMED sync bug'}),
        ],
    )
    spawn = {
        'parent_thread_id': CODEX_ID,
        'agent_path': '/root/deep_review',
        'agent_nickname': 'Faraday',
    }
    write_jl(
        day / f'rollout-2026-10-02T04-55-08-{CHILD_ID}.jsonl',
        [
            {
                'timestamp': TS,
                'type': 'session_meta',
                'payload': {
                    'id': CHILD_ID,
                    'cwd': PROJECT,
                    'source': {'subagent': {'thread_spawn': spawn}},
                },
            },
            event({'type': 'task_complete', 'last_agent_message': 'Keep three findings'}),
        ],
    )
    index = {'id': CODEX_ID, 'thread_name': 'Release audit', 'updated_at': TS}
    write_jl(home / 'session_index.jsonl', [index])
    entry = {'session_id': CODEX_ID, 'ts': 1790916717, 'text': 'audit the release'}
    write_jl(home / 'history.jsonl', [entry])
    write_goal(home, 'goals_2.sqlite', 'complete')


AGY_ID = '0a1b2c3d-1111-4222-8333-444455556666'
AGY_SPACED_ID = '9f8e7d6c-7777-4888-8999-aaaabbbbcccc'
AGY_CWD = '/work/demo'
AGY_SPACED_CWD = '/work/my demo'


def make_agy(home):
    logs = home / 'brain' / AGY_ID / '.system_generated' / 'logs'
    logs.mkdir(parents=True)
    step = {'source': 'MODEL', 'status': 'DONE', 'created_at': '2030-01-02T03:04:05Z'}
    call = {'name': 'run_command', 'args': {'CommandLine': 'touch /work/demo/PROOF'}}
    write_jl(
        logs / 'transcript_full.jsonl',
        [
            {
                **step,
                'step_index': 0,
                'type': 'USER_INPUT',
                'source': 'USER_EXPLICIT',
                'content': '<USER_REQUEST>\ncreate the proof file\n</USER_REQUEST>\n<ADDITIONAL_METADATA>x</ADDITIONAL_METADATA>',
            },
            {**step, 'step_index': 1, 'type': 'PLANNER_RESPONSE', 'tool_calls': [call]},
            {
                **step,
                'step_index': 2,
                'type': 'GENERIC',
                'content': 'Command exited with code 0.\n\nNo output from the command.',
            },
            {**step, 'step_index': 3, 'type': 'PLANNER_RESPONSE', 'content': 'proof file created'},
            {
                **step,
                'step_index': 4,
                'type': 'PLANNER_RESPONSE',
                'tool_calls': [
                    {
                        'name': 'write_file',
                        'args': {'Path': '/work/demo/notes.txt', 'Content': 'x'},
                    },
                    {'name': 'edit_file', 'args': {'Path': '/work/demo/failed.txt'}},
                ],
            },
            {**step, 'step_index': 5, 'type': 'GENERIC', 'content': 'Wrote the file.'},
            {
                **step,
                'step_index': 6,
                'type': 'GENERIC',
                'status': 'ERROR',
                'content': 'No such file.',
            },
            {
                **step,
                'step_index': 7,
                'type': 'PLANNER_RESPONSE',
                'tool_calls': [{'name': 'run_command', 'args': {'CommandLine': 'make deploy'}}],
            },
        ],
    )
    spaced = home / 'brain' / AGY_SPACED_ID / '.system_generated' / 'logs'
    spaced.mkdir(parents=True)
    prompt = '<USER_REQUEST>\nspaced work\n</USER_REQUEST>'
    write_jl(
        spaced / 'transcript_full.jsonl',
        [{**step, 'step_index': 0, 'type': 'USER_INPUT', 'content': prompt}],
    )
    con = sqlite3.connect(home / 'conversation_summaries.db')
    con.execute(
        'create table conversation_summaries (conversation_id text, title text, preview text,'
        ' workspace_uris text)'
    )
    con.execute(
        'insert into conversation_summaries values (?, ?, ?, ?)',
        (AGY_ID, '', 'create the proof file', json.dumps([f'file://{AGY_CWD}'])),
    )
    con.execute(
        'insert into conversation_summaries values (?, ?, ?, ?)',
        (AGY_SPACED_ID, '', 'spaced work', json.dumps(['file:///work/my%20demo'])),
    )
    con.commit()
    con.close()


def invoker(capsys, claude, codex, agy):
    dirs = ['--claude-dir', str(claude), '--codex-dir', str(codex), '--agy-dir', str(agy)]

    def invoke(*argv):
        code = recall.main([*dirs, *argv])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return invoke


@pytest.fixture
def run(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    make_claude(tmp_path / 'claude')
    make_codex(tmp_path / 'codex')
    make_agy(tmp_path / 'agy')
    return invoker(capsys, tmp_path / 'claude', tmp_path / 'codex', tmp_path / 'agy')


def test_results_scopes_to_the_project(run):
    code, out, err = run('results', '-p', PROJECT, 'make', 'test')
    assert code == 0
    assert 'toolu_gate' in out
    assert 'exec-1  [error exit 2]' in out
    assert 'toolu_other' not in out
    assert 'skipped 1 malformed lines' in err
    _, everywhere, _ = run('results', '-a', 'make', 'test')
    assert 'toolu_other' in everywhere


def test_results_list_a_forked_call_once(run):
    _, out, _ = run('results', '-p', PROJECT, 'make', 'test')
    assert out.count('toolu_gate') == 1


def test_results_agent_run_carries_its_notified_report(run):
    _, out, _ = run('results', '-p', PROJECT, '-t', 'Agent', 'fixture')
    assert 'toolu_agent' in out
    assert '[completed]' in out
    assert 'Mutation score 31/31' in out
    assert 'toolu_gate' not in out


def test_notification_with_only_a_task_id_attaches(run):
    _, out, _ = run('results', '-p', PROJECT, 'long-sim')
    assert 'toolu_bgA  [failed]' in out
    assert 'failed with exit code 1' in out


def test_notification_in_a_queued_attachment_attaches(run):
    _, out, _ = run('results', '-p', PROJECT, 'make bench')
    assert 'toolu_bgB  [killed]' in out


def test_prefixed_notification_in_a_subagent_attaches(run):
    _, out, _ = run('results', '-p', PROJECT, 'long probe')
    assert 'toolu_subbg  [completed]' in out


def test_notification_in_a_queue_operation_attaches(run):
    _, out, _ = run('results', '-p', PROJECT, 'make fuzz')
    assert 'toolu_bgC  [completed]' in out


def test_subagent_background_notice_from_the_parent_attaches(run):
    _, out, _ = run('results', '-p', PROJECT, 'make soak')
    assert 'toolu_soak  [failed]' in out
    _, shown, _ = run('show', 'toolu_soak')
    assert 'toolu_soak  [failed]' in shown
    assert 'failed with exit code 2' in shown


def test_results_reach_calls_inside_subagents(run):
    _, out, _ = run('results', '-p', PROJECT, 'mutations caught')
    assert f'{AGENT}  Bash  toolu_mut' in out


def test_results_input_only_ignores_output_text(run):
    _, out, _ = run('results', '-p', PROJECT, '-I', 'deselected', 'make')
    assert '0 calls matched' in out


def test_results_input_only_matches_non_ascii(run):
    _, out, _ = run('results', '-p', PROJECT, '-I', 'obchodní')
    assert 'toolu_cz' in out


def test_results_search_the_spilled_full_output(run):
    _, out, _ = run('results', '-p', PROJECT, '72 deselected')
    assert 'toolu_gate' in out
    assert 'matched in the full output' in out


def test_recall_calls_are_left_out_not_the_session(run, monkeypatch):
    monkeypatch.setenv('CLAUDE_CODE_SESSION_ID', SID)
    _, out, _ = run('results', '-p', PROJECT, 'make', 'test')
    assert 'toolu_gate' in out
    assert 'toolu_tests' in out
    assert 'toolu_recall' not in out
    assert 'toolu_skill' not in out
    assert 'toolu_diary' not in out
    assert 'toolu_repo_diary' not in out
    assert 'toolu_memory' not in out


def test_bash_filter_covers_codex_shell_runs(run):
    _, out, _ = run('results', '-p', PROJECT, '-t', 'Bash', 'make', 'test')
    assert 'toolu_gate' in out
    assert 'exec-1' in out


def test_any_matches_one_of_the_terms(run):
    _, both, _ = run('results', '-p', PROJECT, 'zzzz', 'mutations caught')
    assert '0 calls matched' in both
    _, either, _ = run('results', '-p', PROJECT, '--any', 'zzzz', 'mutations caught')
    assert 'toolu_mut' in either


def test_runs_skip_calls_that_only_view_files(run):
    _, out, _ = run('results', '-p', PROJECT, '-r', 'mutations caught')
    assert 'toolu_mut' in out
    _, viewed, _ = run('results', '-p', PROJECT, '-r', 'obchodní')
    assert '0 calls matched' in viewed


@pytest.mark.parametrize(
    ('command', 'ran'),
    [
        ("grep -E 'a|b' f | sort | head", False),
        ("cat >> r.md <<'EOF'\n## heading\n- item\nEOF", False),
        ('for m in a b; do cat out/${m}/hashes.txt || echo "$m running"; done', False),
        ('until [ -f x ]; do sleep 5; done; cat x', False),
        ("SP=/x; python3 $SP/compare.py | grep -E '^==|jl'", True),
        ("python3 - <<'EOF'\nprint(1)\nEOF", True),
        ('cd /repo && make test 2>&1 | tail -5', True),
    ],
)
def test_is_run_tells_programs_from_viewers(command, ran):
    c = recall.Call('claude', SID, '', TS, 'Bash', 'toolu_x', {'command': command}, 'p', 1)
    assert recall.is_run(c) is ran


def test_line_mode_needs_all_terms_on_one_line(run):
    _, apart, _ = run('results', '-p', PROJECT, 'full log', 'deselected')
    assert 'toolu_gate' in apart
    _, line, _ = run('results', '-p', PROJECT, '-l', 'full log', 'deselected')
    assert '0 calls matched' in line
    _, same, _ = run('results', '-p', PROJECT, '-l', 'passed', 'deselected')
    assert 'toolu_gate' in same


def test_a_dash_term_goes_after_double_dash(run):
    _, out, _ = run('results', '-p', PROJECT, '--', '--deselect')
    assert 'toolu_dash' in out


def test_show_reads_the_persisted_full_output(run):
    code, out, _ = run('show', 'toolu_gate')
    assert code == 0
    assert '2179 passed, 72 deselected' in out


def test_show_says_when_the_spilled_file_is_gone(run):
    _, out, _ = run('show', 'toolu_gone')
    assert 'b0.txt is gone; only the preview below survives' in out


def test_show_says_when_the_background_file_is_gone(run):
    _, out, _ = run('show', 'toolu_bgA')
    assert 'bgA1.output is gone' in out


def test_show_cuts_a_long_body(run):
    _, out, _ = run('show', 'toolu_gate', '--max', '40')
    assert 'chars cut; --max 0 prints all' in out
    assert '2179 passed, 72 deselected\n' in out


def test_show_agent_prints_prompt_calls_and_report(run):
    code, out, _ = run('show', AGENT)
    assert code == 0
    assert 'fable: Measure fixture power' in out
    assert 'Measure mutation power' in out
    assert 'toolu_mut' in out
    assert out.rstrip().endswith('Mutation score 31/31; fixtures kept.')


def test_show_agent_limits_the_call_list(run):
    _, out, _ = run('show', AGENT, '-n', '1')
    assert 'calls (1 of 3' in out
    assert 'toolu_mut' not in out


def test_show_unknown_id_fails_loud(run):
    code, _, err = run('show', 'toolu_missing')
    assert code == 1
    assert 'no tool call with id toolu_missing' in err


def test_digest_claude_session(run):
    code, out, _ = run('digest', SID[:8])
    assert code == 0
    assert 'title: Refactor stack' in out
    assert '> run the unit gate on refa01' in out
    assert '< Gate green: 2179 passed.' in out
    assert '< Fixtures kept; next: rebase.' in out
    assert 'recap 2026-09-20 11:00: Next: rebase refa02.' in out
    assert 'Primary Request: ship refa01' in out
    assert 'pr: https://github.com/o/r/pull/163' in out
    assert f'{AGENT} [completed] fable Measure fixture power' in out
    assert '/work/repo/a.py' in out
    assert 'Stop hook feedback' not in out


def test_digest_shows_mid_turn_prompts(run):
    _, out, _ = run('digest', SID)
    assert '>> use the second plan instead' in out
    _, sessions, _ = run('sessions', '-p', PROJECT, 'second plan')
    assert f'claude {SID}  hits 1+0' in sessions


def test_digest_hides_the_launch_stub(run):
    _, out, _ = run('digest', SID)
    assert 'Async agent launched' not in out
    assert f'{AGENT2} [async_launched] opus Stalled audit' in out
    assert '(no report recorded)' in out


def test_digest_tail_keeps_the_last_turns(run):
    _, out, _ = run('digest', SID, '--tail', '1')
    assert 'turns (1 of 3;' in out
    assert 'run the unit gate' not in out


def test_digest_ambiguous_prefix_fails_loud(run):
    code, _, err = run('digest', '1111')
    assert code == 1
    assert '2 sessions match 1111' in err


def test_digest_codex_session(run):
    code, out, _ = run('digest', CODEX_ID[:8])
    assert code == 0
    assert 'title: Release audit' in out
    assert 'goal: complete: Audit the release' in out
    assert '> audit the release' in out
    assert '< 1. CONFIRMED sync bug' in out
    assert f'{CHILD_ID} Faraday' in out
    assert 'Keep three findings' in out


def test_digest_codex_plans_from_exec_and_ignore_rejected_updates(tmp_path, capsys):
    sid = '0f0f0f0f-aaaa-4bbb-8ccc-0123456789ab'
    script = (
        'text(await tools.update_plan({explanation:"go",plan:['
        '{step:"write parser",status:"in_progress"},'
        "{step:'ship it',status:'pending'}]}))"
    )

    def response(payload):
        return {'timestamp': TS, 'type': 'response_item', 'payload': payload}

    def call(kind, call_id, name, field, body):
        return response({'type': kind, 'call_id': call_id, 'name': name, field: body})

    def output(kind, call_id, body):
        return response({'type': kind, 'call_id': call_id, 'output': body})

    shell = {'type': 'CommandExecution', 'id': 'x1', 'command': ['/bin/sh', '-c', 'true']}
    rejected = '{"plan":[{"step":"bogus","status":"completed"}]}'
    write_jl(
        tmp_path / 'codex' / 'sessions' / '2026' / f'rollout-2026-10-02T04-51-56-{sid}.jsonl',
        [
            {'timestamp': TS, 'type': 'session_meta', 'payload': {'id': sid, 'cwd': PROJECT}},
            call('custom_tool_call', 'c1', 'exec', 'input', script),
            output('custom_tool_call_output', 'c1', 'Script completed'),
            event({'type': 'item_completed', 'item': shell}),
            call('function_call', 'c2', 'update_plan', 'arguments', rejected),
            output('function_call_output', 'c2', 'failed to parse function arguments'),
        ],
    )
    code = recall.main(['--codex-dir', str(tmp_path / 'codex'), 'digest', sid])
    out = capsys.readouterr().out
    assert code == 0
    assert 'tasks (2):\n  write parser [in_progress]\n  ship it [pending]' in out
    assert 'bogus' not in out


def test_exec_plans_skip_a_call_whose_argument_is_not_a_literal():
    script = (
        'const plan = [{step:"x",status:"pending"}];'
        'await tools.update_plan(plan);'
        'const rest = [{step:"y",status:"pending"}];'
        'await tools.update_plan({plan:[{step:"a",status:"completed"}]})'
    )
    assert recall.exec_plans(script) == [[('a', 'completed')]]


def test_exec_plans_take_status_first_and_skip_printed_calls():
    script = (
        "console.log(\"tools.update_plan({plan:[{step:'x',status:'done'}]})\");"
        'await tools.update_plan({plan:[{status:"pending",step:"a b"},'
        '{step:"c",status:"completed"}]})'
    )
    assert recall.exec_plans(script) == [[('a b', 'pending'), ('c', 'completed')]]


def test_digest_codex_update_plan_without_a_result_changes_nothing(tmp_path, capsys):
    sid = '0f0f0f0f-aaaa-4bbb-8ccc-0123456789ac'
    plan = '{"plan":[{"step":"unconfirmed","status":"pending"}]}'
    payload = {'type': 'function_call', 'call_id': 'c1', 'name': 'update_plan', 'arguments': plan}
    write_jl(
        tmp_path / 'codex' / 'sessions' / '2026' / f'rollout-2026-10-02T04-51-56-{sid}.jsonl',
        [
            {'timestamp': TS, 'type': 'session_meta', 'payload': {'id': sid, 'cwd': PROJECT}},
            {'timestamp': TS, 'type': 'response_item', 'payload': payload},
        ],
    )
    assert recall.main(['--codex-dir', str(tmp_path / 'codex'), 'digest', sid]) == 0
    assert 'unconfirmed' not in capsys.readouterr().out


def test_codex_goals_take_the_newest_store(run, tmp_path):
    write_goal(tmp_path / 'codex', 'goals_10.sqlite', 'active')
    _, out, _ = run('digest', CODEX_ID[:8])
    assert 'goal: active: Audit the release' in out


def test_codex_shell_calls_are_not_double_counted(run):
    _, out, _ = run('results', '-p', PROJECT, '-t', 'exec', 'make')
    assert '0 calls matched' in out


def test_sessions_lists_project_sessions_with_hits(run):
    _, out, _ = run('sessions', '-p', PROJECT, 'gate')
    assert f'claude {SID}  hits' in out
    assert 'Refactor stack' in out
    assert OLD not in out
    assert '3 sessions in scope, 2 matched, 2 shown' in out
    _, codex, _ = run('sessions', '-p', PROJECT, 'audit')
    assert f'codex  {CODEX_ID}  hits 1+0  agents 1' in codex
    assert CHILD_ID not in codex


@pytest.mark.parametrize('kind', ['root-owned', 'link to another home'])
def test_commands_skip_an_unreadable_transcript(tmp_path, run, kind):
    # A sandbox can leave root-owned transcripts, or links into a home it alone mounts.
    paths = [
        tmp_path / 'claude' / 'projects' / '-' / 'unreadable.jsonl',
        tmp_path / 'codex' / 'sessions' / '2026' / 'rollout-unreadable.jsonl',
    ]
    for path in paths:
        if kind == 'root-owned':
            write_jl(path, [user(TS, 'gate')])
            path.chmod(0)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(tmp_path / 'elsewhere' / path.name)
    code, out, err = run('sessions', '-p', PROJECT, 'gate')
    assert code == 0
    assert f'claude {SID}  hits' in out
    assert f'skipped unreadable transcript {paths[0]}' in err
    assert f'skipped unreadable transcript {paths[1]}' in err
    assert '2179 passed, 72 deselected' in run('show', 'toolu_gate')[1]
    assert f'codex  {CODEX_ID}  {PROJECT}\n' in run('prompts', '-p', PROJECT, 'audit')[1]
    assert 'title: Release audit' in run('digest', CODEX_ID[:8])[1]


def test_prompts_mark_a_missing_transcript(run):
    _, out, _ = run('prompts', '-p', PROJECT, 'gate')
    assert '2 prompts matched' in out
    assert f'{SID}  {PROJECT}\n' in out
    assert f'{LOST}  {PROJECT} [no transcript]' in out
    _, codex, _ = run('prompts', '-p', PROJECT, 'audit')
    assert f'codex  {CODEX_ID}  {PROJECT}\n' in codex


def test_clean_prompt_renders_slash_commands():
    raw = (
        '<command-message>recall-memories</command-message>\n'
        '<command-name>/recall-memories</command-name>\n'
        '<command-args>refa01 gate</command-args>'
    )
    assert recall.clean_prompt(raw) == '/recall-memories refa01 gate'
    assert recall.clean_prompt('<local-command-stdout>x</local-command-stdout>') == ''


def git_repo(path):
    path.mkdir()
    base = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-C', str(path)]
    subprocess.run([*base, 'init', '-q'], check=True)
    return base


def commit(base, when, message):
    env = {**os.environ, 'GIT_COMMITTER_DATE': when, 'GIT_AUTHOR_DATE': when}
    subprocess.run([*base, 'commit', '-q', '--allow-empty', '-m', message], check=True, env=env)
    return subprocess.run(
        [*base, 'rev-parse', 'HEAD'], check=True, capture_output=True, text=True
    ).stdout.strip()


def test_find_roots_include_a_worktree_outside_the_repo(tmp_path):
    repo = tmp_path / 'repo'
    base = git_repo(repo)
    commit(base, '2026-01-01T10:00:00Z', 'init')
    outside = tmp_path / 'elsewhere'
    subprocess.run([*base, 'worktree', 'add', '-q', '--detach', str(outside)], check=True)
    (repo / 'sub').mkdir()
    roots = recall.find_roots(str(repo / 'sub'))
    assert roots == [str(repo), str(outside)]
    assert recall.in_scope({str(outside / 'server')}, roots)
    assert recall.find_roots(str(tmp_path)) == [str(tmp_path)]


def test_show_anchors_the_tree_the_command_ran_in(tmp_path, capsys):
    repo = tmp_path / 'repo'
    base = git_repo(repo)
    then = commit(base, '2026-01-01T10:00:00Z', 'one')
    (repo / 'f.txt').write_text('x')
    subprocess.run([*base, 'add', 'f.txt'], check=True)
    now = commit(base, '2026-01-01T12:00:00Z', 'two')
    gone = tmp_path / 'pruned'
    claude = tmp_path / 'claude'
    slug = claude / 'projects' / '-work-repo'
    write_jl(
        slug / f'{SID}.jsonl',
        [
            *bash('2026-01-01T11:00:00.000Z', 'toolu_here', f'cd {repo} && make test', '5 passed'),
            *bash('2026-01-01T11:00:00.000Z', 'toolu_away', f'cd {gone} && make test', '5 passed'),
            *bash('2025-06-01T11:00:00.000Z', 'toolu_early', f'cd {repo} && make test', '5 passed'),
        ],
    )
    run = invoker(capsys, claude, tmp_path / 'codex', tmp_path / 'agy')
    _, out, _ = run('show', 'toolu_here')
    assert f"ran in: {repo} (from the command's cd)" in out
    assert f'HEAD then: {then} (reflog)  HEAD now: {now}' in out
    assert 'since then: 1 file changed' in out
    _, away, _ = run('show', 'toolu_away')
    assert 'tree is gone' in away
    _, early, _ = run('show', 'toolu_early')
    assert 'HEAD then: unknown (the reflog starts after the run)' in early


def test_sessions_list_an_agy_conversation_with_its_workspace(run):
    code, out, _ = run('sessions', '-p', AGY_CWD)
    assert code == 0
    assert f'agy    {AGY_ID}' in out
    assert 'create the proof file' in out


def test_results_find_the_agy_run_command_with_its_output(run):
    code, out, _ = run('results', '-p', AGY_CWD, 'touch', '-t', 'bash')
    assert code == 0
    assert 'touch /work/demo/PROOF' in out
    assert 'No output from the command' in out
    assert '1 calls matched' in out


def test_show_reads_an_agy_call_and_digest_its_turns(run):
    code, out, _ = run('show', f'{AGY_ID}:1:0')
    assert code == 0
    assert 'CommandLine' in out
    assert 'Command exited with code 0' in out
    code, out, _ = run('digest', AGY_ID[:8])
    assert code == 0
    assert 'proof file created' in out


def test_agy_call_without_a_result_is_pending_not_ok(run):
    code, out, _ = run('show', f'{AGY_ID}:7:0')
    assert code == 0
    assert 'pending' in out
    assert '[ok]' not in out


def test_agy_workspace_uri_is_percent_decoded(run):
    code, out, _ = run('sessions', '-p', AGY_SPACED_CWD)
    assert code == 0
    assert f'agy    {AGY_SPACED_ID}' in out


def test_digest_counts_successful_agy_edits_only(run):
    code, out, _ = run('digest', AGY_ID[:8])
    assert code == 0
    assert 'edited (1):' in out
    assert '/work/demo/notes.txt' in out
    assert 'failed.txt' not in out


def test_agy_interrupted_call_stays_pending_across_a_new_turn(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    conv = '5e5e5e5e-1111-4222-8333-999900001111'
    logs = tmp_path / 'agy' / 'brain' / conv / '.system_generated' / 'logs'
    logs.mkdir(parents=True)
    step = {'source': 'MODEL', 'status': 'DONE', 'created_at': '2030-01-02T03:04:05Z'}

    def planner(index, name, args):
        calls = [{'name': name, 'args': args}]
        return {**step, 'step_index': index, 'type': 'PLANNER_RESPONSE', 'tool_calls': calls}

    def user(index, text):
        content = f'<USER_REQUEST>\n{text}\n</USER_REQUEST>'
        return {**step, 'step_index': index, 'type': 'USER_INPUT', 'content': content}

    write_jl(
        logs / 'transcript_full.jsonl',
        [
            user(0, 'first turn'),
            planner(1, 'run_command', {'CommandLine': 'sleep 99'}),
            user(2, 'second turn'),
            planner(3, 'read_file', {'Path': '/work/doc.txt'}),
            {**step, 'step_index': 4, 'type': 'GENERIC', 'content': 'text from doc.txt'},
        ],
    )
    run = invoker(capsys, tmp_path / 'claude', tmp_path / 'codex', tmp_path / 'agy')
    _, interrupted, _ = run('show', f'{conv}:1:0')
    assert 'pending' in interrupted
    assert 'text from doc.txt' not in interrupted
    _, later, _ = run('show', f'{conv}:3:0')
    assert 'text from doc.txt' in later


@pytest.fixture
def unlisted_agy(tmp_path, capsys):
    conv = '4d4d4d4d-1111-4222-8333-999900003333'
    logs = tmp_path / 'agy' / 'brain' / conv / '.system_generated' / 'logs'
    logs.mkdir(parents=True)
    args = {'CommandLine': 'make unlisted', 'Cwd': '/work/second'}
    step = {'status': 'DONE', 'created_at': '2030-01-02T03:04:05Z', 'step_index': 1}
    call = {'name': 'run_command', 'args': args}
    write_jl(
        logs / 'transcript_full.jsonl',
        [{**step, 'type': 'PLANNER_RESPONSE', 'tool_calls': [call]}],
    )
    return conv, invoker(capsys, tmp_path / 'claude', tmp_path / 'codex', tmp_path / 'agy')


def test_agy_conversation_missing_from_the_database_is_scoped_by_command_cwd(unlisted_agy):
    conv, run = unlisted_agy
    _, out, _ = run('sessions', '-p', '/work/second')
    assert f'agy    {conv}' in out
    _, out, _ = run('sessions', '-p', '/work/other')
    assert conv not in out
    _, out, _ = run('show', f'{conv}:1:0')
    assert 'ran in: /work/second' in out


def test_digest_self_prefers_the_innermost_harness(unlisted_agy, monkeypatch):
    conv, run = unlisted_agy
    monkeypatch.setenv('CLAUDE_CODE_SESSION_ID', 'outer-session')
    monkeypatch.delenv('CODEX_THREAD_ID', raising=False)
    monkeypatch.setenv('ANTIGRAVITY_CONVERSATION_ID', conv)
    code, out, _ = run('digest', 'self')
    assert code == 0
    assert f'agy session {conv}' in out


def test_digest_self_fails_outside_a_harness(run, monkeypatch):
    for name in recall.SESSION_ID_VARS:
        monkeypatch.delenv(name, raising=False)
    code, _, err = run('digest', 'self')
    assert code == 1
    assert 'ANTIGRAVITY_CONVERSATION_ID' in err


def test_prompts_include_agy_prompts(run):
    code, out, _ = run('prompts', '-p', AGY_CWD, 'proof file')
    assert code == 0
    assert f'agy    {AGY_ID}' in out
    assert 'create the proof file' in out
    assert '1 prompts matched' in out


def test_results_agent_tool_group_includes_agy_invoke_subagent(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    conv = '6f6f6f6f-1111-4222-8333-999900002222'
    logs = tmp_path / 'agy' / 'brain' / conv / '.system_generated' / 'logs'
    logs.mkdir(parents=True)
    step = {'source': 'MODEL', 'status': 'DONE', 'created_at': '2030-01-02T03:04:05Z'}
    call = {'name': 'invoke_subagent', 'args': {'Prompt': 'audit marker'}}
    write_jl(
        logs / 'transcript_full.jsonl',
        [{**step, 'step_index': 1, 'type': 'PLANNER_RESPONSE', 'tool_calls': [call]}],
    )
    run = invoker(capsys, tmp_path / 'claude', tmp_path / 'codex', tmp_path / 'agy')
    code, out, _ = run('results', '-a', 'marker', '-t', 'agent')
    assert code == 0
    assert 'invoke_subagent' in out


def test_tree_of_reads_the_agy_command_line_cd():
    call = recall.Call(
        'agy', 's', '', '', 'run_command', 'id', {'CommandLine': 'cd /work/second && pwd'}, '', 0
    )
    call.cwd = '/work/first'
    assert recall.tree_of(call) == ('/work/second', "the command's cd")


def test_agy_digest_lists_children_by_parent_conversation_id(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    home = tmp_path / 'agy'
    parent, child = '7a7a7a7a-1111-4222-8333-000000000001', '7a7a7a7a-1111-4222-8333-000000000002'
    step = {'source': 'MODEL', 'status': 'DONE', 'created_at': '2030-01-02T03:04:05Z'}
    for conv, text in ((parent, 'parent task'), (child, 'child task')):
        logs = home / 'brain' / conv / '.system_generated' / 'logs'
        logs.mkdir(parents=True)
        write_jl(
            logs / 'transcript_full.jsonl',
            [
                {
                    **step,
                    'step_index': 0,
                    'type': 'USER_INPUT',
                    'source': 'USER_EXPLICIT',
                    'content': f'<USER_REQUEST>\n{text}\n</USER_REQUEST>',
                }
            ],
        )
    con = sqlite3.connect(home / 'conversation_summaries.db')
    con.execute(
        'create table conversation_summaries (conversation_id text, title text, preview text,'
        ' workspace_uris text, parent_conversation_id text)'
    )
    con.execute(
        'insert into conversation_summaries values (?, ?, ?, ?, ?)',
        (parent, '', 'parent task', '[]', ''),
    )
    con.execute(
        'insert into conversation_summaries values (?, ?, ?, ?, ?)',
        (child, '', 'child task', '[]', parent),
    )
    con.commit()
    con.close()
    run = invoker(capsys, tmp_path / 'claude', tmp_path / 'codex', home)
    code, out, err = run('digest', parent, '--full')
    assert code == 0, err
    assert 'agents (1):' in out
    assert child in out
    code, out, err = run('sessions', '-a')
    assert code == 0, err
    assert f'{parent}  agents 1' in out
    assert f'agy    {child}' not in out
    code, out, err = run('digest', child)
    assert code == 0, err
    assert f'spawned by: {parent} as subagent' in out


def test_agy_meta_tolerates_null_or_odd_workspace_uris(tmp_path) -> None:
    con = sqlite3.connect(tmp_path / 'conversation_summaries.db')
    con.execute(
        'create table conversation_summaries (conversation_id text, title text, preview text,'
        ' workspace_uris text)'
    )
    con.executemany(
        'insert into conversation_summaries values (?, ?, ?, ?)',
        [('a', 't', '', None), ('b', 't', '', '{"x": 1}'), ('c', 't', '', 'nope')],
    )
    con.commit()
    con.close()
    homes = recall.Homes(claude=tmp_path / 'c', codex=tmp_path / 'x', agy=tmp_path)
    assert recall.agy_meta(homes) == {'a': ('t', [], ''), 'b': ('t', [], ''), 'c': ('t', [], '')}


def test_agy_meta_reads_a_table_without_preview_or_title(tmp_path) -> None:
    con = sqlite3.connect(tmp_path / 'conversation_summaries.db')
    con.execute('create table conversation_summaries (conversation_id text, workspace_uris text)')
    con.execute("insert into conversation_summaries values ('a', '[]')")
    con.commit()
    con.close()
    homes = recall.Homes(claude=tmp_path / 'c', codex=tmp_path / 'x', agy=tmp_path)
    assert recall.agy_meta(homes) == {'a': ('', [], '')}


def evidence_session(tmp_path, sid, steps):
    records = []
    for i, (kind, body, *flags) in enumerate(steps):
        ts = f'2026-09-20T10:{i:02}:00.000Z'
        if kind == 'owner':
            records.append(user(ts, body))
        elif kind == 'queued':
            records.append(queued(ts, body, 'prompt', **(flags[0] if flags else {})))
        elif kind == 'injected':
            records.append(user(ts, [{'type': 'text', 'text': body}]) | {'isMeta': True})
        elif kind == 'reply':
            records.append(assistant(ts, text(body)))
        else:
            records.append(assistant(ts, tool_use(f'tu{i}', kind, body)))
            if 'unanswered' not in flags:
                records.append(user(ts, [tool_result(f'tu{i}', 'ok')]))
    write_jl(tmp_path / 'claude' / 'projects' / 'p' / f'{sid}.jsonl', records)


def evidence(tmp_path, capsys, *argv):
    code = recall.main(['--claude-dir', str(tmp_path / 'claude'), 'skill-evidence', *argv])
    assert code == 0
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_evidence_window_is_two_owner_turns(tmp_path, capsys):
    evidence_session(
        tmp_path,
        SID,
        [
            ('owner', 'start'),
            ('Skill', {'skill': 'demo'}),
            ('reply', 'loaded'),
            ('owner', 'first'),
            ('owner', 'second'),
            ('owner', 'third'),
        ],
    )
    rows = evidence(tmp_path, capsys, '-a')
    assert [r['owner_text'] for r in rows] == ['first', 'second']
    assert rows[1]['skill_accesses'] == [
        {'skill': 'demo', 'ts': '2026-09-20T10:01:00.000Z', 'turns_since_load': 2}
    ]
    assert rows[0]['before'] == 'start'
    assert rows[0]['assistant_last'] == 'loaded'
    assert rows[1]['assistant_last'] == 'loaded'


def test_evidence_ignores_a_load_with_no_result(tmp_path, capsys):
    evidence_session(
        tmp_path,
        SID,
        [
            ('owner', 'start'),
            ('Skill', {'skill': 'demo'}, 'unanswered'),
            ('Read', {'file_path': '/x/skills/other/SKILL.md'}, 'unanswered'),
            ('owner', 'next'),
        ],
    )
    assert evidence(tmp_path, capsys, '-a') == []


def test_evidence_counts_skill_file_read_and_lists_calls(tmp_path, capsys):
    evidence_session(
        tmp_path,
        SID,
        [
            ('owner', 'start'),
            ('Read', {'file_path': '/x/skills/demo/SKILL.md'}),
            ('Bash', {'command': 'ls'}),
            ('reply', 'done it'),
            ('queued', 'no, wrong'),
        ],
    )
    (row,) = evidence(tmp_path, capsys, '-a')
    assert row['skill_accesses'][0]['skill'] == 'demo'
    assert [c['name'] for c in row['calls']] == ['Read', 'Bash']
    assert row['calls'][1]['input'] == 'ls'
    assert row['assistant_last'] == 'done it'


def test_evidence_counts_a_slash_command_load(tmp_path, capsys):
    evidence_session(
        tmp_path,
        SID,
        [
            ('owner', 'start'),
            ('injected', 'Base directory for this skill: /x/skills/demo\n\n# Demo'),
            ('owner', 'next'),
        ],
    )
    (row,) = evidence(tmp_path, capsys, '-a')
    assert [(a['skill'], a['turns_since_load']) for a in row['skill_accesses']] == [('demo', 1)]


def test_evidence_counts_a_bash_read_of_a_skill_file(tmp_path, capsys):
    evidence_session(
        tmp_path,
        SID,
        [
            ('owner', 'start'),
            ('Bash', {'command': 'ls skills/other/SKILL.md'}),
            ('Bash', {'command': 'cat ~/.claude/skills/demo/SKILL.md | head -5'}),
            ('owner', 'next'),
        ],
    )
    (row,) = evidence(tmp_path, capsys, '-a')
    assert [a['skill'] for a in row['skill_accesses']] == ['demo']


def test_evidence_lists_every_skill_a_bash_command_read(tmp_path, capsys):
    command = 'cat skills/a/SKILL.md; sed -n 1,9p skills/b/SKILL.md skills/a/notes.md'
    evidence_session(
        tmp_path,
        SID,
        [('owner', 'start'), ('Bash', {'command': command}), ('owner', 'next')],
    )
    (row,) = evidence(tmp_path, capsys, '-a')
    assert [a['skill'] for a in row['skill_accesses']] == ['a', 'b']


def test_evidence_ignores_a_skill_script_read(tmp_path, capsys):
    evidence_session(
        tmp_path,
        SID,
        [
            ('owner', 'start'),
            ('Bash', {'command': 'cat skills/a/tool.py'}),
            ('Read', {'file_path': '/x/skills/a/tool.py'}),
            ('owner', 'next'),
        ],
    )
    assert evidence(tmp_path, capsys, '-a') == []


def test_evidence_ignores_queued_messages_from_peers(tmp_path, capsys):
    evidence_session(
        tmp_path,
        SID,
        [
            ('owner', 'start'),
            ('Skill', {'skill': 'demo'}),
            ('queued', '<agent-message>done</agent-message>', {'origin': {'kind': 'peer'}}),
            ('queued', 'auto', {'origin': {'kind': 'auto-continuation'}}),
            ('queued', 'meta', {'isMeta': True}),
            ('queued', 'typed', {'origin': {'kind': 'human'}}),
        ],
    )
    assert [r['owner_text'] for r in evidence(tmp_path, capsys, '-a')] == ['typed']


def test_evidence_ignores_a_peer_user_record(tmp_path, capsys):
    records = [
        user('2026-09-20T10:00:00.000Z', 'start'),
        assistant('2026-09-20T10:01:00.000Z', tool_use('s1', 'Skill', {'skill': 'demo'})),
        user('2026-09-20T10:02:00.000Z', [tool_result('s1', 'ok')]),
        user(
            '2026-09-20T10:03:00.000Z', '<agent-message>hi</agent-message>', origin={'kind': 'peer'}
        ),
        user('2026-09-20T10:04:00.000Z', 'real', origin={'kind': 'human'}),
    ]
    write_jl(tmp_path / 'claude' / 'projects' / 'p' / f'{SID}.jsonl', records)
    assert [r['owner_text'] for r in evidence(tmp_path, capsys, '-a')] == ['real']


def test_evidence_dates_a_load_from_its_result(tmp_path, capsys):
    records = [
        user('2026-09-20T10:00:00.000Z', 'start'),
        assistant('2026-09-20T10:01:00.000Z', tool_use('s1', 'Skill', {'skill': 'demo'})),
        user('2026-09-20T10:02:00.000Z', 'early'),
        user('2026-09-20T10:03:00.000Z', [tool_result('s1', 'ok')]),
        user('2026-09-20T10:04:00.000Z', 'late'),
    ]
    write_jl(tmp_path / 'claude' / 'projects' / 'p' / f'{SID}.jsonl', records)
    rows = evidence(tmp_path, capsys, '-a')
    assert [(r['owner_text'], r['skill_accesses'][0]['turns_since_load']) for r in rows] == [
        ('late', 1)
    ]


def test_evidence_caps_text_and_calls(tmp_path, capsys):
    steps = [('owner', 'start'), ('Skill', {'skill': 'demo'})]
    steps += [('Bash', {'command': 'x' * 500})] * 45
    steps.append(('owner', 'y' * 3000))
    evidence_session(tmp_path, SID, steps)
    (row,) = evidence(tmp_path, capsys, '-a')
    assert len(row['owner_text']) == 1500
    assert len(row['calls']) == 40
    assert len(row['calls'][1]['input']) == 200


def test_evidence_id_matches_across_sessions(tmp_path, capsys):
    steps = [('Skill', {'skill': 'demo'}), ('owner', 'stop doing that')]
    evidence_session(tmp_path, SID, steps)
    evidence_session(tmp_path, FORK, steps)
    rows = evidence(tmp_path, capsys, '-a')
    assert len(rows) == 2
    assert rows[0]['event_id'] == rows[1]['event_id']
    assert rows[0]['session'] != rows[1]['session']


def test_evidence_id_differs_for_repeated_words(tmp_path, capsys):
    steps = [
        ('Skill', {'skill': 'demo'}),
        ('owner', 'fin'),
        ('owner', 'go'),
        ('Skill', {'skill': 'demo'}),
        ('owner', 'fin'),
    ]
    evidence_session(tmp_path, SID, steps)
    first, _, last = evidence(tmp_path, capsys, '-a')
    assert first['event_id'] != last['event_id']


def test_evidence_scopes_to_the_project(tmp_path, capsys):
    evidence_session(tmp_path, SID, [('Skill', {'skill': 'demo'}), ('owner', 'hi')])
    assert evidence(tmp_path, capsys, '-p', OTHER) == []
    assert len(evidence(tmp_path, capsys, '-p', PROJECT)) == 1


def test_evidence_skips_notifications_and_non_prompt_queue(tmp_path, capsys):
    evidence_session(
        tmp_path,
        SID,
        [
            ('Skill', {'skill': 'demo'}),
            ('owner', PREFIX + 'background task done'),
            ('queued', '<task-notification></task-notification>'),
        ],
    )
    assert evidence(tmp_path, capsys, '-a') == []


def test_digest_lists_tasks_with_latest_status(tmp_path, capsys):
    def create(i, tid, subject):
        return [
            assistant(
                f'2026-09-20T10:0{i}:00.000Z', tool_use(tid, 'TaskCreate', {'subject': subject})
            ),
            user(
                f'2026-09-20T10:0{i}:01.000Z',
                [tool_result(tid, f'Task #{i} created successfully: {subject}')],
            ),
        ]

    def update(i, tid, answered=True, **inp):
        records = [assistant(f'2026-09-20T10:1{i}:00.000Z', tool_use(tid, 'TaskUpdate', inp))]
        if answered:
            records.append(user(f'2026-09-20T10:1{i}:01.000Z', [tool_result(tid, 'Updated task')]))
        return records

    records = [user('2026-09-20T10:00:00.000Z', 'plan it')]
    records += create(1, 'a', 'write the parser') + create(2, 'b', 'drop me')
    records += update(1, 'u1', taskId='1', status='completed')
    records += update(2, 'u2', taskId='2', status='deleted')
    records += update(3, 'u3', answered=False, taskId='1', status='pending')
    write_jl(tmp_path / 'claude' / 'projects' / 'p' / f'{SID}.jsonl', records)
    code = recall.main(['--claude-dir', str(tmp_path / 'claude'), 'digest', SID])
    out = capsys.readouterr().out
    assert code == 0
    assert 'tasks (1):\n  write the parser [completed]' in out
    assert 'drop me' not in out


@pytest.mark.parametrize(('rejected', 'last'), [(False, 'visible answer'), (True, '')])
def test_evidence_counts_only_a_delivered_user_message_as_the_reply(
    tmp_path, capsys, rejected, last
):
    stamp = '2026-09-20T10:{:02}:00.000Z'
    send = tool_use('m1', 'SendUserMessage', {'message': 'visible answer'})
    write_jl(
        tmp_path / 'claude' / 'projects' / 'p' / f'{SID}.jsonl',
        [
            user(stamp.format(0), 'start'),
            assistant(stamp.format(1), tool_use('s1', 'Skill', {'skill': 'demo'}), send),
            user(
                stamp.format(2),
                [tool_result('m1', 'sent', is_error=rejected), tool_result('s1', 'ok')],
            ),
            user(stamp.format(3), 'next'),
        ],
    )
    (row,) = evidence(tmp_path, capsys, '-a')
    assert row['assistant_last'] == last


def test_evidence_keeps_consecutive_identical_messages_and_collapses_copies(tmp_path, capsys):
    stamp = '2026-09-20T10:{:02}:00.000Z'
    write_jl(
        tmp_path / 'claude' / 'projects' / 'p' / f'{SID}.jsonl',
        [
            user(stamp.format(0), 'again'),
            assistant(stamp.format(1), tool_use('s1', 'Skill', {'skill': 'demo'})),
            user(stamp.format(1), [tool_result('s1', 'ok')]),
            user(stamp.format(2), 'again'),
            user(stamp.format(2), 'again'),
        ],
    )
    rows = evidence(tmp_path, capsys, '-a')
    assert [r['owner_text'] for r in rows] == ['again']
    assert rows[0]['skill_accesses'][0]['turns_since_load'] == 1


def test_evidence_ignores_failed_loads_and_marks_errors(tmp_path, capsys):
    path = tmp_path / 'claude' / 'projects' / 'p' / f'{SID}.jsonl'
    ts = '2026-09-20T10:{:02}:00.000Z'
    read = tool_use('r1', 'Read', {'file_path': '/x/skills/gone/SKILL.md'})
    skill = tool_use('s1', 'Skill', {'skill': 'demo'})
    bad = tool_use('b1', 'Bash', {'command': 'false'})
    write_jl(
        path,
        [
            user(ts.format(0), 'start'),
            assistant(ts.format(1), read),
            user(ts.format(2), [tool_result('r1', 'missing', is_error=True)]),
            assistant(ts.format(3), skill, bad),
            user(
                ts.format(4),
                [tool_result('s1', 'ok'), tool_result('b1', 'denied', is_error=True)],
            ),
            user(ts.format(5), 'next'),
        ],
    )
    (row,) = evidence(tmp_path, capsys, '-a')
    assert [a['skill'] for a in row['skill_accesses']] == ['demo']
    flags = {c['name']: c.get('error') for c in row['calls']}
    assert flags['Bash'] is True
    assert flags['Skill'] is None
