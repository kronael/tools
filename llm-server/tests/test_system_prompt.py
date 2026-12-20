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
        assert args[args.index('--system-prompt') + 1] == expected
        assert '--append-system-prompt' not in args
    else:
        assert call['instructions'] == expected
        assert not any(arg.startswith('developer_instructions=') for arg in call['argv'])
