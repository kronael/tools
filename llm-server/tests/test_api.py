# pyright: basic
import base64
import json
import logging
from time import time

import pytest
from aiohttp.test_utils import TestClient
from aiohttp.test_utils import TestServer
from llm_server import limits
from llm_server.app import CLIENTS_KEY
from llm_server.config import Configuration
from llm_server.config import load_config
from llm_server.main import build_app
from openai import AsyncOpenAI


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv('PREFIX', str(tmp_path))
    return Configuration.model_validate(
        {
            'server': {'host': '127.0.0.1', 'port': 49198},
            'paths': {'key_dir': str(tmp_path)},
            'secrets': {'claude_code_oauth_token': 'synthetic-oauth'},
            'model': [
                {
                    'name': name,
                    'bucket_burst': 100,
                    'bucket_rate_seconds': 0.001,
                }
                for name in ['claude/sonnet', 'claude/haiku', 'codex/gpt-test']
            ],
        }
    )


@pytest.fixture
async def client(cfg, fake_claude, fake_codex):  # noqa: ARG001 -- fixture or callback signature
    async with TestClient(TestServer(build_app(cfg))) as client:
        yield client


def body(model='claude/sonnet', **kwargs):
    return {
        'model': model,
        'messages': [{'role': 'user', 'content': 'hello'}],
        **kwargs,
    }


@pytest.mark.parametrize('model', ['claude/sonnet', 'codex/gpt-test'])
async def test_completions_maps_text_history_and_usage(
    client, fake_claude, fake_codex, model, caplog
):
    caplog.set_level(logging.INFO, logger='llm_server.limits')
    fake_claude.configure(
        response={
            'usage': {
                'input_tokens': 12,
                'output_tokens': 7,
                'cache_read_input_tokens': 4,
                'cache_creation_input_tokens': 3,
            }
        }
    )
    response = await client.post(
        '/v1/chat/completions',
        json={
            'model': model,
            'messages': [
                {'role': 'system', 'content': 'Use my prompt.'},
                {'role': 'user', 'content': 'one'},
                {'role': 'assistant', 'content': 'first answer'},
                {'role': 'user', 'content': 'two'},
            ],
        },
    )
    assert response.status == 200
    out = await response.json()
    assert out['id'].startswith('chatcmpl-')
    assert abs(out['created'] - time()) < 5
    assert out['object'] == 'chat.completion'
    assert out['model'] == model
    assert out['choices'] == [
        {
            'index': 0,
            'message': {'role': 'assistant', 'content': 'because'},
            'finish_reason': 'stop',
            'logprobs': None,
        }
    ]
    prompt = 19 if model.startswith('claude/') else 12
    assert out['usage'] == {
        'prompt_tokens': prompt,
        'completion_tokens': 7,
        'total_tokens': prompt + 7,
    }
    fake = fake_claude if model.startswith('claude/') else fake_codex
    (call,) = fake.read_calls()
    assert json.loads(call['stdin']) == [
        {'role': 'user', 'content': 'one'},
        {'role': 'assistant', 'content': 'first answer'},
        {'role': 'user', 'content': 'two'},
    ]
    (record,) = [record for record in caplog.records if record.name == 'llm_server.limits']
    assert record.args[:2] == (model, None)
    assert 0 <= record.args[2] < 1
    assert record.args[3:8] == (0, 'success', False, None, 1)
    expected_usage = (
        {
            'input_tokens': 12,
            'output_tokens': 7,
            'cache_read_input_tokens': 4,
            'cache_creation_input_tokens': 3,
        }
        if model.startswith('claude/')
        else {
            'input_tokens': 12,
            'output_tokens': 7,
            'cache_read_input_tokens': 4,
            'cache_creation_input_tokens': 2,
            'reasoning_output_tokens': 5,
        }
    )
    assert record.args[8:] == (expected_usage, [])
    assert 'Use my prompt.' not in record.getMessage()
    assert 'synthetic-oauth' not in record.getMessage()


