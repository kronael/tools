import itertools
import json

import model_calls

IDS = itertools.count()


def assistant(model, *blocks):
    return json.dumps(
        {
            'type': 'assistant',
            'timestamp': '2026-03-01T10:00:00.000Z',
            'message': {'model': model, 'content': list(blocks)},
        }
    )


def tool(name, **inp):
    return {'type': 'tool_use', 'id': f't{next(IDS)}', 'name': name, 'input': inp}


def result(*blocks, error=False):
    content = [{'type': 'tool_result', 'tool_use_id': b['id'], 'is_error': error} for b in blocks]
    return json.dumps({'type': 'user', 'message': {'content': content}})


def write(path, lines):
    path.write_text('\n'.join(lines) + '\n')
    return str(path)


def test_iter_calls_keeps_the_model_and_the_skills_read_before(tmp_path):
    """A call of the wanted model carries only the skills read earlier; other models add none."""
    a = tool('Bash', command='go test ./...')
    b = tool('Bash', command='ls')
    c = tool('Read', file_path='/h/.claude/skills/software/code.md')
    d = tool('Write', file_path='a.py', content='x = 1\n')
    transcript = write(
        tmp_path / 'agent.jsonl',
        [
            assistant('claude-sonnet-5-6', a),
            assistant('claude-opus-5-6', b),
            'not json "assistant"',
            assistant('claude-sonnet-5-6', c),
            result(a, b, c),
            assistant('claude-sonnet-5-6', d),
            result(d),
        ],
    )
    calls = list(model_calls.iter_calls(transcript, 'sonnet'))
    assert [(c.line, c.tool, c.text, c.skills) for c in calls] == [
        (1, 'Bash', 'go test ./...', []),
        (6, 'Write', 'x = 1\n', ['code', 'software']),
    ]
    assert calls[0].day == '2026-03-01'


def test_only_reading_commands_count_and_relative_paths_do(tmp_path):
    reads = [
        tool('Bash', command='cat skills/demo/SKILL.md'),
        tool('Bash', command='ls /bundle/skills/other/SKILL.md'),
        tool('Bash', command='ls skills/sql/SKILL.md | head -1'),
        tool('Bash', command='nl -ba skills/sql/SKILL.md'),
        tool('Write', file_path='a.py', content='x'),
    ]
    lines = [line for b in reads for line in (assistant('m', b), result(b))]
    transcript = write(tmp_path / 'agent.jsonl', lines)
    calls = list(model_calls.iter_calls(transcript, 'm'))
    assert [c.skills for c in calls] == [[], ['demo'], ['demo'], ['demo'], ['demo', 'sql']]


def test_only_markdown_under_a_skill_counts_as_its_rules(tmp_path):
    reads = [
        tool('Read', file_path='/h/skills/demo/helper.py'),
        tool('Bash', command='cat skills/demo/helper.py'),
        tool('Read', file_path='/h/skills/demo/notes.md'),
    ]
    lines = [line for b in reads for line in (assistant('m', b), result(b))]
    write_tool = tool('Write', file_path='a.py', content='x')
    lines += [assistant('m', write_tool), result(write_tool)]
    transcript = write(tmp_path / 'agent.jsonl', lines)
    calls = list(model_calls.iter_calls(transcript, 'm'))
    assert [c.skills for c in calls] == [[], ['demo']]


def test_failed_tool_calls_are_dropped(tmp_path):
    failed = tool('Write', content='x')
    transcript = write(
        tmp_path / 'agent.jsonl', [assistant('m', failed), result(failed, error=True)]
    )
    assert list(model_calls.iter_calls(transcript, 'm')) == []


def test_calls_without_a_result_are_dropped(tmp_path):
    transcript = write(tmp_path / 'agent.jsonl', [assistant('m', tool('Write', content='x'))])
    assert list(model_calls.iter_calls(transcript, 'm')) == []


def test_a_skill_counts_only_for_calls_after_its_result(tmp_path):
    unanswered = tool('Read', file_path='/h/skills/lost/SKILL.md')
    failed = tool('Read', file_path='/h/skills/broken/SKILL.md')
    same = tool('Read', file_path='/h/skills/same/SKILL.md')
    early = tool('Write', file_path='a.py', content='x')
    later = tool('Write', file_path='b.py', content='y')
    transcript = write(
        tmp_path / 'agent.jsonl',
        [
            assistant('m', unanswered),
            assistant('m', failed),
            result(failed, error=True),
            assistant('m', same, early),
            result(same, early),
            assistant('m', later),
            result(later),
        ],
    )
    calls = list(model_calls.iter_calls(transcript, 'm'))
    assert [(c.text, c.skills) for c in calls] == [('x', []), ('y', ['same'])]


def user_text(text):
    return json.dumps(
        {'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'text', 'text': text}]}}
    )


def test_a_slash_command_load_counts_for_later_calls(tmp_path):
    early = tool('Write', file_path='a.py', content='x')
    later = tool('Write', file_path='b.py', content='y')
    transcript = write(
        tmp_path / 'agent.jsonl',
        [
            assistant('m', early),
            result(early),
            user_text('Base directory for this skill: /h/.claude/skills/demo\n\n# Demo'),
            assistant('m', later),
            result(later),
        ],
    )
    calls = list(model_calls.iter_calls(transcript, 'm'))
    assert [(c.text, c.skills) for c in calls] == [('x', []), ('y', ['demo'])]
