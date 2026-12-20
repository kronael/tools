import json
from collections.abc import Sequence

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from llm_server.backends.model_types import ChatMessage
from llm_server.backends.model_types import RequestError
from llm_server.backends.model_types import Role
from pydantic import JsonValue


def prepare_messages(
    messages: Sequence[ChatMessage], schema: dict[str, object] | None
) -> tuple[str, str]:
    if schema is not None:
        try:
            Draft202012Validator.check_schema(schema)
            json.dumps(schema, allow_nan=False)
        except SchemaError, ValueError, TypeError:
            raise RequestError('Invalid JSON schema') from None
    system: list[str] = []
    user: list[str] = []
    history: list[dict[str, str]] = []
    has_assistant = False
    for message in messages:
        if message.role in (Role.SYSTEM, Role.DEVELOPER):
            system.append(message.content)
        else:
            history.append({'role': message.role.value, 'content': message.content})
            if message.role is not Role.USER:
                has_assistant = True
            else:
                user.append(message.content)
    return '\n\n---\n\n'.join(system), (
        json.dumps(history, ensure_ascii=False) if has_assistant else '\n\n---\n\n'.join(user)
    )


def parse_members(members: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    result: dict[str, JsonValue] = {}
    for key, value in members:
        if key in result:
            raise ValueError('Duplicate JSON member')
        result[key] = value
    return result