@pytest.mark.parametrize('model', ['claude/sonnet', 'codex/gpt-test'])
@pytest.mark.parametrize('kind', ['json_schema', 'json_object'])
async def test_structured_formats_pass_the_output_contract_to_the_cli(
    client, fake_claude, fake_codex, model, kind
):
    schema = {
        'type': 'object',
        'properties': {'answer': {'type': 'integer'}},
        'required': ['answer'],
        'additionalProperties': False,
    }
    fake_claude.configure(response={'structured_output': {'answer': 4}})
    fake_codex.configure(answer='{"answer":4}')
    response_format = {'type': kind}
    if kind == 'json_schema':
        response_format['json_schema'] = {
            'name': 'answer',
            'description': 'An answer',
            'schema': schema,
            'strict': True,
        }
    response = await client.post(
        '/v1/chat/completions', json=body(model, response_format=response_format)
    )
    assert response.status == 200
    out = await response.json()
    assert json.loads(out['choices'][0]['message']['content']) == {'answer': 4}
    expected = schema if kind == 'json_schema' else {'type': 'object'}
    if model.startswith('claude/'):
        args = fake_claude.read_calls()[0]['argv']
        assert json.loads(args[args.index('--json-schema') + 1]) == expected
    else:
        call = fake_codex.read_calls()[0]
        if kind == 'json_object':
            assert call['schema'] is None
            assert 'Respond with one JSON object and no other text.' in call['instructions']
        else:
            assert call['schema'] == expected


@pytest.mark.parametrize(
    'changes',
    [
        {'stream': True},
        {'model': 'unknown'},
        {'response_format': {'type': 'json_schema', 'json_schema': {'name': 'answer'}}},
        {'messages': [{'role': 'tool', 'content': 'hello'}]},
        {'messages': [{'role': 'user', 'content': 1}]},
        {
            'messages': [
                {
                    'role': 'user',
                    'content': [{'type': 'image_url', 'image_url': {'url': 'x'}}],
                }
            ]
        },
        {'messages': [{'role': 'assistant', 'content': None}]},
        {'model': ''},
        {'reasoning_effort': 'invalid'},
        {'model': 'codex/gpt-test', 'max_tokens': 12},
        {'response_format': {'type': 'unsupported'}},
        {
            'response_format': {
                'type': 'json_schema',
                'json_schema': {'name': 'answer', 'schema': None},
            }
        },
        {
            'messages': [
                {
                    'role': 'user',
                    'content': [
                        {'type': 'input_audio', 'input_audio': {'data': 'AAAA', 'format': 'wav'}}
                    ],
                }
            ]
        },
        {
            'response_format': {
                'type': 'json_schema',
                'json_schema': {
                    'name': 'bad',
                    'schema': {'type': 'invalid'},
                },
            }
        },
    ],
)
async def test_invalid_requests_return_openai_400_without_starting_a_cli(
    client, fake_claude, fake_codex, changes
):
    clients = client.server.app[CLIENTS_KEY]
    budgets = [chat.bucket.bucket for chat in clients.values()]
    response = await client.post('/v1/chat/completions', json=body() | changes)
    assert response.status == 400
    out = await response.json()
    assert out['error']['type'] == 'invalid_request_error'
    assert out['error']['code'] == 'invalid_request'
    assert isinstance(out['error']['message'], str)
    assert fake_claude.read_calls() == fake_codex.read_calls() == []
    assert [chat.bucket.bucket for chat in clients.values()] == budgets


@pytest.mark.parametrize('payload', ['{', '[]', 'null', '{"model":NaN}'])
async def test_malformed_json_returns_openai_400(client, payload):
    response = await client.post('/v1/chat/completions', data=payload)
    assert response.status == 400
    assert (await response.json())['error']['type'] == 'invalid_request_error'


@pytest.mark.parametrize(
    'changes',
    [
        {'model': {'synthetic-credential': 'synthetic-prompt'}},
        {'messages': [{'role': 'synthetic-credential', 'content': 'synthetic-prompt'}]},
        {
            'response_format': {
                'type': 'json_schema',
                'json_schema': {'name': 'answer', 'schema': 'synthetic-prompt'},
            }
        },
    ],
)
async def test_validation_errors_hide_inputs_and_do_not_start_clis(
    client, fake_claude, fake_codex, changes
):
    response = await client.post('/v1/chat/completions', json=body() | changes)
    assert response.status == 400
    out = await response.json()
    assert out['error']['type'] == 'invalid_request_error'
    assert 'synthetic-credential' not in out['error']['message']
    assert 'synthetic-prompt' not in out['error']['message']
    assert fake_claude.read_calls() == fake_codex.read_calls() == []


