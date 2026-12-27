import base64
from time import time
from uuid import uuid4

from aiohttp import web
from llm_server.backends.model_types import ChatMessage
from llm_server.backends.model_types import Image
from llm_server.backends.model_types import RequestError
from llm_server.backends.model_types import Role
from llm_server.request_utils import parse
from llm_server.request_utils import require_client
from openai.types import CompletionUsage
from openai.types.chat import ChatCompletion
from openai.types.chat import ChatCompletionMessage
from openai.types.chat.chat_completion import Choice
from openai.types.chat.completion_create_params import CompletionCreateParamsNonStreaming
from pydantic import TypeAdapter
from pydantic_core import from_json

COMPLETIONS_ADAPTER = TypeAdapter(CompletionCreateParamsNonStreaming)
IMAGE_EXTENSIONS = {
    'image/jpeg': 'jpg',
    'image/png': 'png',
    'image/webp': 'webp',
    'image/gif': 'gif',
}
IMAGE_ERROR = 'Images must be base64 data URLs of image/jpeg, image/png, image/webp or image/gif'


def parse_image(url: str, number: int) -> Image:
    header, _, payload = url.partition(',')
    media_type = header.removeprefix('data:').removesuffix(';base64')
    extension = IMAGE_EXTENSIONS.get(media_type)
    if extension is None or header != f'data:{media_type};base64':
        raise RequestError(IMAGE_ERROR)
    try:
        data = base64.b64decode(payload, validate=True)
    except ValueError:
        raise RequestError(IMAGE_ERROR) from None
    if not data:
        raise RequestError(IMAGE_ERROR)
    return Image(f'image-{number}.{extension}', data)


def parse_completion_request(
    data: bytes,
) -> tuple[CompletionCreateParamsNonStreaming, list[ChatMessage], dict[str, object] | None]:
    body = COMPLETIONS_ADAPTER.validate_python(from_json(data, allow_inf_nan=False), strict=True)
    messages: list[ChatMessage] = []
    count = 0
    for message in body['messages']:
        content = message.get('content')
        images: list[Image] = []
        if not isinstance(content, str):
            if content is None:
                raise web.HTTPBadRequest(
                    text='Messages must contain text or images; tool calls are not supported'
                )
            parts: list[str] = []
            for part in content:
                if part['type'] == 'text':
                    parts.append(part['text'])
                elif part['type'] == 'image_url':
                    count += 1
                    image = parse_image(part['image_url']['url'], count)
                    images.append(image)
                    parts.append(f'[{image.name}]')
                else:
                    raise web.HTTPBadRequest(text='Messages must contain text or images')
            content = ''.join(parts)
        messages.append(ChatMessage(Role(message['role']), content, tuple(images)))
    schema: dict[str, object] | None = None
    response_format = body.get('response_format')
    if response_format is not None:
        if response_format['type'] == 'json_schema':
            schema = response_format['json_schema'].get('schema')
            if schema is None:
                raise RequestError('JSON schema is required')
        elif response_format['type'] == 'json_object':
            schema = {'type': 'object'}
    return body, messages, schema


async def completions(request: web.Request) -> web.Response:
    body, messages, schema = parse(parse_completion_request, await request.read())
    if body.get('n') not in {None, 1}:
        raise RequestError('Only n=1 is supported')
    client = require_client(request, body['model'])
    reply = await client.query(
        messages, schema, body.get('max_tokens'), body.get('reasoning_effort')
    )
    usage = reply.diagnostics.usage
    prompt_tokens = client.model.count_prompt_tokens(usage)
    completion_tokens = usage.get('output_tokens', 0)
    out = ChatCompletion(
        id=f'chatcmpl-{uuid4().hex}',
        object='chat.completion',
        created=int(time()),
        model=body['model'],
        choices=[
            Choice(
                index=0,
                message=ChatCompletionMessage(role='assistant', content=reply.text),
                finish_reason=reply.finish_reason,
                logprobs=None,
            )
        ],
        usage=CompletionUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        ),
    )
    return web.json_response(out.model_dump(exclude_unset=True))
