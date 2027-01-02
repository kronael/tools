# qemubox reference

Lifecycle, mounts, configuration and memory in full. Install, usage and the
security posture: [README](README.md).

## Lifecycle

Each VM is the systemd user unit `qemubox@<name>.service`, which needs
lingering on (see [Install](README.md#install)). qemu runs in the foreground; its serial console
goes to `journalctl --user -u qemubox@<name>`. A box starts on first use and
the start waits for guest setup, at most `QEMUBOX_READY_TIMEOUT` seconds
(default 180); a failed boot stops the unit and prints the journal tail.
SSH readiness admits the agent while Docker continues starting in parallel.
Docker startup failure shuts down the guest and appears in the journal.
Each directory share has a user unit, `qemubox-fs@<name>-<tag>.service`,
including the read-only `cfg` and root shares. QEMU starts after these units and waits
for their sockets. Stopping the VM stops its share units, including after
a failed boot. If a share daemon exits, systemd stops the VM and its other
share daemons. The next launch boots the persistent disk.

After an `io-error` pause, the timer resumes the VM when the state filesystem
has at least `QEMUBOX_RESUME_FREE` MiB free, default 2048. The setting applies
at boot; zero disables recovery. Manual pauses stay paused.
The readiness loop also checks free space during startup, within its timeout.
Session SSH disables application keepalive timeouts so a pause can preserve the
running command. Control probes retain their timeouts.

Sessions are the established SSH connections to the box's forwarded port, except
the one from `127.0.0.2`, which holds the box's [socket forwards](#what-crosses-into-the-vm).
Running containers on the native guest Docker daemon also keep the VM busy.
An idle daemon does not count. A failed container probe preserves the VM and reports an error.
Except for [firebox](#firebox), boot and every session exit stamp the box's `idle` file with `QEMUBOX_LINGER`
(default 1200, twenty minutes). The timer `qemubox-check@<name>.timer` stops
the VM once no session or container runs and the stamp is older than the seconds
it holds; `QEMUBOX_LINGER=0` stops it as the last session exits. A launch that
dies before its session leaves the VM to the timer. The disk stays on the
host; the next launch boots that disk and keeps files in the guest home.
`qemubox rm` deletes it.
A launch into a running VM skips the boot, starts the forward unit if it is down and
opens the session, so a larger `QEMUBOX_LINGER` keeps re-entry fast for longer.
A missing recorded base image refuses launch with a `qemubox rm` hint.
Each disk records trusted, `-U` or `-Q` mode. A mismatch or missing trust record
refuses launch; use `-n` for another box or `qemubox rm` to delete the disk.
Re-entering a running box from a second terminal joins the live VM; a launch
during a boot waits on the per-VM lock, which covers the box files, the start
and removal. The tool/model applies to the
new session, but mount flags (`-v`, dirs, network) are fixed at boot and are
ignored on re-entry — use `-n <name>` for a separately-mounted box.

`qemubox stop <name>` stops the unit and keeps the disk: the guest is resumed
if paused and receives TERM through its init process. The init stops services,
syncs disk writes and powers off. Systemd kills qemu after 10 s.
If a share daemon exits, shutdown skips guest commands and terminates qemu.
`-f` sends SIGTERM at once. Every stop, a guest poweroff included, stamps the
box's `stopped` file. Names, globs and `-a` match as for `rm`; a stopped box
is reported and skipped.

`ls` shows busy/idle from the session count, the unit's memory, and the overlay
space allocated on the host (sizes in K, M or G); a VM waiting out
`QEMUBOX_LINGER` is `running idle`. qemu pauses a guest whose disk write fails
because the host filesystem under the overlay is full; other write errors go
to the guest. `ls` and `status` then show `paused:` and qemu's reason, such as
`paused:io-error`, and a launch into that VM fails with that state rather than
waiting. Free host space, then `qemubox stop` it. Each VM has a QMP control
socket, `qmp` in its state dir. The state dir is owner-only.

The guest mounts the ext4 upper with continuous discard, and the disk passes
discards through, so space freed in the guest returns to the host as it is freed.

`rm` accepts several names or globs, with or without the `qemubox-` prefix,
and fails if removal fails.
`rm --stopped <hours>` lists the VMs stopped for over that many whole hours
(the `stopped` marker age, else the directory age), then removes them. `prune`
takes no argument and never removes a VM: it stops running VMs with no session
whose `idle` stamp is four hours old, and removes base sets that no VM references,
keeping the `current` base. Their disks stay until `rm`.

## Build directories

`node_modules`, `.venv`, `.next`, `.turbo` and `.cache` directories found under each
project become empty bind mounts owned by the guest user. Discovery stops at
depth 4 and prunes each match, so nested dependency trees get one mount.
Only directories present at launch are overmounted.

`-P` / `--no-ephemeral` keeps project build directories on the host.
`-B` backs them with the guest disk, keyed by canonical path. Without `-B`
they are backed by directories under `/tmp/qemubox-builds`, keyed the same way.

`/tmp` is a tmpfs capped at 75% of guest RAM and active guest swap combined,
with a fixed 2m (2,097,152) inodes.
Without `-B`, the build directories, `/tmp/cargo-target` and every other file
in `/tmp` share that cap. A full `/tmp` fails with ENOSPC.
Process memory also needs RAM or swap, so the cap does not prevent every OOM.
Each session sets `CARGO_TARGET_DIR=/tmp/cargo-target` and
`CODEX_SQLITE_HOME=/tmp/codex-sqlite`. Codex keeps its SQLite databases in
guest `/tmp` to keep its SQLite locks separate from the host.
A `sqlite_home` key in `~/.codex/config.toml` overrides the
variable. At shutdown the databases disappear with any prompts still queued in
them; Codex rebuilds its thread index from `~/.codex/sessions` at the next
start.

The guest Codex wrapper sets `--no-daemon` to avoid the host's shared background
server. The wrapper cannot run `codex agents`, `codex queue`, or `--remote` sessions.

Guest disk build data survives boots until removal. `/tmp` data disappears at
shutdown. A failed mount stops launch.

## What crosses into the VM

Default host access includes:

1. **Your project dir(s)** — virtiofs-mounted at their real host paths, read-write,
   including `.git`. `-v path` adds an extra read-only mount, `-v path:rw` a
   read-write one. `-T` mounts no project dir.
2. **Your agent config** — `~/.claude`, `~/.codex`, `~/.agents`, `~/.pi` (settings, credentials, skills,
   all project histories) are mounted read-write at their host paths; `~/.claude/plugins`
   read-only; `~/.claude/sessions` is a private guest tmpfs, so VMs and the host never list or
   message each other's Claude sessions. Guest edits reach the host. The guest has the host
   username, UID, GID and home path, so an absolute skill link resolves when its target is
   mounted too.
   `~/.pi` is shared only when it exists on the host; its `agent/AGENTS.md` link to
   `~/.claude/CLAUDE.md` resolves in the guest. Without a host `~/.pi`, the guest's Pi
   reads the box note plus the Kronael guidance from `/etc/qemubox/AGENTS.md`.
   `~/.gemini` is never mounted: Antigravity keeps its history on the guest
   disk, so `qemubox agy --continue` resumes in the same box only. Each trusted boot
   copies the host's Antigravity sign-in, `~/.gemini/antigravity-cli/antigravity-oauth-*`,
   into the guest, so a box uses the host's Google sign-in. A host that keeps the sign-in
   in a desktop keyring has no such file, and the box asks for its own sign-in. Boot writes the box note
   and the Kronael guidance as two Antigravity rules, `~/.gemini/config/rules/qemubox.md`
   and `qemubox-wisdom.md` (Antigravity cuts a rule file at 24,000 bytes, so each stays apart)
   and merges `"showFeedbackSurvey": false` and `"toolPermission": "always-proceed"` into
   the guest `settings.json`, keeping its other keys, so Antigravity runs tools without
   permission prompts. A read-only rules mount skips the rules with a warning
   instead of stopping boot. In trusted mode, boot also merges the bundle's `kronael` group
   from `~/.claude/hooks/agy-hooks.json` into `~/.gemini/config/hooks.json`, keeping other
   groups, and sets Antigravity's `statusLine` to the bundle's `~/.claude/hooks/statusline.py`
   when that script exists. The host's Antigravity settings are never copied: that file can hold a proxy
   password. Without a host sign-in file, Antigravity asks for a Google account
   sign-in at its first run in a box; the sign-in stays on the box's disk. It also shows its first-run consent box then.
3. **Your agent tokens** — `CLAUDE_CODE_OAUTH_TOKEN`, `OPENAI_API_KEY` and `CODEX_API_KEY`,
   when set on the host, reach each session's environment. Automatic forwarding sends
   `GEMINI_API_KEY` and `ANTHROPIC_API_KEY` to `pi` sessions only, so neither changes
   Claude's, Codex's or Antigravity's authentication. An explicit `-e NAME=value`
   is the caller's choice: it reaches any tool and wins over that automatic forwarding. First run in a box: Pi uses a shared `~/.pi` login
   or one of those keys. The image sets
   `AGY_CLI_DISABLE_AUTO_UPDATE=true`; `qemubox build-base -f` updates agy. It also sets
   `PI_OFFLINE=1`, which stops Pi's version check and `/bug` upload. Pi and
   Claude read the shared `~/.pi` and `~/.claude` settings, so their telemetry settings
   apply in the guest. Antigravity stores its telemetry choice with the account, not in
   `settings.json`, and offers no environment variable for it.

Every session variable — the agent tokens, `-g`'s `GH_TOKEN`/`GITHUB_TOKEN`, each
`-e VAR` — travels over SSH stdin into a per-session file in the guest's
`/dev/shm` (mode 0600, guest tmpfs outside every virtiofs mount). The session sources and deletes it
before it starts the tool, so no value reaches an SSH command line, which every host user can
read in `/proc`.

Other home paths require an explicit mount or forwarding flag.
`~/.gitconfig` and an export of the gpg **public** keys are staged read-only.
The Dockerfile's Claude wrapper reads the staged, read-only
`/tmp/host-claude.json` and writes a private writable `~/.claude.json`.
It passes `--settings '{"sandbox":{"enabled":false}}'` in the VM so the
shared `~/.claude/settings.json` needs no edit or overlay.
`~/.qemubox_history` backs both shell history files through a writable share.
That share uses a hard link; `QEMUBOX_HOME` and the history file must be on
the same filesystem. A failed link stops launch.

At boot the launcher writes `/etc/claude-code/CLAUDE.md` in the guest.
Claude Code reads the sandbox, shared mount and disk lifetime details there.
Every session gets `CLAUDE_SANDBOX=qemubox`.

The image installs every tool of this repo that has a Makefile, except `qemubox` itself:
the guest has no `/dev/kvm`. `bhctl` and `socksium` are there but do nothing useful: the image
has no Bluetooth and no `chromium` command. `agents` runs `claude agents` in any shell. A box keeps the image
it was created from; after `qemubox build-base`, `qemubox rm <name>` and a new launch pick up
the new one.

Docker runs inside the VM and can still be starting when the first session
opens ([Lifecycle](#lifecycle)). Images and containers
use direct ext4 directories on the guest disk. Container networking
stays inside the VM; `docker run --network host` uses the guest's network.

Each VM gets its own SSH key on a localhost-only forwarded port, so guests can't reach or
log into each other. `-G` mounts `~/.config/gcloud` ro, `-g` forwards `GH_TOKEN`/`GITHUB_TOKEN`.

Each box except `-U` has the user unit `qemubox-fwd@<name>.service`: one SSH connection
that holds the gpg-agent's restricted extra socket and your SSH agent in the guest. An idle
session, and work left running after its session closed, can use them until the VM stops. A launch
starts the unit; it reconnects 5 s after a drop and stops with the VM. The SSH agent answers
only after a launch with `-A`, then for every process of your guest user until the VM stops. Each
`-A` launch whose `SSH_AUTH_SOCK` is another live agent socket restarts the unit with it.

`-A` also copies `config`, `config.d/`, `known_hosts` and `*.pub` from the host's `~/.ssh`
into the guest's at each session start, so host aliases, users and trusted host keys work in the
box. It never copies a private key: `IdentityFile ~/.ssh/<key>` picks the agent's key through
`<key>.pub`. The host's `known_hosts` lands as `known_hosts2`, which SSH also reads, so host
keys you accept in the box stay in the guest's `known_hosts`. An `Include` outside `config.d/`
finds no file in the guest. Each `-A` session replaces the guest's `config.d/`. The copies stay
on the box's disk until the box is removed.

Through the gpg socket the guest can sign and decrypt with your keys while the box
runs. It cannot export your secret keys: the agent answers "Forbidden".

`-H` is an egress kill-switch: it disables the guest's outbound network. `-U`
(or `--untrusted`) goes further — it injects **no** host config or credentials
(the gpg-agent, the agent tokens and `GH_TOKEN`/`GITHUB_TOKEN`/`DOCKER_HOST` are dropped, even from
a `.qemuboxrc` `-e`) and forces the network off. Project dirs and explicit `-v` paths
remain mounted, so they must not contain credentials you want to withhold. The agent can't authenticate with
no credentials, so `-U` is for `bash`/build/test, not for running the agent.

### Quarantine

`-Q` (or `--quarantine`) runs an agent that sees nothing of your earlier work. The host does not
share it, so `sudo` in the guest cannot reach it.

| In the box | From the host |
|---|---|
| `~/.claude`, `~/.codex`, `~/.pi`, `~/.agents` | nothing; they live on the box's disk |
| `CLAUDE.md`, `settings.json` in `~/.claude` | a copy, renewed at each boot |
| its `skills`, `hooks`, `agents`, `output-styles` | your directories, read-only |

Transcripts, memory, plans, jobs, prompt and shell history, `LOCAL.md`, plugins and
`~/.claude.json` stay on the host. The Claude login stays there too: a renewed copy could end your
own. Sign in once inside the box, or export `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token` makes
one). The Antigravity sign-in, the agent tokens and the gpg socket cross as in a trusted box.

Project dirs, their Git history and `-v` paths stay visible, those of `~/.qemuboxrc` included, and
so does `/tmp/capture.png`. The network is on, so the agent can still search the web. `-Q` implies
`-N`: the launcher looks for a session to resume only on the host. A base image older than the flag does not copy
the two files; run `qemubox build-base` and use a new box.

### An SSH key that lands in a box

Pin one key to a box in `~/.ssh/authorized_keys`. Every login with that key
starts in the VM, so a broken session stays off the host:

```
command="qemubox -U -n jail bash",restrict,pty ssh-ed25519 AAAA... jail-key
```

`-U` injects no host config or credentials and turns the network off. `-v`
mounts from the account's `~/.qemuboxrc` still apply under `-U`, writable ones
included: give the jail account an rc file with none. An
idle VM costs almost no CPU; it holds its RAM until it powers off after the
last session. A trusted key uses `command="bash -ic 'cd ~/src && exec qemubox mzsh'"`:
`-i` loads the agent tokens an interactive `~/.bashrc` exports.

## Firebox

[Firebox](README.md#firebox) takes qemubox options before the first URL. Each launch
forces `-T -U` and starts a fresh box. It ignores `-n` and `--swap`, picks a random
`firebox-<word>-<word>` name and disables guest swap. The launcher skips both `.qemuboxrc` files.
The systemd helpers and ordinary `qemubox` commands still read `~/.qemuboxrc`. If you set
`QEMUBOX_HOME` there, export it in your shell before you build, launch or remove a box.

### What the VM can reach

- The only default shares are the read-only base image and boot configuration. The VM sees
  your user and host names, group IDs, home path and paths to the box's files. It gets no
  SSH or gpg agent. The xpra client also sends your full name, its command line and the host's
  machine ID. Explicit `-v` mounts and most `-e` variables still reach the VM.
  Keep secrets out of both and out of URLs on the command line.
- The xpra client disables clipboard and file transfer, notifications, tray icons, remote
  control, remote logging, video decoders, microphone and webcam access.
- Firefox uses a [SOCKS proxy](ARCHITECTURE.md#firebox). The host resolves names and checks
  the first IPv4 result. The proxy accepts TCP to public addresses only. It rejects loopback,
  private and multicast addresses. Your host or router can still be reachable at a public address.
  Other programs in the VM can use the proxy too. It carries neither UDP nor IPv6.
  Even `-H` leaves the proxy open.
- A compromised VM can send data to programs running as your user, including QEMU,
  `virtiofsd`, SSH, the proxy and xpra. On X11, a compromised client can read other windows
  and keystrokes. Check `xpra --version` against the [supported releases](https://github.com/Xpra-org/xpra/wiki/Versions).
  The 6.4.4 client in the tests has [known security issues](https://github.com/Xpra-org/xpra/wiki/Distribution-Packages).
  Do not open untrusted `xpra://` links in your host browser.

### Keep a download

Firefox uses `/tmp/work` as its home in guest RAM. Its profile and ordinary downloads
disappear at shutdown. To keep a file, share a new directory. The VM can read, change
or delete anything in it.

```sh
mkdir "$HOME/firebox-in" && realpath "$HOME/firebox-in" && firebox -v "$HOME/firebox-in:rw"
```

In Firefox's save dialog, enter the path the command prints, then the file name.
The home shortcut points elsewhere. Wait for the download to finish before you close the last window.
Without `:rw`, the mount is read-only.

### Remove a leftover box

When the [xpra client exits](ARCHITECTURE.md#firebox), the launcher stops the VM and
removes its writable disk. It also attempts cleanup on boot failure or a terminal hangup.
After a crash, check `qemubox ls`. Use the exact name from the NAME column, for example
`qemubox rm qemubox-firebox-brave-turing`. A wildcard also stops and removes live sessions.
The host can swap guest RAM to disk. The user journal keeps the VM's serial console output.

### No window or no sound

- If `firebox` is missing, check that the [install directory](README.md#install) is on
  `PATH`. If `xpra` is missing, install the client on the host.
- If `firebox` says that the VM image has no `firebox-session`, update the repository and run
  `make -C qemubox image` from its root. Installing only the launcher leaves the current image in place.
- For a boot failure, check `journalctl --user -u qemubox@firebox-brave-turing` with
  your box name. The launcher waits for [xpra startup](ARCHITECTURE.md#firebox) after boot.
  If the server exits with an error, look for the last 20 log lines in the terminal.
- For silent playback, run `xpra attach --speaker-codec=help` on the host. If the list
  lacks `wav`, check the [audio packages](README.md#firebox). If it includes `wav`,
  check the desktop output device and the Firefox tab's mute setting.

## Configuration

`~/.qemuboxrc` supplies default flags, one per line, with blank lines and
`#` comments ignored. Command-line flags override these defaults.
The project `.qemuboxrc` applies its safe flags after command-line parsing.
It ignores `-A`, `-T`, `-n` and `-d`.
A line of the form `KEY=value`, as in an `.env` file, sets a variable instead.
One assignment per line; a pair of matching quotes around the value is
removed, and nothing is expanded or executed. `~/.qemuboxrc` may set any
`QEMUBOX_*` variable. A project file may set only `QEMUBOX_CPUS`,
`QEMUBOX_MEM`, `QEMUBOX_SWAP` and `QEMUBOX_DISK`; qemubox ignores any other key
there and warns naming it. Any other line holds whitespace-separated flag
tokens, never shell code. Project rc files are masked read-only inside the guest.

```sh
# ~/.qemuboxrc or a project .qemuboxrc
QEMUBOX_CPUS=8
QEMUBOX_MEM=16384
QEMUBOX_DISK=80G
```

`--cpus N` (`-c`), `--mem SIZE` (`-m`, MiB, or `16G` / `16GiB`), `--swap MiB` and `--disk SIZE` (`-z`)
set the same four values; `--swap` has no short form. The project
`.qemuboxrc` may hold `-c`, `-m` and `-z` lines. Precedence, highest first: the flag, the exported environment variable,
the project `.qemuboxrc`, `~/.qemuboxrc`. Each value is checked as its variable
is (`QEMUBOX_DISK` is a positive size with an optional `K`, `M`, `G` or `T`
suffix, `QEMUBOX_CPUS` a positive whole number). They take effect when a box boots;
`QEMUBOX_DISK` only when a box is created. Launcher options, long and short, are read left to right and end at the tool
name, a path or `exec`; later words go to the guest, and the last spelling of a
resource wins (`-m invalid --mem 2048` sets 2048).

Git worktrees also mount their common git directory at its host path.
Claude opens its session selector when the project has JSONL history
(`-N` skips it);
the project slug maps every non-alphanumeric character to `-`.
Codex defaults to `gpt-6.2-sol`/`high`. A `--model` or Codex `-m` after
the tool name replaces the alias's model and effort. The alias table is `dispatch/dispatch`; `dispatch models` gives qemubox each model's command words and default options. SSH allocates a tty only
if stdin and stdout are terminals.

`-e NAME=value` passes the literal value, including empty values and newlines.
`-e NAME` reads the host environment. SSH agent forwarding requires `-A`, even when
the host SSH configuration enables forwarding.
Codex connects `.agents/skills` to `.claude/skills` when the skills exist.
The bridge preserves custom `.codex/AGENTS.md` files and unrelated symlinks.

When `/tmp/capture.png` exists at boot, the VM reads that file through a private
read-only share. Writes to the same host inode appear in guest `/tmp/capture.png`.
The VM does not share the host `/tmp` directory. Creation or inode replacement
after boot requires a new boot.

The guest gets UTC time from QEMU's host-backed real-time clock.
PAM limits grant nice -20, rtprio 99 and unlimited locked memory to the user.
New mount parent directories belong to the user; existing parents keep their owner.

State lives in `~/.local/share/qemubox` (override with `QEMUBOX_HOME`). Each box pins
a base image ID and has a sparse `upper.raw` ext4 disk, sized by `QEMUBOX_DISK`
(default 40G). Writes allocate host disk blocks; ext4 discard releases
deleted blocks. The base image stays while current or referenced.
`rm` deletes a box's upper, key, config, known-hosts,
port, network mode and idle and stopped stamps.

`make image` builds from its checkout. For `qemubox build-base` from an installed
launcher, set `QEMUBOX_SOURCE` to the tools checkout. `QEMUBOX_DOCKER` selects the
Docker command and defaults to `docker`.
`QEMUBOX_QEMU` selects the qemu binary, default `qemu-system-x86_64`.

## Memory

A VM has a 24 GiB RAM ceiling, set by `QEMUBOX_MEM=24576`: MiB, or a size with an
`M`, `MiB`, `G` or `GiB` suffix.
Images with memory hotplug support boot with 1 GiB plus any remainder below 128 MiB.
Memory growth requires QEMU 8.2 or newer.
After SSH starts, the launcher requests the remaining RAM in 128 MiB blocks.
RAM grows in the background. The launcher does not wait for all RAM to come online.
For ceilings below 1152 MiB, all configured RAM is present at boot.
Boxes pinned to images without memory hotplug support boot with all configured RAM.
The launcher accepts one to nine decimal digits and preserves the exact ceiling.
`QEMUBOX_SWAP=16384` requests 16 GiB of guest swap in MiB. Set `QEMUBOX_SWAP=0`
to disable swap on the next boot. The launcher accepts one to nine decimal digits.
Boot settings apply when the box starts; joining a running box keeps its settings.

The guest allocates `/.qemubox/swap` on direct ext4 storage with mode 0600.
The guest kernel enables zswap by default (lz4, zsmalloc): pages bound for swap
are compressed in RAM first.
The guest formats the file once and reactivates the file on later boots.
A different nonzero size fails boot with the stored and requested sizes.
Choose a matching size or zero. A request at least as large as the filesystem
fails before allocation. Insufficient free space fails with the allocation error.
Swap consumes guest filesystem capacity shared with persistent files and Docker.
Disabling swap keeps its file and allocated extents.

The guest activates swap before mounting `/tmp`. The tmpfs cap is
`3 * (QEMUBOX_MEM * 1024 + SwapTotal) / 4` in whole KiB.
The guest reads active `SwapTotal` from `/proc/meminfo` and sets the cap once at boot.
Only active swap counts toward this cap. Swap can hold cold tmpfs and process pages.
The guest swap file has allocated extents. The host disk stays sparse, with physical
host allocation dependent on writes.

Every 60 seconds, the guest checks memory use under the `/qemubox` workload cgroup.
This cgroup contains SSH sessions, Docker services and containers.
Init and the reclaim loop stay outside it.
Each check reads the RAM currently online. Above half of this RAM,
the loop requests the excess through `memory.reclaim`,
up to 1 GiB per check. Each check also trims the file cache to 1 GiB, up to
1 GiB per check, with `swappiness=0` so only file pages go: virtiofs has no
shared page cache, so the host already caches the shared files. tmpfs pages
are not trimmed. No hard memory limit or balloon reduction applies.
The console records partial reclaim with before and after usage and retains stderr.
A control-file error stops the loop and triggers guest shutdown.

KVM backs guest pages when the guest touches them. The virtio-balloon device
reports free pages to the host. Host RAM release depends on QEMU and virtiofs support;
guest reclaim alone does not prove a reduction in host RAM use.
If the host has swap, the host can also swap cold guest pages.

For an 8 GiB VM: `QEMUBOX_MEM=8192 qemubox -n small .`.

## Native checks

`make test` runs the unit suite. `make test-native` starts disposable actual VMs.
The native checks require the production base with the current VM helpers and a
disk-backed fixture directory. The harness uses fixture guidance and signing keys.
It retains its private run directory for inspection and stops only its own VMs.
The screenshot check requires `/tmp/capture.png` to be absent before the run.

```sh
QEMUBOX_NATIVE=1 QEMUBOX_NATIVE_BASE="$HOME/.local/share/qemubox" \
  QEMUBOX_NATIVE_DIR="$HOME/native-fixtures" make -C qemubox test-native
```

Create the fixture directory first. `QEMUBOX_NATIVE_DOCKER` selects a host Docker
client executable with socket access. The default is `docker`.
Authenticated Codex, Pi and Antigravity turns and Claude startup checks use existing authorized
credentials in a separate controller check. The harness does not copy those credentials.