async def test_sdk_options_and_text_parts_reach_the_cli(client, fake_claude):
    response = await client.post(
        '/v1/chat/completions',
        json=body(
            temperature=0,
            stream=None,
            tools=[],
            response_format={'type': 'text'},
            messages=[
                {'role': 'developer', 'content': 'Use my prompt.'},
                *[{'role': 'user', 'content': 'hello', 'name': 'caller'}] * 129,
                {'role': 'assistant', 'content': [{'type': 'text', 'text': 'answer'}]},
            ],
        ),
    )
    assert response.status == 200
    assert (await response.json())['choices'][0]['message']['content'] == 'because'
    (call,) = fake_claude.read_calls()
    history = json.loads(call['stdin'])
    assert len(history) == 130
    assert history[-1] == {'role': 'assistant', 'content': 'answer'}
    assert call['system_file'] == 'Use my prompt.'


@pytest.mark.parametrize('name', ['', 'a' * 65, 'answer.name'])
async def test_schema_names_are_metadata_only(client, fake_claude, name):
    fake_claude.configure(response={'structured_output': {'answer': 4}})
    response = await client.post(
        '/v1/chat/completions',
        json=body(
            response_format={
                'type': 'json_schema',
                'json_schema': {'name': name, 'schema': {}},
            }
        ),
    )
    assert response.status == 200
    assert json.loads((await response.json())['choices'][0]['message']['content']) == {'answer': 4}


async def test_max_tokens_limits_only_the_current_claude_request(client, fake_claude):
    for limit in 32, 4097, None:
        response = await client.post('/v1/chat/completions', json=body(max_tokens=limit))
        assert response.status == 200
    calls = fake_claude.read_calls()
    assert [call['env'].get('CLAUDE_CODE_MAX_OUTPUT_TOKENS') for call in calls] == [
        '32',
        '4097',
        None,
    ]


async def test_quota_returns_retry_after_and_marks_shared_models_unready(client, fake_claude):
    fake_claude.configure(response={'is_error': True, 'api_error_status': 429})
    for model in 'claude/sonnet', 'claude/haiku':
        response = await client.post('/v1/chat/completions', json=body(model))
        assert response.status == 429
        retry_after = response.headers['Retry-After']
        assert 1 <= int(retry_after) <= 60
        assert await response.json() == {
            'error': {
                'message': f'Claude usage or rate limit reached; retry after {retry_after} s',
                'type': 'rate_limit_error',
                'code': 'rate_limit_exceeded',
                'param': None,
            }
        }
    assert len(fake_claude.read_calls()) == 1
    response = await client.get('/ready')
    assert response.status == 503
    assert await response.json() == {'unready': ['claude/sonnet', 'claude/haiku']}
    response = await client.post('/v1/chat/completions', json=body('codex/gpt-test'))
    assert response.status == 200


@pytest.mark.parametrize('model', ['claude/sonnet', 'codex/gpt-test'])
async def test_empty_bucket_returns_429_without_cli_or_cooldown_and_recovers(
    cfg, fake_claude, fake_codex, monkeypatch, model
):
    now = [0]
    monkeypatch.setattr(limits, 'monotonic_ns', lambda: now[0])
    for config in cfg.model:
        config.bucket_burst = 1
        config.bucket_rate_seconds = 60.25
    app = build_app(cfg)
    async with TestClient(TestServer(app)) as client:
        response = await client.post('/v1/chat/completions', json=body(model))
        assert response.status == 200
        fake = fake_claude if model.startswith('claude/') else fake_codex
        for _ in range(8):
            response = await client.post('/v1/chat/completions', json=body(model))
            assert response.status == 429
            assert response.headers['Retry-After'] == '61'
            assert await response.json() == {
                'error': {
                    'message': f'Request budget of {model} spent; retry after 61 s',
                    'type': 'rate_limit_error',
                    'code': 'rate_limit_exceeded',
                    'param': None,
                }
            }
        assert len(fake.read_calls()) == 1
        chat = app[CLIENTS_KEY][model]
        assert chat.bucket.bucket == 0
        assert chat.credential.until == 0
        response = await client.get('/ready')
        assert response.status == 200
        assert await response.json() == {'unready': []}
        other = 'claude/haiku' if model.startswith('claude/') else 'claude/sonnet'
        response = await client.post('/v1/chat/completions', json=body(other))
        assert response.status == 200
        count = len(fake.read_calls())
        now[0] = 60_000_000_000
        response = await client.post('/v1/chat/completions', json=body(model))
        assert response.status == 429
        assert response.headers['Retry-After'] == '1'
        assert len(fake.read_calls()) == count
        now[0] = 60_250_000_000
        response = await client.post('/v1/chat/completions', json=body(model))
        assert response.status == 200
        assert len(fake.read_calls()) == count + 1


