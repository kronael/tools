# pyright: basic
# ruff: noqa: ASYNC110 — subprocess polling and local artifact checks.
import asyncio
import json
import os
import traceback
from pathlib import Path
from time import monotonic

import pytest
from conftest import is_running
from llm_server.backends.claude import Claude
from llm_server.backends.model_types import ChatMessage
from llm_server.backends.model_types import Image
from llm_server.backends.model_types import ProviderError
from llm_server.backends.model_types import RefusalError
from llm_server.backends.model_types import RequestError
from llm_server.backends.model_types import Role
from llm_server.backends.model_types import Subtype

pytestmark = pytest.mark.asyncio
MODEL = Claude('sonnet', 'test-oauth', 4096)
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


@pytest.fixture(autouse=True)
def fake_executables(fake_claude, fake_codex):
    pass


async def ask(fake_claude, *, reasoning_effort='low', **kwargs):  # noqa: ARG001 -- fixture or callback signature
    return await MODEL.query(MESSAGES, reasoning_effort=reasoning_effort, **kwargs)


async def test_structured_request_preserves_prompts_restrictions_and_environment(
    fake_claude, monkeypatch, caplog, tmp_path
):
    inherited = {
        'LLM_TEST_SENTINEL': 'synthetic-deployment-value',
        'ANTHROPIC_API_KEY': 'synthetic-anthropic-key',
        'CLAUDECODE': 'synthetic-parent-session',
        'CLAUDE_CODE_USE_BEDROCK': '1',
        'CODEX_HOME': 'synthetic-codex-home',
        'OPENAI_API_KEY': 'synthetic-openai-key',
        'HTTPS_PROXY': 'http://proxy.example',
        'SSL_CERT_FILE': '/cert.pem',
    }
    overrides = {
        'CLAUDE_CODE_OAUTH_TOKEN': 'test-oauth',
        'CLAUDE_CODE_MAX_OUTPUT_TOKENS': '16384',
        'MAX_STRUCTURED_OUTPUT_RETRIES': '2',
        'CLAUDE_CODE_MAX_RETRIES': '0',
        'DISABLE_AUTOUPDATER': '1',
        'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1',
    }
    for name, value in inherited.items():
        monkeypatch.setenv(name, value)
    for name in overrides:
        monkeypatch.setenv(name, 'synthetic-conflicting-setting')
    parent_env = os.environ.copy()
    fake_claude.configure(
        capture_env=[*inherited, *overrides],
        response={
            'structured_output': {'answer': 0},
            'result': '',
            'num_turns': 2,
            'usage': {'input_tokens': 12, 'output_tokens': 7, 'secret': 'test-oauth'},
            'modelUsage': {'claude-sonnet-test': {}, 'claude-test-oauth': {}},
        },
    )
    reply = await Claude('sonnet', 'test-oauth', 16384, temp_dir=tmp_path).query(
        [
            *MESSAGES,
            ChatMessage(Role.SYSTEM, 'context'),
            ChatMessage(Role.USER, 'extra'),
        ],
        schema=SCHEMA,
        reasoning_effort='high',
    )
    assert reply.text == '{"answer": 0}'
    (call,) = fake_claude.read_calls()
    assert call['argv'] == [
        '-p',
        '--input-format',
        'text',
        '--output-format',
        'json',
        '--model',
        'sonnet',
        '--effort',
        'high',
        '--max-turns',
        '2',
        '--tools',
        '',
        '--no-session-persistence',
        '--safe-mode',
        '--restricted',
        '--setting-sources',
        '',
        '--strict-mcp-config',
        '--disable-slash-commands',
        '--no-chrome',
        '--permission-prompts',
        'none',
        '--json-schema',
        json.dumps(SCHEMA),
        '--system-prompt-file',
        call['argv'][-1],
    ]
    assert Path(call['argv'][-1]).parent == tmp_path
    assert not Path(call['argv'][-1]).exists()
    assert call['system_file'] == 'rate quickly\n\n---\n\ncontext'
    assert call['stdin'] == 'the article\n\n---\n\nextra'
    assert call['files'] == []
    assert Path(call['cwd']).parent == tmp_path
    assert not Path(call['cwd']).exists()
    env = call['env']
    for name, value in inherited.items():
        assert env[name] == value
    for name, value in overrides.items():
        assert env[name] == value
    parent_unchanged = os.environ == parent_env
    assert parent_unchanged
    diagnostics = reply.diagnostics
    assert diagnostics.elapsed >= 0
    assert diagnostics.exit_code == 0
    assert diagnostics.subtype is Subtype.SUCCESS
    assert diagnostics.is_error is False
    assert diagnostics.api_status is None
    assert diagnostics.turns == 2
    assert diagnostics.usage == {'input_tokens': 12, 'output_tokens': 7}
    assert diagnostics.models == ('claude-sonnet-test', 'claude-***REDACTED***')
    assert not caplog.text


