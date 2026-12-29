# pyright: basic
import asyncio
import json
import os
import tomllib
import traceback
from pathlib import Path
from tempfile import gettempdir
from time import monotonic

import pytest
from conftest import is_running
from llm_server.backend import AuthError
from llm_server.backend import ChatMessage
from llm_server.backend import Image
from llm_server.backend import Provider
from llm_server.backend import ProviderError
from llm_server.backend import RequestError
from llm_server.backend import Role
from llm_server.backend import Subtype
from llm_server.backend import UsageLimitError
from llm_server.backend import prepare_messages
from llm_server.claude import Claude
from llm_server.codex import Codex

pytestmark = pytest.mark.asyncio
MESSAGES = [
    ChatMessage(Role.SYSTEM, 'rate quickly'),
    ChatMessage(Role.USER, 'the article'),
]
SCHEMA = {
    'type': 'object',
    'properties': {'answer': {'type': 'integer', 'minimum': 0, 'maximum': 4}},
    'required': ['answer'],
    'additionalProperties': False,
}
COMPLETED = {
    'type': 'turn.completed',
    'usage': {'input_tokens': 12, 'cached_input_tokens': 4, 'output_tokens': 7},
}


@pytest.fixture(autouse=True)
def fake_executables(fake_claude, fake_codex):
    pass


async def ask(fake_codex, *, schema=None, reasoning_effort='low'):
    return await Codex('gpt-test', fake_codex.home / 'codex').query(
        prepare_messages(MESSAGES, schema), schema=schema, reasoning_effort=reasoning_effort
    )


def assert_clean(fake_codex):
    for call in fake_codex.read_calls():
        assert not Path(call['cwd']).exists()
        for flag in '-o', '--output-schema':
            if flag in call['argv']:
                path = Path(call['argv'][call['argv'].index(flag) + 1])
                assert not path.exists()
                assert not path.parent.exists()
        settings = {}
        for index, arg in enumerate(call['argv']):
            if arg == '-c':
                settings.update(tomllib.loads(call['argv'][index + 1]))
        assert not Path(settings['model_instructions_file']).exists()