@pytest.mark.parametrize('failure', ['crash', 'missing', 'timeout', 'invalid-answer', 'unfinished'])
async def test_provider_failures_use_openai_server_errors(
    client, fake_claude, failure, monkeypatch
):
    if failure == 'missing':
        fake_claude.executable.unlink()
        expected = 503
    elif failure == 'timeout':
        fake_claude.configure(delay=60)
        monkeypatch.setattr(limits, 'DEADLINE_SECONDS', 2)
        expected = 504
    elif failure == 'unfinished':
        fake_claude.configure(response={'terminal_reason': 'max_turns'})
        expected = 502
    else:
        fake_claude.configure(stdout='not json', exit=1 if failure == 'crash' else 0)
        expected = 502
    response = await client.post('/v1/chat/completions', json=body())
    assert response.status == expected
    out = await response.json()
    assert out['error']['type'] == 'server_error'
    if failure == 'missing':
        assert out['error']['code'] == 'unavailable'
    assert 'hello' not in out['error']['message']
    assert len(fake_claude.read_calls()) == (0 if failure == 'missing' else 1)


async def test_models_and_ready_do_not_probe_clis(client, fake_claude, fake_codex):
    response = await client.get('/v1/models')
    assert response.status == 200
    assert await response.json() == {
        'object': 'list',
        'data': [
            {'id': name, 'object': 'model', 'created': 0, 'owned_by': 'llm-server'}
            for name in ['claude/sonnet', 'claude/haiku', 'codex/gpt-test']
        ],
    }
    response = await client.get('/ready')
    assert response.status == 200
    assert await response.json() == {'unready': []}
    assert fake_claude.read_calls() == fake_codex.read_calls() == []


async def test_official_openai_python_client_calls_the_server(client):
    async with AsyncOpenAI(
        base_url=str(client.make_url('/v1')),
        api_key='local',
        max_retries=0,
        _strict_response_validation=True,
    ) as sdk:
        models = await sdk.models.list()
        assert [model.id for model in models.data] == [
            'claude/sonnet',
            'claude/haiku',
            'codex/gpt-test',
        ]
        out = await sdk.chat.completions.create(
            model='claude/sonnet',
            messages=[{'role': 'user', 'content': 'hello'}],
            stream=False,
        )
        assert out.choices[0].message.content == 'because'
        assert out.choices[0].finish_reason == 'stop'


@pytest.mark.parametrize('model', ['claude/sonnet', 'codex/gpt-test'])
async def test_request_reasoning_effort_reaches_the_cli_and_omission_uses_its_default(
    client, fake_claude, fake_codex, model
):
    efforts = ['none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max', None]
    for effort in efforts:
        response = await client.post(
            '/v1/chat/completions', json=body(model, reasoning_effort=effort)
        )
        assert response.status == 200
    response = await client.post('/v1/chat/completions', json=body(model))
    assert response.status == 200
    fake = fake_claude if model.startswith('claude/') else fake_codex
    for call, effort in zip(fake.read_calls(), [*efforts, None], strict=True):
        args = call['argv']
        if model.startswith('claude/'):
            if effort is None:
                assert '--effort' not in args
            else:
                assert args[args.index('--effort') + 1] == effort
        elif effort is None:
            assert not any(arg.startswith('model_reasoning_effort=') for arg in args)
        else:
            assert f'model_reasoning_effort="{effort}"' in args


async def test_startup_loads_key_dir_secrets(cfg, tmp_path, fake_claude):  # noqa: ARG001 -- fixture or callback signature
    path = tmp_path / 'config.toml'
    path.write_text(
        '[server]\nhost="127.0.0.1"\nport=49198\n'
        f'[paths]\nkey_dir="{tmp_path}"\n'
        '[[model]]\nname="claude/sonnet"\n'
    )
    (tmp_path / 'secrets.toml').write_text('claude_code_oauth_token="from-key-dir"\n')
    config = load_config(str(path))
    async with TestClient(TestServer(build_app(config))) as client:
        response = await client.post('/v1/chat/completions', json=body())
        assert response.status == 200
    expected = 'from-key-dir'
    assert fake_claude.read_calls()[0]['env']['CLAUDE_CODE_OAUTH_TOKEN'] == expected


