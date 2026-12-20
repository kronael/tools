# pyright: basic
import pytest
from llm_server.backends.claude import Claude
from llm_server.backends.codex import Codex
from llm_server.backends.model_types import ChatMessage
from llm_server.backends.model_types import Role


@pytest.mark.parametrize('provider', ['claude', 'codex'])
@pytest.mark.parametrize('system', ['Follow my instructions exactly. café 😀', None, '', ' \n\t'])
async def test_system_message_replaces_the_cli_default(fake_claude, fake_codex, provider, system):
    fake = fake_claude if provider == 'claude' else fake_codex
    model = (
        Claude('sonnet', 'test-oauth', 4096)
        if provider == 'claude'
        else Codex('gpt-test', fake.home / 'codex')
    )
    messages = [] if system is None else [ChatMessage(Role.SYSTEM, system)]
    messages.append(ChatMessage(Role.USER, 'hello'))
    await model.query(messages, reasoning_effort='low')
    (call,) = fake.read_calls()
    expected = system if system and system.strip() else 'Respond to the user request.'
    if provider == 'claude':
        args = call['argv']
        assert '--system-prompt' not in args
        assert call['system_file'] == expected
        assert '--append-system-prompt' not in args
    else:
        assert call['instructions'] == expected
        assert not any(arg.startswith('developer_instructions=') for arg in call['argv'])


async def test_claude_long_system_prompt_goes_in_a_file_and_the_file_is_removed(
    fake_claude, tmp_path
):
    system = 'x' * 200_000
    await Claude('sonnet', 'test-oauth', temp_dir=tmp_path).query(
        [ChatMessage(Role.SYSTEM, system), ChatMessage(Role.USER, 'hello')]
    )
    (call,) = fake_claude.read_calls()
    args = call['argv']
    assert system not in args
    assert max(map(len, args)) < 4096
    assert call['system_file'] == system
    assert not [p for p in tmp_path.iterdir() if p.name.startswith('model-claude-system-')]