async def test_codex_arguments_environment_schema_and_answer_file(fake_codex, monkeypatch, caplog):
    inherited = {
        'LLM_TEST_SENTINEL': 'synthetic-deployment-value',
        'HTTPS_PROXY': 'http://proxy.example',
        'SSL_CERT_FILE': '/cert.pem',
    }
    for name in (
        'OPENAI_API_KEY',
        'OPENAI_BASE_URL',
        'CODEX_API_KEY',
        'CODEX_CONFIG',
        'ANTHROPIC_API_KEY',
        'CLAUDE_CODE_OAUTH_TOKEN',
        'CLAUDE_CODE_MAX_OUTPUT_TOKENS',
        'BASH_ENV',
        'PYTHONPATH',
    ):
        inherited[name] = 'synthetic-inherited-setting'
    for name, value in inherited.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv('CODEX_HOME', 'synthetic-conflicting-home')
    parent_env = os.environ.copy()
    fake_codex.configure(answer=' {"answer": 0}\n', capture_env=[*inherited, 'CODEX_HOME'])
    reply = await ask(fake_codex, schema=SCHEMA, reasoning_effort='high')
    assert reply.text == ' {"answer": 0}\n'
    (call,) = fake_codex.read_calls()
    args = call['argv']
    schema_file = args[args.index('--output-schema') + 1]
    answer_file = args[args.index('-o') + 1]
    instructions_option = next(arg for arg in args if arg.startswith('model_instructions_file='))
    assert args == [
        'exec',
        '--model',
        'gpt-test',
        '--sandbox',
        'read-only',
        '--ephemeral',
        '--skip-git-repo-check',
        '--ignore-user-config',
        '--ignore-rules',
        '--disable',
        'apps',
        '--disable',
        'browser_use',
        '--disable',
        'computer_use',
        '--disable',
        'image_generation',
        '--disable',
        'plugins',
        '--disable',
        'shell_tool',
        '--disable',
        'unified_exec',
        '--disable',
        'multi_agent',
        '--disable',
        'multi_agent_v2',
        '--disable',
        'view_image',
        '--disable',
        'goals',
        '--disable',
        'sleep_tool',
        '--disable',
        'skill_search',
        '--disable',
        'tool_suggest',
        '--disable',
        'code_mode_host',
        '--disable',
        'code_mode',
        '--disable',
        'code_mode_only',
        '--disable',
        'workspace_dependencies',
        '--disable',
        'hooks',
        '--json',
        '--color',
        'never',
        '-c',
        'model_reasoning_effort="high"',
        '-c',
        'forced_login_method="chatgpt"',
        '-c',
        'cli_auth_credentials_store="file"',
        '-c',
        'web_search="disabled"',
        '-c',
        'project_doc_max_bytes=0',
        '-c',
        'tools.experimental_request_user_input.enabled=false',
        '-c',
        'tools.update_plan.enabled=false',
        '-c',
        instructions_option,
        '--output-schema',
        schema_file,
        '-o',
        answer_file,
        '-',
    ]
    assert call['stdin'] == 'the article'
    assert call['schema'] == SCHEMA
    assert call['instructions'] == 'rate quickly'
    assert call['files'] == []
    cwd = Path(call['cwd'])
    assert cwd.parent == Path(gettempdir())
    assert Path(schema_file).parent == Path(answer_file).parent
    assert Path(schema_file).parent.parent == cwd.parent
    assert Path(schema_file).parent != cwd
    env = call['env']
    for name, value in inherited.items():
        assert env[name] == value
    assert env['CODEX_HOME'] == str(fake_codex.home / 'codex')
    parent_unchanged = os.environ == parent_env
    assert parent_unchanged
    assert reply.diagnostics.elapsed >= 0
    assert reply.diagnostics.exit_code == 0
    assert reply.diagnostics.subtype is Subtype.SUCCESS
    assert reply.diagnostics.is_error is False
    assert reply.diagnostics.turns == 1
    assert reply.diagnostics.usage == {
        'input_tokens': 12,
        'cache_read_input_tokens': 4,
        'cache_creation_input_tokens': 2,
        'output_tokens': 7,
        'reasoning_output_tokens': 5,
    }
    assert not caplog.text
    assert_clean(fake_codex)


async def test_text_uses_the_answer_file_and_never_progress_events(fake_codex):
    reply = await ask(fake_codex)
    assert reply.text == 'because'
    (call,) = fake_codex.read_calls()
    assert '--output-schema' not in call['argv']
    assert '-i' not in call['argv']
    assert call['files'] == []
    assert call['schema'] is None
    assert_clean(fake_codex)


async def test_an_unknown_progress_event_does_not_prevent_a_completed_answer(
    fake_codex,
):
    fake_codex.configure(
        stdout='\n'.join(
            json.dumps(event)
            for event in [
                {'type': 'future.event', 'extra': {'new': True}},
                COMPLETED,
            ]
        )
    )
    reply = await ask(fake_codex)
    assert reply.text == 'because'
    assert reply.diagnostics.subtype is Subtype.SUCCESS


async def test_system_instructions_are_valid_toml_without_shell_interpolation(
    fake_codex,
):
    system = 'quotes " \\ \n\r\t\b\f\x00\x1f\x7f café 😀 $(touch no) `touch no`'
    await Codex('gpt-test', fake_codex.home / 'codex').query(
        prepare_messages([ChatMessage(Role.SYSTEM, system), ChatMessage(Role.USER, 'hello')], None),
        reasoning_effort='medium',
    )
    (call,) = fake_codex.read_calls()
    args = call['argv']
    settings = tomllib.loads(
        '\n'.join(args[index + 1] for index, arg in enumerate(args) if arg == '-c')
    )
    assert settings == {
        'model_reasoning_effort': 'medium',
        'model_instructions_file': settings['model_instructions_file'],
        'forced_login_method': 'chatgpt',
        'cli_auth_credentials_store': 'file',
        'web_search': 'disabled',
        'project_doc_max_bytes': 0,
        'tools': {
            'experimental_request_user_input': {'enabled': False},
            'update_plan': {'enabled': False},
        },
    }
    assert call['instructions'] == system
    assert call['files'] == []


