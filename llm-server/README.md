# llm-server

llm-server serves an OpenAI-style HTTP chat endpoint backed by local Claude Code
and Codex CLI processes.

```text
HTTP client → llm-server → claude or codex → provider
                   ↑
           config and credentials
```

## Install and start

The server is tested on Linux and requires POSIX process groups. Install
[uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.14 or
newer. From a clone, install the server with one command.

```sh
uv tool install ./llm-server
```

Put each provider CLI you use on `PATH`. The supported CLI versions are Claude
Code 2.1.310 and Codex 0.162.1. For example, use npm.

```sh
npm install -g @anthropic-ai/claude-code@2.1.310 @openai/codex@0.162.1
```

Use a Claude subscription with Claude Code access and run `claude setup-token`
to create a token. Use a ChatGPT account with Codex access for Codex. Provider
access and model availability depend on the account and plan.

Create `config.toml` in your working directory. A clone also includes
[config.example.toml](config.example.toml) to copy.

```toml
[server]
host = "127.0.0.1"
port = 49200

[paths]
key_dir = "key/llm_server"

[[model]]
name = "claude/sonnet"

[[model]]
name = "codex/gpt-6.2-sol"
```

Remove any model whose provider you do not use. Create the secrets file even
when you use Codex alone. Keep it private and out of version control.

```sh
umask 077
mkdir -p "$HOME/.local/share/llm-server/key/llm_server"
touch "$HOME/.local/share/llm-server/key/llm_server/secrets.toml"
chmod 700 "$HOME/.local/share/llm-server/key/llm_server"
chmod 600 "$HOME/.local/share/llm-server/key/llm_server/secrets.toml"
```

For Claude, add `claude_code_oauth_token = "YOUR_TOKEN"` to the secrets file.
For Codex, give the server user write access to its separate Codex home and log
in as that user.

```sh
mkdir -p "$HOME/.local/share/llm-server/spool/llm_server/codex"
CODEX_HOME="$HOME/.local/share/llm-server/spool/llm_server/codex" codex login --device-auth
```

Start the server with one command.

```sh
llm-server config.toml
```

[Claude Code setup](https://code.claude.com/docs/en/setup) and
[Codex authentication](https://developers.openai.com/codex/auth/) describe
provider installation and login.

## Configure models and paths

Each `[[model]]` name starts with `claude/` or `codex/` and ends with a provider
model name. Names must be unique. The model's optional `bucket_burst` defaults
to 1 and `bucket_rate_seconds` defaults to 5. Each request spends one unit. An
empty bucket refills to its full burst over the configured interval.

The server reads `config.toml`, then sorted `config.d/*.toml` fragments. Nested
tables merge. Other values, including model arrays, replace earlier values. The
base file may be absent if fragments exist. Unknown configuration fields fail
validation.

`PREFIX` changes the base directory for relative paths. Its default is
`$HOME/.local/share/llm-server`. `paths.key_dir` selects the directory
containing `secrets.toml`. A `[secrets]` table may set `load_from` to another
secrets file. Relative paths resolve under `PREFIX`. Absolute paths remain
absolute. Secrets file values override inline secret values. Codex stores its
login under `PREFIX/spool/llm_server/codex`. Both backends use the spool
directory for temporary request files.

## Trust the operator and clients

- The HTTP server has no authentication or transport encryption. Bind to
  loopback and expose it only through a trusted, authenticated transport.
- Any client with access can spend the operator's provider quota and send
  prompts and images to the provider.
- The CLI processes inherit the server environment and run with the server
  user's permissions. CLI restrictions reduce available tools but do not
  establish an operating-system security boundary. Protect the host,
  credentials, spool directory and executable search path.
- Protect prompts, images, model output and credentials in transit and on disk.

## Send a request

```sh
curl -s http://127.0.0.1:49200/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"claude/sonnet","messages":[{"role":"user","content":"Say hello."}]}'
```

For an OpenAI-compatible SDK, set the base URL to `http://127.0.0.1:49200/v1`.
If the SDK requires an API key, supply any dummy value. The server does not
check it.

The response contains the answer in `choices[0].message.content`.
`GET /v1/models` lists configured models. `GET /ready` returns 200 when configured
providers have no cooldown and no failed login, or 503 with an `unready` list.
A failed login shows only after a request meets it: `/ready` calls no provider.

The endpoint accepts system, developer, user, assistant, tool and function
messages that carry text or image content. It does not implement tool calling:
a message without content, such as an assistant message that has only
`tool_calls`, gets a 400 error, and tool-call fields (`tool_calls`,
`tool_call_id`, `name`) on a message that has content are ignored. It
supports `reasoning_effort` and, for Claude only, `max_tokens`. The pinned Claude CLI accepts `low`, `medium`, `high`, `xhigh`
and `max`. It falls back to its default for `none` and `minimal`. Supported
efforts also depend on the model and provider.

Set `response_format` for structured output. Explicit schemas must meet the
chosen provider's schema restrictions. The server validates the result against
the requested JSON Schema before returning it as message text. Its validation
resolves references within the supplied schema without fetching external
resources. The following object requests a structured answer.

```json
{"type":"json_schema","json_schema":{"name":"answer","schema":{"type":"object","properties":{"answer":{"type":"string"}},"required":["answer"],"additionalProperties":false}}}
```

Use `{"type":"json_object"}` to require a JSON object without a custom schema.

## Limits and errors

- Only non-streaming chat completions are implemented. The server is not a
  complete OpenAI API and does not execute client-supplied tools.
- Images must be base64 data URLs using JPEG, PNG, WebP or GIF. Remote image
  URLs are not accepted. Claude reads temporary image files. Codex receives
  image attachments.
- Request bodies are limited to 32 MiB. Each provider request has a 90-second
  deadline.
- A spent model bucket returns HTTP 429 with `Retry-After`. A provider usage or
  rate limit triggers a 60-second cooldown shared by that provider's configured
  models.
- HTTP 400 reports invalid requests, unsupported CLI options or refusals. HTTP
  502 reports provider or result failures. HTTP 503 reports an unavailable
  executable, a failed provider login or an overloaded provider; none of them
  starts a cooldown. HTTP 504 reports a timeout. A Claude text answer cut at
  `max_tokens` returns with `finish_reason` `length`.
- After a failed login the provider's models stay in the `unready` list until a
  request succeeds. Requests still reach the provider, so a new login takes
  effect without a restart where the CLI reads it from disk (Codex); a new
  Claude token in the secrets file needs a restart.
  Check server logs and provider login when a request fails.

## License

[MIT](LICENSE).