async def test_example_config_loads_secrets_and_derives_codex_login_home(
    tmp_path, monkeypatch, pytestconfig, fake_claude, fake_codex
):
    monkeypatch.setenv('PREFIX', str(tmp_path))
    key_dir = tmp_path / 'key/llm_server'
    key_dir.mkdir(parents=True)
    (key_dir / 'secrets.toml').write_text('claude_code_oauth_token="from-key-dir"\n')
    config = load_config(str(pytestconfig.rootpath / 'config.example.toml'))
    assert 'from-key-dir' not in repr(config)
    assert 'from-key-dir' not in config.model_dump_json()
    async with TestClient(TestServer(build_app(config))) as client:
        response = await client.post('/v1/chat/completions', json=body())
        assert response.status == 200
        response = await client.post('/v1/chat/completions', json=body('codex/gpt-6.2-sol'))
        assert response.status == 200
    expected = 'from-key-dir'
    assert fake_claude.read_calls()[0]['env']['CLAUDE_CODE_OAUTH_TOKEN'] == expected
    assert fake_codex.read_calls()[0]['env']['CODEX_HOME'] == str(
        tmp_path / 'spool/llm_server/codex'
    )
    for fake in fake_claude, fake_codex:
        assert fake.read_calls()[0]['cwd'].startswith(str(tmp_path / 'spool/llm_server'))


def test_duplicate_model_names_fail_startup(cfg):
    data = cfg.model_dump()
    data['model'].append(data['model'][0])
    with pytest.raises(ValueError, match='Duplicate model name'):
        Configuration.model_validate(data)


def image_url(media_type='image/png', data=b'synthetic-image'):
    return f'data:{media_type};base64,{base64.b64encode(data).decode()}'


def image_body(*urls, model='claude/sonnet', **kwargs):
    parts = [{'type': 'text', 'text': 'Value these'}]
    parts += [{'type': 'image_url', 'image_url': {'url': url, 'detail': 'high'}} for url in urls]
    return body(model, messages=[{'role': 'user', 'content': parts}], **kwargs)


async def test_image_parts_become_named_files_and_bracketed_names(client, fake_claude):
    first = b'first-bytes'
    second = b'second-bytes'
    response = await client.post(
        '/v1/chat/completions',
        json=body(
            messages=[
                {
                    'role': 'user',
                    'content': [
                        {'type': 'text', 'text': 'Compare '},
                        {
                            'type': 'image_url',
                            'image_url': {'url': image_url('image/jpeg', first)},
                        },
                        {'type': 'text', 'text': ' with '},
                        {
                            'type': 'image_url',
                            'image_url': {'url': image_url('image/webp', second)},
                        },
                    ],
                }
            ]
        ),
    )
    assert response.status == 200
    (call,) = fake_claude.read_calls()
    assert call['stdin'].endswith('Compare [image-1.jpg] with [image-2.webp]')
    assert call['file_data'] == {
        'image-1.jpg': first.hex(),
        'image-2.webp': second.hex(),
    }


async def test_images_are_numbered_across_messages_and_reach_codex(client, fake_codex):
    response = await client.post(
        '/v1/chat/completions',
        json=body(
            'codex/gpt-test',
            messages=[
                {
                    'role': 'user',
                    'content': [
                        {
                            'type': 'image_url',
                            'image_url': {'url': image_url('image/gif')},
                        }
                    ],
                },
                {'role': 'assistant', 'content': 'seen'},
                {
                    'role': 'user',
                    'content': [{'type': 'image_url', 'image_url': {'url': image_url()}}],
                },
            ],
        ),
    )
    assert response.status == 200
    (call,) = fake_codex.read_calls()
    assert [message['content'] for message in json.loads(call['stdin'])] == [
        '[image-1.gif]',
        'seen',
        '[image-2.png]',
    ]
    assert sorted(call['file_data']) == ['image-1.gif', 'image-2.png']


@pytest.mark.parametrize(
    'url',
    [
        'https://example.com/photo.png',
        image_url('image/svg+xml'),
        image_url('application/pdf'),
        'data:image/png;base64,not*base64',
        'data:image/png;base64,é',
        'data:image/png;base64,',
        'data:image/png,AAAA',
        'image/png;base64,AAAA',
    ],
)
async def test_invalid_image_urls_return_400_without_starting_a_cli(
    client, fake_claude, fake_codex, url
):
    response = await client.post('/v1/chat/completions', json=image_body(url))
    assert response.status == 400
    out = await response.json()
    assert out['error']['message'].startswith('Images must be base64 data URLs of image/jpeg')
    assert fake_claude.read_calls() == fake_codex.read_calls() == []