@pytest.mark.parametrize('provider', [Provider.CLAUDE, Provider.CODEX])
async def test_two_rounds_replay_history_in_order_in_fresh_children(
    fake_claude,
    fake_codex,
    provider,
):
    fake = fake_claude if provider is Provider.CLAUDE else fake_codex
    model = (
        Claude('sonnet', 'test-oauth')
        if provider is Provider.CLAUDE
        else Codex('gpt-test', fake.home / 'codex')
    )
    messages = [ChatMessage(Role.SYSTEM, 'first'), ChatMessage(Role.USER, 'one')]
    first = await model.query(
        prepare_messages(messages, None),
        reasoning_effort='low',
    )
    messages.extend(
        [
            ChatMessage(Role.ASSISTANT, first.text),
            ChatMessage(Role.SYSTEM, 'second'),
            ChatMessage(Role.USER, 'two'),
        ]
    )
    if provider is Provider.CLAUDE:
        fake.configure(response={'result': 'second reply'})
    else:
        fake.configure(answer='second reply')
    second = await model.query(prepare_messages(messages, None), reasoning_effort='low')
    assert second.text == 'second reply'
    one, two = fake.read_calls()
    assert one['stdin'] == 'one'
    assert json.loads(two['stdin']) == [
        {'role': 'user', 'content': 'one'},
        {'role': 'assistant', 'content': 'because'},
        {'role': 'user', 'content': 'two'},
    ]
    assert one['cwd'] != two['cwd']
    assert not Path(one['cwd']).exists()
    assert not Path(two['cwd']).exists()
    assert one['pid'] != two['pid']
    if provider is Provider.CLAUDE:
        assert two['system_file'] == 'first\n\n---\n\nsecond'
    else:
        assert two['instructions'] == 'first\n\n---\n\nsecond'


@pytest.mark.parametrize(
    'answer',
    [
        '',
        '  ',
        'null',
        '{}',
        '{"answer": true}',
        '{"answer": "1"}',
        '{"answer": -1}',
        '{"answer": 5}',
        '{"answer": 1, "extra": 0}',
        '{"answer": 0, "answer": 1}',
        '{"answer": NaN}',
        '{"answer": Infinity}',
        '{"answer": 1e999}',
        '{"answer": 1, "nested": {"a": 0, "a": 1}}',
    ],
)
async def test_invalid_structured_answer_fails_once_and_removes_files(fake_codex, answer):
    fake_codex.configure(answer=answer)
    with pytest.raises(ProviderError):
        await ask(fake_codex, schema=SCHEMA)
    assert len(fake_codex.read_calls()) == 1
    assert_clean(fake_codex)


@pytest.mark.parametrize(
    'stdout',
    [
        '',
        'not json',
        '[]',
        '{}',
        '{"type": false}',
        '{"type":"turn.completed"}',
        '{"type":"turn.completed","type":"turn.failed"}',
        '{"type":"turn.completed","usage":{"input_tokens":1,"cached_input_tokens":0,"output_tokens":1,"extra":NaN}}',
        '{"type":"item.completed","item":{"a":0,"a":1}}',
    ],
)
async def test_invalid_events_never_return_the_answer(fake_codex, stdout):
    fake_codex.configure(stdout=stdout, stderr='secret the article')
    with pytest.raises(ProviderError) as raised:
        await ask(fake_codex)
    assert raised.value.diagnostics is not None
    assert raised.value.diagnostics.exit_code == 0
    trace = ''.join(traceback.format_exception(raised.value))
    assert 'secret' not in trace
    assert 'the article' not in trace
    assert_clean(fake_codex)


