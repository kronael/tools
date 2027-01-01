# Wizard — a script that walks a person through manual steps

For steps only a person can do: sign-ups, credentials, CI secrets, a vendor
dashboard, a one-time cutover. NEVER write one for a step the agent can run —
ALWAYS run that step.

ALWAYS copy `wizard.sh` from this directory and edit only below its `STAGES`
marker. NEVER edit the library above it: every wizard behaves the same.

- ALWAYS read the repo first for the values to collect (`.env*`, compose files,
  `secrets.*` and `vars.*` in CI workflows), then show the ordered stages and
  where each value is written.
- One `stage` is one task that fits the screen; `TOTAL_STAGES` is their count.
- ALWAYS `open_url` before asking for a value from that page; `ask_secret` for
  a secret; `write_env` for a value to keep; `set_secret` only for a value CI
  reads; `confirm` before a step that cannot be undone.
- NEVER invent a dashboard path or a button name — ALWAYS check the vendor docs
  or say that the step is unverified.
- The script goes to `./tmp/`; it is committed only when the user wants a
  repeatable setup path.

Completion criterion: `bash -n` and `shellcheck -S warning` pass, each planned value is
written where the stage list says, and the reply gives the command to run.
NEVER run the wizard yourself: it waits for a person.
