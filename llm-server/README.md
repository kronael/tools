# llm-server

llm-server lets local clients use Claude Code or Codex through the OpenAI chat completions format.

```text
Client ──► llm-server ──► Claude Code or Codex ──► Provider
```

- Keep HTTP on loopback. The server has no authentication or encryption. Add both for remote access.
- Trust every client. Each can spend your quota and send text and images to the provider.
- Protect `PATH`, credentials, prompts, images and answers. Both commands inherit the server's
  environment and permissions. Tool restrictions provide no operating system isolation.

## Get the first answer

Use Linux with [uv](https://docs.astral.sh/uv/getting-started/installation/), Python 3.14 or later
and npm. Start at the repository root as the server user. Keep credentials out of version control.

```sh
cd llm-server
uv tool install .
cp config.example.toml config.toml
export PREFIX="$HOME/.local/share/llm-server"
umask 077
mkdir -p "$PREFIX/key/llm_server"
touch "$PREFIX/key/llm_server/secrets.toml"
```

Remove unused `[[model]]` entries from `config.toml`. Put llm-server and your CLI on `PATH`.

| Provider | Example installation | Account |
|---|---|---|
| Claude Code | `npm install -g @anthropic-ai/claude-code@2.1.356` | Claude subscription |
| Codex | `npm install -g @openai/codex@0.179.0` | ChatGPT with Codex access |

For Claude, run `claude setup-token`. In `$PREFIX/key/llm_server/secrets.toml`, set
`claude_code_oauth_token = "YOUR_TOKEN"` to the result without a section header.
For Codex, sign in as follows. Keep the secrets file empty if you use only Codex.

```sh
mkdir -p "$PREFIX/spool/llm_server/codex"
CODEX_HOME="$PREFIX/spool/llm_server/codex" codex login --device-auth
```

Run `llm-server config.toml` in the same shell. In another terminal, try a model you kept.
For Codex, replace `claude/sonnet` with `codex/gpt-6.2-sol`.

```sh
curl -sS http://127.0.0.1:49200/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"claude/sonnet","messages":[{"role":"user","content":"Say hello."}]}'
```

Look for the answer in `choices[0].message.content`. Only a chat request tests the login.

## What a client can send

Set the SDK base URL to `http://127.0.0.1:49200/v1`. Use a dummy key if the SDK requires one.
`GET /v1/models` lists the configured names in `data[].id`.

Send JSON to `POST /v1/chat/completions`. Supply a listed `model` and a `messages` array.
Omit `stream` and `n` or set them to `false` and `1`. Limit the body to 32 MiB including base64.

| Message role | Required content | Also required |
|---|---|---|
| `system`, `developer`, `assistant` | String or text parts | |
| `user` | String or an array of text or image parts | |
| `tool` | String or text parts | `tool_call_id` |
| `function` | String | `name` |

A parts array can contain `{"type":"text","text":"Describe this"}`. For an image, add
`{"type":"image_url","image_url":{"url":"data:image/png;base64,BASE64"}}`.
Replace `BASE64` with encoded image bytes. Use `image/jpeg`, `image/png`, `image/webp` or
`image/gif`. Remote URLs fail. Claude reads temporary files and Codex gets attachments.

System and developer messages form a separate instruction. The server joins user messages as text.
With assistant, tool or function history, it sends the conversation as JSON. It ignores tool
metadata after validation and never executes client tools. It ignores other fields, such as
`temperature`.

- `reasoning_effort` passes through to the command. The API accepts `none`, `minimal`, `low`,
  `medium`, `high`, `xhigh` and `max`. Claude Code lists only the last five. Omit it for the
  command's default. Model support varies.
- `max_tokens` sets Claude's output limit. Codex rejects it. A partial Claude text answer has
  `finish_reason: "length"`. Other successful answers have `"stop"`.
- `response_format` defaults to text. Use `{"type":"json_object"}` for any object or supply a
  schema as below. The server checks the answer against the schema, by default in Draft 2020-12,
  and returns JSON as message text. Keep references local and follow the provider's schema
  restrictions.

```json
{"type":"json_schema","json_schema":{"name":"answer","schema":{"type":"object",
  "properties":{"answer":{"type":"string"}},"required":["answer"],"additionalProperties":false}}}
```

## When to retry

Read `error.code` and `error.message` on chat errors. Limit retries to conserve quota.
For 404 or 405, fix the path or method before retrying. These errors can be plain text.

| HTTP | `error.code` | Cause | Client action |
|---|---|---|---|
| 200 | | One answer | Check `finish_reason` |
| 400 | `invalid_request` | Invalid or oversized input, unknown model, CLI option or refusal | Stop and check input or CLI |
| 429 | `rate_limit_exceeded` | Model budget or provider limit | Wait `Retry-After` seconds |
| 502 | `provider_error` | Provider or I/O failure, or an invalid answer | Retry briefly with backoff |
| 503 | `unavailable` | Failed login, missing CLI or permission denied | Keep the request and send it again after the repair |
| 503 | `overloaded` | Provider busy | Retry with backoff |
| 504 | `timeout` | 90-second provider deadline | Retry later or shorten the prompt |

Each model starts with a full budget. Each admitted request spends one unit, even on failure.
The budget refills continuously at `bucket_burst / bucket_rate_seconds` units per second.
Only a provider usage or rate limit starts a 60-second cooldown for all its models.

## Restore a login

`GET /ready` returns 200 with `{"unready":[]}` or 503 listing models in cooldown or with a known
login failure. Neither GET calls a provider. A spent model budget leaves readiness unchanged.

For `unavailable`, look for `authentication failed` and the model name on standard error.
If absent, check the CLI on `PATH` and file permissions. Otherwise [sign in](#get-the-first-answer).
Replace the Claude token and restart llm-server. Codex reads its login on each call,
so sign in again with the same writable `CODEX_HOME` and leave llm-server running.

Try chat even if `/ready` returns 503. Success clears the login failure for the whole provider.

## What the server reads at startup

| [Configuration](config.example.toml) | Default | Value |
|---|---|---|
| `server.host` | Required | Bind address |
| `server.port` | Required | 1 to 65535 |
| `paths.key_dir` | Required | Nonempty directory path, even with `load_from` |
| `secrets.load_from` | `<key_dir>/secrets.toml` | Secrets file path |
| `secrets.claude_code_oauth_token` | Unset | Nonempty Claude token |
| `name` per `[[model]]` | Required | Unique `claude/NAME` or `codex/NAME` without whitespace |
| `bucket_burst` per model | 1 | Capacity of at least 1 |
| `bucket_rate_seconds` per model | 5 | Positive seconds to refill from empty |

Supply at least one model. For `config.toml`, the server reads the file then `config.d/*.toml`
in filename order. Fragments can stand alone. Tables merge and later values replace earlier ones,
including the whole model list. The secrets file overrides inline values. Unknown keys fail startup.
Relative key and secrets paths start at `PREFIX`, by default `$HOME/.local/share/llm-server`.
Temporary files go in `$PREFIX/spool/llm_server`.

## How to change the server

In [the package](src/llm_server/), `main.py` builds clients from `config.py`. `app.py` handles HTTP.
`limits.py` controls budgets and deadlines. `backend.py` prepares prompts and checks schemas.
`claude.py` and `codex.py` translate CLI input and output. `process.py` handles cancellation.
Run `make test` in `llm-server/`. The tests use fake CLIs. [MIT license](LICENSE).