async def test_a_body_over_one_mib_with_an_image_is_accepted(client, fake_claude):
    data = b'x' * (1024 * 1024 + 1)
    response = await client.post('/v1/chat/completions', json=image_body(image_url(data=data)))
    assert response.status == 200
    (call,) = fake_claude.read_calls()
    assert call['file_data'] == {'image-1.png': data.hex()}


async def test_two_images_and_a_json_schema_reach_claude(client, fake_claude):
    fake_claude.configure(response={'structured_output': {'answer': 4}, 'num_turns': 4})
    response = await client.post(
        '/v1/chat/completions',
        json=image_body(
            image_url(),
            image_url('image/jpeg'),
            response_format={
                'type': 'json_schema',
                'json_schema': {
                    'name': 'valuation',
                    'schema': {
                        'type': 'object',
                        'properties': {'answer': {'type': 'integer'}},
                    },
                },
            },
        ),
    )
    assert response.status == 200
    assert json.loads((await response.json())['choices'][0]['message']['content']) == {'answer': 4}


def test_config_dropins_merge_in_sorted_order(tmp_path):
    base = tmp_path / 'service.toml'
    base.write_text(
        '[server]\nhost="127.0.0.1"\nport=1000\n'
        f'[paths]\nkey_dir="{tmp_path}"\n'
        '[[model]]\nname="claude/first"\n'
    )
    (tmp_path / 'secrets.toml').write_text('')
    fragments = tmp_path / 'service.d'
    fragments.mkdir()
    (fragments / '20-last.toml').write_text('[server]\nport=3000\n')
    (fragments / '10-first.toml').write_text('[server]\nport=2000\n[[model]]\nname="codex/test"\n')
    cfg = load_config(str(base))
    assert cfg.server.host == '127.0.0.1'
    assert cfg.server.port == 3000
    assert [model.name for model in cfg.model] == ['codex/test']


@pytest.mark.parametrize('answer', ['not json', '[1, 2]', 'null'])
async def test_codex_json_object_rejects_invalid_answers(client, fake_codex, answer):
    fake_codex.configure(answer=answer)
    response = await client.post(
        '/v1/chat/completions',
        json=body(
            'codex/gpt-test',
            messages=[
                {'role': 'system', 'content': 'Keep this instruction.'},
                {'role': 'user', 'content': 'Give an object.'},
            ],
            response_format={'type': 'json_object'},
        ),
    )
    assert response.status == 502
    call = fake_codex.read_calls()[0]
    assert call['schema'] is None
    assert 'Keep this instruction.' in call['instructions']
    assert 'Respond with one JSON object and no other text.' in call['instructions']


@pytest.mark.parametrize('model', ['claude/sonnet', 'codex/gpt-test'])
@pytest.mark.parametrize('reference', ['#/$defs/missing', 'https://example.invalid/schema'])
async def test_unresolved_schema_reference_returns_safe_provider_error(
    client, fake_claude, fake_codex, model, reference
):
    fake_claude.configure(response={'structured_output': {'answer': 4}})
    fake_codex.configure(answer='{"answer":4}')
    response = await client.post(
        '/v1/chat/completions',
        json=body(
            model,
            response_format={
                'type': 'json_schema',
                'json_schema': {'name': 'answer', 'schema': {'$ref': reference}},
            },
        ),
    )
    assert response.status == 502
    assert (await response.json())['error']['message'] == 'Model request failed'


@pytest.mark.parametrize('model', ['claude/sonnet', 'codex/gpt-test'])
async def test_local_schema_reference_accepts_valid_output(client, fake_claude, fake_codex, model):
    fake_claude.configure(response={'structured_output': {'answer': 4}})
    fake_codex.configure(answer='{"answer":4}')
    schema = {'$defs': {'result': {'type': 'object'}}, '$ref': '#/$defs/result'}
    response = await client.post(
        '/v1/chat/completions',
        json=body(
            model,
            response_format={
                'type': 'json_schema',
                'json_schema': {'name': 'answer', 'schema': schema},
            },
        ),
    )
    assert response.status == 200
    assert json.loads((await response.json())['choices'][0]['message']['content']) == {'answer': 4}