@pytest.mark.parametrize(
    'events',
    [
        [{'type': 'turn.started'}],
        [COMPLETED, COMPLETED],
        [COMPLETED, {'type': 'turn.started'}],
        [{'type': 'turn.failed', 'error': {'message': 'secret the article'}}],
        [{'type': 'error', 'message': 'secret the article'}, COMPLETED],
        [{'type': 'turn.completed', 'usage': {}}],
        [
            {
                'type': 'turn.completed',
                'usage': {
                    'input_tokens': True,
                    'cached_input_tokens': 0,
                    'output_tokens': 1,
                },
            }
        ],
    ],
)
async def test_unsuccessful_events_fail_without_retry_and_hide_details(fake_codex, events):
    fake_codex.configure(events=events)
    with pytest.raises(ProviderError) as raised:
        await ask(fake_codex)
    assert len(fake_codex.read_calls()) == 1
    assert raised.value.diagnostics is not None
    trace = ''.join(traceback.format_exception(raised.value))
    assert 'secret' not in trace + repr(raised.value.diagnostics)
    assert 'the article' not in trace + repr(raised.value.diagnostics)
    assert_clean(fake_codex)


@pytest.mark.parametrize(
    ('message', 'error'),
    [
        ('unexpected status 401 Unauthorized secret', AuthError),
        ('unexpected status 403 Forbidden secret', AuthError),
        ('authentication failed secret', AuthError),
        ('Not logged in secret', AuthError),
        ('Your access token could not be refreshed. Please log out and sign in again.', AuthError),
        ('Invalid request: authentication field is not supported secret', RequestError),
        ('HTTP 403: not logged in, see usage limit secret', AuthError),
        ('HTTP 400: authentication field is not supported secret', RequestError),
        ('invalid model secret', RequestError),
        ('invalid request secret', RequestError),
        ('rate limit secret', UsageLimitError),
        ('usage limit secret', UsageLimitError),
        ('unexpected status 429 Too Many Requests secret', UsageLimitError),
        ('unexpected status 503 secret', ProviderError),
        ('unexpected status 408 secret', ProviderError),
        ('unexpected status 401; unexpected status 529 secret', ProviderError),
        ('authentication failed; usage limit secret', UsageLimitError),
        ('HTTP 404: see usage limit secret', ProviderError),
        ('HTTP 418; HTTP 400 secret', RequestError),
        ('HTTP 418; HTTP 401 secret', AuthError),
        ('model-test-401500 failed secret', ProviderError),
    ],
)
async def test_provider_errors_are_classified_without_raw_messages(fake_codex, message, error):
    fake_codex.configure(
        events=[{'type': 'turn.failed', 'error': {'message': message}}],
        exit=1,
        stderr='Error: Not logged in',
    )
    with pytest.raises(error) as raised:
        await ask(fake_codex)
    assert raised.type is error
    assert raised.value.diagnostics.exit_code == 1
    assert raised.value.diagnostics.is_error is True
    assert raised.value.diagnostics.subtype is Subtype.ERROR_DURING_EXECUTION
    assert 'secret' not in ''.join(traceback.format_exception(raised.value))
    assert len(fake_codex.read_calls()) == 1
    assert_clean(fake_codex)