async def test_text_request_uses_one_turn_and_preserves_text(fake_claude):
    reply = await ask(fake_claude)
    assert reply.text == 'because'
    (call,) = fake_claude.read_calls()
    assert '--json-schema' not in call['argv']
    assert call['argv'][call['argv'].index('--max-turns') + 1] == '1'


async def test_text_request_rejects_a_second_turn(fake_claude):
    fake_claude.configure(response={'num_turns': 2})
    with pytest.raises(ProviderError, match='Unsuccessful CLI result'):
        await ask(fake_claude)
    assert len(fake_claude.read_calls()) == 1


@pytest.mark.parametrize(
    ('response', 'error'),
    [
        ({'is_error': True}, ProviderError),
        *[
            ({'api_error_status': status}, RequestError)
            for status in (400, 401, 402, 403, 404, 422)
        ],
        *[({'api_error_status': status}, ProviderError) for status in (408, 429, 500, 529)],
        ({'code': 'usage_limit_reached'}, ProviderError),
        ({'error': 'rate_limit_error'}, ProviderError),
        ({'stop_reason': 'refusal'}, RefusalError),
        ({'subtype': 'error_refusal'}, RefusalError),
        ({'stop_reason': 'refusal', 'api_error_status': 529}, ProviderError),
        ({'stop_reason': 'refusal', 'api_error_status': 401}, RequestError),
        ({'api_error_status': 401, 'code': 'usage_limit'}, ProviderError),
        ({'subtype': 'error_max_turns'}, ProviderError),
        ({'subtype': 'error_max_structured_output_retries'}, ProviderError),
        ({'subtype': 'unknown'}, ProviderError),
        ({'type': 'assistant'}, ProviderError),
        ({'is_error': 'false'}, ProviderError),
        ({'api_error_status': '401'}, ProviderError),
        ({'stop_reason': 'max_tokens'}, ProviderError),
        ({'terminal_reason': 'interrupted'}, ProviderError),
        ({'permission_denials': [{'tool_name': 'Read'}]}, ProviderError),
        ({'errors': ['interrupted']}, ProviderError),
        ({'num_turns': 0}, ProviderError),
        ({'num_turns': 3}, ProviderError),
        ({'num_turns': True}, ProviderError),
        ({'structured_output': None}, ProviderError),
    ],
)
async def test_failed_responses_raise_classified_errors_without_retry(fake_claude, response, error):
    fake_claude.configure(response=response)
    with pytest.raises(error) as raised:
        await ask(fake_claude, schema=SCHEMA)
    assert raised.value.diagnostics is not None
    assert len(fake_claude.read_calls()) == 1
    assert all(not Path(call['cwd']).exists() for call in fake_claude.read_calls())


@pytest.mark.parametrize(
    'answer',
    [
        None,
        {},
        {'answer': True},
        {'answer': '1'},
        {'answer': -1},
        {'answer': 5},
        {'answer': 1, 'extra': 0},
        {'answer': float('nan')},
        {'answer': float('inf')},
    ],
)
async def test_invalid_structured_answers_fail_after_one_child(fake_claude, answer):
    fake_claude.configure(response={'structured_output': answer})
    with pytest.raises(ProviderError):
        await ask(fake_claude, schema=SCHEMA)
    assert len(fake_claude.read_calls()) == 1