async def test_max_tokens_text_reports_finish_reason_length(client, fake_claude):
    fake_claude.configure(response={'stop_reason': 'max_tokens', 'result': 'partial'})
    response = await client.post('/v1/chat/completions', json=body('claude/sonnet'))
    assert response.status == 200
    out = await response.json()
    assert out['choices'][0]['message']['content'] == 'partial'
    assert out['choices'][0]['finish_reason'] == 'length'


async def test_n_above_one_is_rejected_before_any_call(client, fake_claude):
    response = await client.post('/v1/chat/completions', json=body(n=2))
    assert response.status == 400
    assert 'n=1' in (await response.json())['error']['message']
    assert fake_claude.read_calls() == []


async def test_overload_returns_503_and_keeps_models_ready(client, fake_claude):
    fake_claude.configure(response={'is_error': True, 'code': 'overloaded_error'})
    for model in 'claude/sonnet', 'claude/haiku':
        response = await client.post('/v1/chat/completions', json=body(model))
        assert response.status == 503
        assert (await response.json())['error']['code'] == 'overloaded'
    assert len(fake_claude.read_calls()) == 2
    response = await client.get('/ready')
    assert response.status == 200


@pytest.mark.parametrize('n', [None, 1])
async def test_n_null_or_one_means_one_choice(client, fake_claude, n):  # noqa: ARG001 -- fixture starts fake executable
    response = await client.post('/v1/chat/completions', json=body(n=n))
    assert response.status == 200


@pytest.mark.parametrize(
    ('model', 'payload', 'unready', 'other'),
    [
        (
            'claude/sonnet',
            {'response': {'is_error': True, 'api_error_status': 401}},
            ['claude/sonnet', 'claude/haiku'],
            'codex/gpt-test',
        ),
        (
            'claude/sonnet',
            {'response': {'is_error': True, 'api_error_status': 403}},
            ['claude/sonnet', 'claude/haiku'],
            'codex/gpt-test',
        ),
        (
            'codex/gpt-test',
            {'events': [{'type': 'error', 'message': 'unexpected status 401 Unauthorized'}]},
            ['codex/gpt-test'],
            'claude/sonnet',
        ),
        (
            'codex/gpt-test',
            {'events': [{'type': 'error', 'message': 'unexpected status 403 Forbidden'}]},
            ['codex/gpt-test'],
            'claude/sonnet',
        ),
        (
            'codex/gpt-test',
            {'events': [{'type': 'error', 'message': 'Not logged in'}]},
            ['codex/gpt-test'],
            'claude/sonnet',
        ),
        (
            'codex/gpt-test',
            {
                'events': [],
                'exit': 1,
                'stderr': 'Error: Not logged in. Run `codex login` or set CODEX_API_KEY.',
            },
            ['codex/gpt-test'],
            'claude/sonnet',
        ),
    ],
)
async def test_login_failure_returns_503_marks_provider_unready_logs_and_recovers(
    client, fake_claude, fake_codex, caplog, model, payload, unready, other
):
    caplog.set_level(logging.INFO, logger='llm_server.limits')
    fake = fake_claude if model.startswith('claude/') else fake_codex
    fake.configure(**payload)
    response = await client.post('/v1/chat/completions', json=body(model))
    assert response.status == 503
    assert await response.json() == {
        'error': {
            'message': 'Model unavailable',
            'type': 'server_error',
            'code': 'unavailable',
            'param': None,
        }
    }
    errors = [
        record
        for record in caplog.records
        if record.name == 'llm_server.limits' and record.levelno == logging.ERROR
    ]
    assert len(errors) == 1
    assert model in errors[0].getMessage()
    assert 'authentication failed' in errors[0].getMessage()
    assert 'synthetic-oauth' not in errors[0].getMessage()
    ready_resp = await client.get('/ready')
    assert ready_resp.status == 503
    assert await ready_resp.json() == {'unready': unready}
    assert (await client.post('/v1/chat/completions', json=body(other))).status == 200
    assert (await client.post('/v1/chat/completions', json=body(model))).status == 503
    assert len(fake.read_calls()) == 2
    assert client.server.app[CLIENTS_KEY][model].credential.until == 0
    fake.configure()
    assert (await client.post('/v1/chat/completions', json=body(model))).status == 200
    ready_resp = await client.get('/ready')
    assert ready_resp.status == 200
    assert await ready_resp.json() == {'unready': []}