@pytest.mark.parametrize('status', [400, 401, 402, 403, 404, 422, 408, 429, 500, 529])
async def test_codex_errors_preserve_http_status_in_diagnostics(fake_codex, status):
    fake_codex.configure(
        events=[
            {
                'type': 'error',
                'message': f'unexpected status {status} secret',
            }
        ]
    )
    error = (
        AuthError
        if status in {401, 403}
        else RequestError
        if status in {400, 402, 404, 422}
        else UsageLimitError
        if status == 429
        else ProviderError
    )
    with pytest.raises(error) as raised:
        await ask(fake_codex)
    assert raised.type is error
    assert raised.value.diagnostics is not None
    assert raised.value.diagnostics.api_status == status
    assert 'secret' not in repr(raised.value.diagnostics)


@pytest.mark.parametrize(
    'config',
    [
        {'exit': 1},
        {'missing_answer': True},
        {'answer': ''},
        {'answer': ' \n'},
        {'answer_bytes': [255, 254]},
    ],
)
async def test_success_requires_exit_zero_and_a_nonempty_answer(fake_codex, config):
    fake_codex.configure(**config)
    with pytest.raises(ProviderError):
        await ask(fake_codex)
    assert_clean(fake_codex)


async def test_codex_executable_errors_and_unsupported_flags_propagate(fake_codex):
    fake_codex.configure(stdout='', stderr='error: unexpected argument secret', exit=2)
    with pytest.raises(RequestError, match='Unsupported Codex flag'):
        await ask(fake_codex, schema=SCHEMA)
    fake_codex.executable.unlink()
    with pytest.raises(FileNotFoundError):
        await ask(fake_codex, schema=SCHEMA)
    fake_codex.executable.mkdir()
    with pytest.raises(PermissionError):
        await ask(fake_codex, schema=SCHEMA)
    assert_clean(fake_codex)


@pytest.mark.parametrize('cancel', [False, True])
async def test_codex_cancel_and_timeout_kill_the_group_and_remove_artifacts(fake_codex, cancel):
    fake_codex.configure(delay=60, ignore_term=True, descendant=True)
    task = asyncio.create_task(ask(fake_codex, schema=SCHEMA))
    descendant = fake_codex.home / 'codex-descendant'
    async with asyncio.timeout(3):
        while not descendant.exists():  # noqa: ASYNC110 -- polling child process
            await asyncio.sleep(0.005)
    started = monotonic()
    if cancel:
        task.cancel()
    with pytest.raises(asyncio.CancelledError if cancel else TimeoutError):
        async with asyncio.timeout(7 if cancel else 0.02):
            await task
    assert 4.8 <= monotonic() - started < 7
    (call,) = fake_codex.read_calls()
    async with asyncio.timeout(5):
        while is_running(call['pid']) or is_running(int(descendant.read_text())):  # noqa: ASYNC110 -- polling child process
            await asyncio.sleep(0.005)
    assert len(fake_codex.read_calls()) == 1
    assert_clean(fake_codex)


async def test_images_are_attached_with_the_image_flag_before_the_prompt_arguments(
    fake_codex, tmp_path
):
    images = (
        Image('image-1.jpg', b'first-bytes'),
        Image('image-2.png', b'second-bytes'),
    )
    messages = [ChatMessage(Role.USER, 'Value [image-1.jpg] and [image-2.png]', images)]
    fake_codex.configure(answer='{"answer": 4}')
    await Codex('gpt-test', fake_codex.home / 'codex', temp_dir=tmp_path).query(
        prepare_messages(messages, SCHEMA), schema=SCHEMA
    )
    (call,) = fake_codex.read_calls()
    argv = call['argv']
    cwd = Path(call['cwd']).resolve()
    assert argv[-7:-3] == [
        '-i',
        str(cwd / 'image-1.jpg'),
        '-i',
        str(cwd / 'image-2.png'),
    ]
    assert argv[-3] == '-o'
    assert argv[-1] == '-'
    assert call['file_data'] == {
        'image-1.jpg': b'first-bytes'.hex(),
        'image-2.png': b'second-bytes'.hex(),
    }
    assert call['stdin'] == 'Value [image-1.jpg] and [image-2.png]'
    assert_clean(fake_codex)
