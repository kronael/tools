# Antigravity CLI sources

Read-only. `recall.py --agy-dir` defaults to `~/.gemini/antigravity-cli`.

## Stores

| Path | Holds | In `recall.py` |
|------|-------|----------------|
| `brain/<conversation-id>/.system_generated/logs/transcript_full.jsonl` | the full record of one conversation | all commands |
| `conversation_summaries.db` | table `conversation_summaries`: `conversation_id`, `title`, `preview`, `workspace_uris` (JSON list of `file://` URIs), `step_count`, `last_modified_time`, `status` | titles, cwds and, when the column exists, child conversations (`parent_conversation_id`) |
| `history.jsonl`, `conversations/`, `cache/`, `log/`, `cli.log` | typed prompts, binary state, logs | no |

Transcript steps, one JSON object per line: `step_index`, `type`, `source`,
`status`, `created_at`, `content`.

- `USER_INPUT`: `content` wraps the prompt in `<USER_REQUEST>…</USER_REQUEST>`,
  followed by metadata that `recall.py` drops.
- `PLANNER_RESPONSE`: `content` is the reply; `tool_calls[]` holds `name` and
  `args`. `run_command` carries `args.CommandLine`.
- `GENERIC`: the tool result text in `content`, in call order. `status` is
  `DONE`, `ERROR`, `INVALID` or `CANCELED`; `recall.py` marks every status but
  `DONE` as an error. A call with no result step shows as `pending`. A `DONE`
  `write_file`, `edit_file` or similar call counts in `digest`'s `edited` list.
- `SYSTEM_MESSAGE`, `ERROR_MESSAGE`: not read.

A conversation id is the session id. agy puts the id of the running
conversation in `ANTIGRAVITY_CONVERSATION_ID` for every command it runs, so
`digest self` finds the transcript without a search. A call id is
`<conversation-id>:<step_index>:<index in tool_calls>`; `show <call id>` prints
it. `-t bash` and `-r` cover `run_command`. `args.Cwd` of a call is its cwd and
puts the conversation in that repo's scope. A conversation that is missing from
`conversation_summaries.db` and ran no command with a `Cwd` appears only with `-a`.

- The store is per machine: a qemubox box keeps its agy conversations on its own
  disk, so recall on the host or in another box NEVER finds them.
- NEVER read `installation_id` or write the sqlite file; `recall.py` opens it
  `mode=ro`.
- Where `recall.py` is unavailable, grep the transcripts:
  `grep -l 'needle' ~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript_full.jsonl`.