@pytest.mark.parametrize(
    'stdout',
    [
        '',
        'not json',
        '[]',
        '{}',
        '{"type":"result","subtype":"success","is_error":false,"is_error":true}',
        '{"type":"result","subtype":"success","is_error":false,"usage":{"a":1,"a":2}}',
        *[
            '{"type":"result","subtype":"success","is_error":false,"result":"text","extra":'
            + value
            + '}'
            for value in ('NaN', 'Infinity', '-Infinity', '{"nested":[1e999]}')
        ],
    ],
)
async def test_malformed_results_exclude_payloads_from_errors(fake_claude, stdout):
    fake_claude.configure(stdout=stdout, stderr='test-oauth the article')
    with pytest.raises(ProviderError) as raised:
        await ask(fake_claude)
    trace = ''.join(traceback.format_exception(raised.value))
    assert 'test-oauth' not in trace
    assert 'the article' not in trace
    assert raised.value.diagnostics is not None
    assert raised.value.diagnostics.exit_code == 0
    assert len(fake_claude.read_calls()) == 1


@pytest.mark.parametrize(
    ('response', 'error'),
    [
        ({}, ProviderError),
        ({'api_error_status': 401}, RequestError),
        ({'api_error_status': 529}, ProviderError),
    ],
)
async def test_nonzero_exit_preserves_api_classification(fake_claude, response, error):
    fake_claude.configure(exit=1, response=response)
    with pytest.raises(error) as raised:
        await ask(fake_claude)
    assert raised.value.diagnostics.exit_code == 1


@pytest.mark.parametrize('result', ['', '   '])
async def test_empty_text_fails(fake_claude, result):
    fake_claude.configure(response={'result': result})
    with pytest.raises(ProviderError, match='Missing text'):
        await ask(fake_claude)


@pytest.mark.parametrize(
    'options',
    [
        {'schema': {'type': 'invalid'}},
        {'schema': {'minimum': float('nan')}},
        {'schema': {'minimum': float('inf')}},
    ],
)
async def test_invalid_options_start_no_child(fake_claude, options):
    with pytest.raises(RequestError):
        await ask(fake_claude, **options)
    assert fake_claude.read_calls() == []


async def test_missing_executable_permission_and_unsupported_flags_propagate(
    fake_claude,
):
    fake_claude.configure(stdout='', stderr='error: unknown option test-oauth', exit=1)
    with pytest.raises(RequestError, match='Unsupported Claude Code flag'):
        await ask(fake_claude)
    fake_claude.executable.unlink()
    with pytest.raises(FileNotFoundError):
        await ask(fake_claude)
    fake_claude.executable.mkdir()
    with pytest.raises(PermissionError):
        await ask(fake_claude)
    assert all(not Path(call['cwd']).exists() for call in fake_claude.read_calls())


async def test_diagnostics_bound_provider_fields_and_redact_credentials(fake_claude):
    fake_claude.configure(
        response={
            'subtype': 'the article test-oauth',
            'usage': {
                'input_tokens': True,
                'output_tokens': 'test-oauth',
                'secret': 10,
            },
            'modelUsage': {f'claude-{i}-test-oauth-' + 'x' * 200: {} for i in range(20)},
        }
    )
    with pytest.raises(ProviderError) as raised:
        await ask(fake_claude)
    diagnostics = raised.value.diagnostics
    assert diagnostics is not None
    assert diagnostics.subtype is Subtype.UNKNOWN
    assert diagnostics.usage == {}
    assert len(diagnostics.models) == 16
    assert all(len(name) <= 100 for name in diagnostics.models)
    trace = ''.join(traceback.format_exception(raised.value))
    assert 'test-oauth' not in repr(diagnostics) + trace
    assert 'the article' not in repr(diagnostics) + trace


@pytest.mark.parametrize('cancel', [False, True])
async def test_timeout_and_cancellation_reap_process_group_and_remove_cwd(fake_claude, cancel):
    fake_claude.configure(delay=60, ignore_term=True, descendant=True)
    task = asyncio.create_task(ask(fake_claude))
    descendant = fake_claude.home / 'descendant'
    async with asyncio.timeout(3):
        while not descendant.exists():
            await asyncio.sleep(0.005)
    started = monotonic()
    if cancel:
        task.cancel()
    with pytest.raises(asyncio.CancelledError if cancel else TimeoutError):
        async with asyncio.timeout(0.02 if not cancel else 7):
            await task
    assert 4.8 <= monotonic() - started < 7
    (call,) = fake_claude.read_calls()
    async with asyncio.timeout(5):
        while is_running(call['pid']) or is_running(int(descendant.read_text())):
            await asyncio.sleep(0.005)
    assert not Path(call['cwd']).exists()
    assert len(fake_claude.read_calls()) == 1


@pytest.mark.parametrize('error', [FileNotFoundError, ProcessLookupError])
async def test_is_running_handles_a_process_removed_during_stat_read(monkeypatch, error):
    def disappeared(path, *args, **kwargs):  # noqa: ARG001 -- fixture or callback signature
        raise error()

    monkeypatch.setattr(Path, 'read_text', disappeared)
    assert not is_running(123)


IMAGES = (Image('image-1.jpg', b'first-bytes'), Image('image-2.png', b'second-bytes'))
IMAGE_MESSAGES = [ChatMessage(Role.USER, 'Value [image-1.jpg] and [image-2.png]', IMAGES)]


async def test_images_are_written_to_the_working_directory_and_enable_the_read_tool(
    fake_claude, tmp_path
):
    fake_claude.configure(response={'num_turns': 3})
    reply = await Claude('sonnet', 'test-oauth', temp_dir=tmp_path).query(IMAGE_MESSAGES)
    assert reply.text == 'because'
    (call,) = fake_claude.read_calls()
    argv = call['argv']
    assert argv[argv.index('--tools') + 1] == 'Read'
    assert argv[argv.index('--max-turns') + 1] == '3'
    assert call['stdin'].startswith('Each name in square brackets below is an image file')
    assert call['stdin'].endswith('Value [image-1.jpg] and [image-2.png]')
    assert call['file_data'] == {
        'image-1.jpg': b'first-bytes'.hex(),
        'image-2.png': b'second-bytes'.hex(),
    }
    assert not Path(call['cwd']).exists()


async def test_image_turn_bound_rises_by_the_image_count(fake_claude):
    schema_turns = 2 + len(IMAGES)
    fake_claude.configure(response={'num_turns': schema_turns})
    await MODEL.query(IMAGE_MESSAGES, schema=SCHEMA)
    fake_claude.configure(response={'num_turns': schema_turns + 1})
    with pytest.raises(ProviderError, match='Unsuccessful CLI result'):
        await MODEL.query(IMAGE_MESSAGES, schema=SCHEMA)
    argv = fake_claude.read_calls()[0]['argv']
    assert argv[argv.index('--max-turns') + 1] == str(schema_turns)


async def test_requests_without_images_keep_tools_off_and_stdin_unchanged(fake_claude):
    await ask(fake_claude)
    (call,) = fake_claude.read_calls()
    assert call['argv'][call['argv'].index('--tools') + 1] == ''
    assert call['stdin'] == 'the article'
    assert call['files'] == []


async def test_cancellation_reaps_descendant_after_leader_exits(fake_claude):
    fake_claude.configure(descendant=True, exit_after_spawn=True)
    task = asyncio.create_task(ask(fake_claude))
    descendant = fake_claude.home / 'descendant'
    async with asyncio.timeout(5):
        while not descendant.exists():
            await asyncio.sleep(0.01)
    call = fake_claude.read_calls()[0]
    async with asyncio.timeout(5):
        while is_running(call['pid']):
            await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    async with asyncio.timeout(5):
        while is_running(int(descendant.read_text())):
            await asyncio.sleep(0.01)
    assert not Path(call['cwd']).exists()


async def test_text_response_rejects_tool_use_stop_reason(fake_claude):
    fake_claude.configure(response={'stop_reason': 'tool_use'})
    with pytest.raises(ProviderError):
        await ask(fake_claude)


async def test_text_response_at_max_tokens_returns_partial_text_as_length(fake_claude):
    fake_claude.configure(response={'stop_reason': 'max_tokens', 'result': 'partial'})
    reply = await ask(fake_claude)
    assert reply.text == 'partial'
    assert reply.finish_reason == 'length'
