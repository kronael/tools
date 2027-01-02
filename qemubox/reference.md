# qemubox reference

Start with the [README](README.md) for installation, commands and security warnings.
For Firefox access, downloads and troubleshooting, go to [Firebox](#firebox).

## Lifecycle

The first launch starts a VM as the systemd user unit `qemubox@<name>.service`.
Enable [lingering](README.md#install) first. QEMU runs in the foreground of that
unit. To see the serial console, run `journalctl --user -u qemubox@<name>`.

The launcher waits up to `QEMUBOX_READY_TIMEOUT` seconds for guest setup, 180 by
default. If boot fails, the launcher prints the last 40 journal entries and the unit
stops. Your session can start over SSH while Docker is still starting. If Docker
fails to start, the guest shuts down and the journal records the error.

Each share has its own user unit, `qemubox-fs@<name>-<tag>.service`, including the
read-only `cfg` and root shares. QEMU starts after these units and waits for their
sockets. If a share daemon exits, systemd stops the VM. Whenever the VM stops,
even after a failed boot, systemd stops the other share daemons too.

The VM stays busy while a session or container runs. The launcher counts established
connections to the forwarded SSH port, except the connection from `127.0.0.2` for
[socket forwarding](#what-crosses-into-the-vm). It also counts running containers
on the guest's own Docker daemon. An idle daemon does not count. If the check fails,
qemubox reports an error and keeps the VM running.

At boot and when each coding session ends, qemubox writes `QEMUBOX_LINGER` to the
box's `idle` file. The default is 1200 seconds, or twenty minutes. Once a minute,
`qemubox-check@<name>.timer` checks for an idle VM whose delay has expired.
The delay runs from the last write to `idle`, so stopping a container does not
restart the clock. The timer also handles a launch that ends before a session opens.
With `QEMUBOX_LINGER=0`, qemubox stops an idle VM as soon as a session ends.
[Firebox](#firebox) removes its VM when the session ends.

A longer delay gives you more time to join the same VM from another terminal
without waiting for boot. The launcher restarts the forwarding unit if needed.
You can change tools and models between sessions, but the VM keeps the directories,
`-v` mounts and network settings it gets at boot. Use `-n <name>` for a separate VM.
A lock protects each VM's files during startup and removal, so a second launch waits.

After power-off, the next launch uses the same disk and guest home. Each disk
records its base image and mode (trusted, `-U` or `-Q`). The launcher refuses to
start if the base is missing or the mode is missing or different. Choose another
box with `-n` or delete the disk with `qemubox rm`.

`qemubox stop <name>` stops the unit and keeps the disk: the guest is resumed
if paused and receives TERM through its init process. The init stops services,
syncs disk writes and powers off. Systemd kills qemu after 10 s.
If a share daemon exits, shutdown skips guest commands and terminates qemu.
`-f` sends SIGTERM at once. Every stop, a guest poweroff included, stamps the
box's `stopped` file. Names, globs and `-a` match as for `rm`; a stopped box
is reported and skipped.

`qemubox ls` shows whether the VM is busy, the unit's memory use and the disk
space the guest uses on the host. Sizes appear in K, M or G. A VM waiting for
`QEMUBOX_LINGER` to expire appears as `running idle`.

If a disk write fails because the host filesystem is full, QEMU pauses the guest.
Other write errors go to the guest. Both `ls` and `status` show `paused:` followed
by the reason. A new session fails immediately with the same message.

For `paused:io-error`, free space on the host. The timer resumes the VM once the
state filesystem has `QEMUBOX_RESUME_FREE` MiB free, 2048 by default. This setting
applies at boot. Zero disables recovery, so use `qemubox stop` after freeing space
in that case. Manual pauses stay paused.

During startup, the launcher checks free space after an I/O pause within the boot
timeout. Session SSH disables application keepalive timeouts so a pause can preserve
the running command. Control probes keep their timeouts. Each VM has a QMP control
socket named `qmp` in its private state directory.

`rm` accepts several names or globs, with or without the `qemubox-` prefix,
and fails if removal fails.
`rm --stopped <hours>` lists the VMs stopped for over that many whole hours
(the `stopped` marker age, else the directory age), then removes them. `prune`
takes no argument. It stops idle VMs whose `idle` stamp is at least four hours old
and removes unused bases except the `current` one. VM disks stay until `rm`.

## Build directories

At boot, qemubox looks for `node_modules`, `.venv`, `.next`, `.turbo` and `.cache`
in each project. It searches to depth 4 and skips the contents of each match,
so a nested dependency tree gets one mount. Only directories present at boot
get their own mounts.

By default, the guest sees an empty directory over each match. Each bind mount
uses a directory under `/tmp/qemubox-builds` owned by the guest user. Use `-B`
to keep those directories on the guest disk across boots. Both modes identify
directories by canonical path. A failed mount stops the launch. To use the host
directories directly, pass `-P` or `--no-ephemeral`.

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

## What crosses into the VM

Unless you use `-T`, qemubox shares your project directories through virtiofs at
their host paths. The guest can write to them, including `.git`. Use `-v path`
for an extra read-only mount or `-v path:rw` for a writable one.

By default, the guest can also change settings, credentials, skills and project
histories in the host's `~/.claude`, `~/.codex`, `~/.agents` and `~/.pi` directories.
The `~/.claude/plugins` mount is read-only. Each VM gets a private temporary filesystem
at `~/.claude/sessions` so Claude sessions on different machines cannot list or
message each other through that directory.

The guest uses your host username, UID, GID and home path. Absolute links to skills
work when the guest mounts their targets too. For example, if the host has `~/.pi`,
Pi shares its JSONL history there and can follow `agent/AGENTS.md` to `~/.claude/CLAUDE.md`.
Without a host `~/.pi`, Pi reads the box note
and available Kronael guidance from `/etc/qemubox/AGENTS.md`.

### Antigravity keeps conversations on the guest disk

Use `qemubox agy --continue` in the same box. Sharing SQLite write-ahead logs
between host and guest is unsafe, so qemubox leaves `~/.gemini` off the list of
default mounts. It also skips the host settings file, which can contain a proxy password.

Each trusted boot copies `~/.gemini/antigravity-cli/antigravity-oauth-*` so you can
use your host Google sign-in. If the desktop keyring holds the only copy, the box
gets no sign-in file. In that case, sign in at the first launch and answer the
consent prompt. The sign-in stays on the guest disk.

Antigravity cuts each rule file at 24,000 bytes. To keep the rules separate,
`guest-init` writes the box note to `~/.gemini/config/rules/qemubox.md` and
available Kronael guidance to `qemubox-wisdom.md`. If the rules directory is
read-only, boot continues with a warning.

In the guest's `settings.json`, `guest-init` removes `modelProvider` and sets
`"showFeedbackSurvey": false` and `"toolPermission": "always-proceed"`.
This lets Antigravity run tools without permission prompts. On trusted boots,
`guest-init` also sets `statusLine` to `~/.claude/hooks/statusline.py` if present.
It preserves unrelated settings and merges the bundle's `kronael` group from
`~/.claude/hooks/agy-hooks.json` into `~/.gemini/config/hooks.json` without
replacing other groups.

### Agent tokens and settings

By default, each session gets `CLAUDE_CODE_OAUTH_TOKEN`, `OPENAI_API_KEY` and
`CODEX_API_KEY` when set on the host. Only `pi` sessions automatically receive
`GEMINI_API_KEY` and `ANTHROPIC_API_KEY`, so they do not change how Claude, Codex
or Antigravity sign in. Use `-e NAME=value` to override automatic forwarding for
any tool. On first use, Pi can use a shared `~/.pi` login or one of those keys.

The image sets `AGY_CLI_DISABLE_AUTO_UPDATE=true`. To update agy, run
`qemubox build-base -f` and use the new image. The image also sets `PI_OFFLINE=1`
to stop Pi's version check and `/bug` upload. Pi and Claude use the telemetry
settings in the shared `~/.pi` and `~/.claude` directories. Antigravity stores
that choice with the account, outside `settings.json`, and offers no environment
variable for it.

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
The share uses a hard link, so `QEMUBOX_HOME` and the history file must be on
the same filesystem. A failed link stops launch.

At boot `guest-init` copies the launcher's note to `/etc/claude-code/CLAUDE.md`.
Claude Code reads the sandbox, shared mount and disk lifetime details there.
Every session gets `CLAUDE_SANDBOX=qemubox`.

### Tools in the guest

The image includes the repository's Makefile tools except `qemubox` itself.
The guest has no `/dev/kvm`. It includes `bhctl` and `socksium` but lacks Bluetooth
and a `chromium` command. In any shell, `agents` runs `claude agents`.

Each VM keeps its original image. After `qemubox build-base`, use a new VM to
try the new image. To reuse a name, save any guest files you need first.
`qemubox rm <name>` deletes the disk so the next launch uses the new image.

[Docker can still be starting](#lifecycle) when the first session opens.
Docker stores images and containers directly on the guest's ext4 disk.
Even `docker run --network host` uses the guest's network.

### SSH and gpg access

Each VM gets its own SSH key. QEMU forwards its SSH port only on the host's
loopback interface. Other guests do not get the key. Use `-G` to mount
`~/.config/gcloud` read-only and `-g` to forward `GH_TOKEN` and `GITHUB_TOKEN`.

Unless you use `-U`, the launcher starts `qemubox-fwd@<name>.service`. This user
unit holds one SSH connection for gpg-agent's restricted extra socket and your
SSH agent. It reconnects 5 s after a drop and stops with the VM.

The SSH agent answers only after a launch with `-A`. If `SSH_AUTH_SOCK` points to
a different live agent, `-A` restarts the unit with that agent. Any process running
as your guest user can use the forwarded agents until power-off, even after logout.

`-A` also copies `config`, `config.d/`, `known_hosts` and `*.pub` from the host's `~/.ssh`
into the guest's at each session start, so host aliases, users and trusted host keys work in the
box. Keep private keys outside these paths. The copy follows symbolic links.
`IdentityFile ~/.ssh/<key>` selects the agent's key through `<key>.pub` without
needing a private key in the guest.

SSH reads the host's `known_hosts` as `known_hosts2`, so new keys you accept stay
in the guest's `known_hosts`. Each copy replaces the guest's `config.d/`. If an
`Include` points outside that directory, make sure the guest has the file too.
The copies persist on the guest disk until you remove the box.

Through the gpg socket the guest can sign and decrypt with your keys while the box
runs. It cannot export your secret keys: the agent answers "Forbidden".

### Inspect files without automatic credential forwarding

For coding sessions, `-H` disables outbound networking at boot. `-U` or `--untrusted`
also skips host agent settings, SSH and gpg forwarding and `-G`. It drops the agent
tokens listed above, `GH_TOKEN`, `GITHUB_TOKEN` and `DOCKER_HOST` even if you pass
them with `-e` in `.qemuboxrc`.

**Check for secrets before using `-U`.** The guest still sees writable projects,
`-v` mounts, other `-e` variables and `/tmp/capture.png` if present at boot.
Use `-U` for `bash`, builds and tests. An agent needs credentials to sign in.

### Quarantine

Use `-Q` or `--quarantine` to keep host session history out of the default shares.
Even `sudo` in the guest cannot read files the host does not share.

| In the box | From the host |
|---|---|
| `~/.claude`, `~/.codex`, `~/.pi`, `~/.agents` | Guest directories with the exceptions below |
| `CLAUDE.md`, `settings.json` in `~/.claude` | a copy, renewed at each boot |
| its `skills`, `hooks`, `agents`, `output-styles` | your directories, read-only |

Transcripts, memory, plans, jobs, prompt and shell history, `LOCAL.md`, plugins and
`~/.claude.json` stay on the host. Copying and renewing your Claude login in the guest
could end your host session, so sign in once inside the box or export `CLAUDE_CODE_OAUTH_TOKEN`.
Use `claude setup-token` to create one. The guest still gets the Antigravity sign-in,
agent tokens and gpg socket as in a trusted box.

The guest still sees projects, their Git history, `/tmp/capture.png` and `-v` paths,
including those in `~/.qemuboxrc`. Networking stays on by default, so the agent can
search the web. The launcher checks only the host for sessions to resume, so `-Q`
implies `-N`. If the image lacks support for copying the two Claude files, run
`qemubox build-base` and use a new box.

### An SSH key that lands in a box

Pin one key to a box in `~/.ssh/authorized_keys`. Every login with that key
starts in the VM, so a broken session stays off the host:

```
command="qemubox -U -n jail bash",restrict,pty ssh-ed25519 AAAA... jail-key
```

Give the jail account a `~/.qemuboxrc` without mounts or secrets. Even under `-U`,
the account's `-v` mounts still apply, including writable ones. An idle VM uses
almost no CPU but can hold RAM until it powers off.

For a trusted key, use `command="bash -ic 'cd ~/src && exec qemubox mzsh'"`.
The `-i` flag loads the agent tokens an interactive `~/.bashrc` exports.

## Firebox

Put qemubox options before the first URL in [`firebox`](README.md#firebox).
Each launch forces `-T -U` and ignores `-n` and `--swap`. You get a fresh VM
named `firebox-<word>-<word>` with two random words and no guest swap.

If you set `QEMUBOX_HOME` in `~/.qemuboxrc`, export the same value in your shell
before you build, launch or remove a box. The firebox launcher skips both `.qemuboxrc`
files, but the systemd helpers and ordinary `qemubox` commands still read `~/.qemuboxrc`.

### What the VM can reach

- The only default host shares are the read-only base image and boot configuration.
  Firebox skips `/tmp/capture.png`. The VM sees
  your user and host names, group IDs, home path and paths to the box's files. It gets no
  SSH or gpg agent. The xpra client can also send your full name, its command line and the host's
  machine ID.
- Keep secrets out of command-line URLs, `-v` mounts and `-e` variables. Explicit
  mounts and most variables still reach the VM.
- The xpra client disables clipboard and file transfer, notifications, tray icons, remote
  control, remote logging, video decoders, microphone and webcam access.
- **Even with `-H`, Firefox and other guest programs can reach the internet** through
  the [SOCKS proxy](ARCHITECTURE.md#firebox). The host resolves each name and checks
  the first IPv4 result. The proxy accepts TCP connections to public addresses only,
  so it rejects loopback, private and multicast addresses. It carries neither UDP nor
  IPv6. Your host or router can still be reachable at a public address.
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
removes its writable disk. A boot failure, a filter failure or a terminal hangup also
starts cleanup. Closing the terminal during cleanup does not interrupt it.

If the terminal closes or the launcher crashes, run `qemubox ls` in another terminal.
**A wildcard can stop and delete live VMs.** If the box remains, use its exact name
from the `NAME` column, for example `qemubox rm qemubox-firebox-brave-turing`.
Deleting the VM does not erase every trace. The host can swap guest RAM to disk,
and the user journal keeps the VM's serial console output.

### No window or no sound

- If `firebox` is missing, check that the [install directory](README.md#install) is on
  `PATH`. If `xpra` is missing, install the client on the host.
- `the VM image has no firebox-session` means firebox refuses the image before boot.
  Update the repository and run `make -C qemubox image` from its root. Installing only
  the launcher leaves the current image in place.
- If the VM fails to boot, run `journalctl --user -u qemubox@firebox-brave-turing`.
  Replace `firebox-brave-turing` with the name after `qemubox-` in the launch message.
- `firebox: xpra did not start in 120 s` means the VM boots but the launcher cannot
  confirm [xpra startup](ARCHITECTURE.md#firebox) within about two minutes. Check the
  terminal for SSH errors and the journal above for a guest shutdown. If the xpra
  server exits with an error, `firebox-session` prints the last 20 lines of `xpra.log`.
  A timeout alone does not print that log.
- If the network filter fails, firebox exits with an error even if a window is open.
  Check the terminal for a Python error and run `python3 --version` on the host.
  The filter needs Python 3.11 or newer. For `path too long` on `filter.sock`,
  export a shorter `QEMUBOX_HOME` and build the image there before retrying.
  A single blocked connection does not stop the filter.
- If the terminal closes, [check for a leftover VM](#remove-a-leftover-box) before retrying.
- For silent playback, run `xpra attach --speaker-codec=help` on the host. If the list
  lacks `wav`, check the [audio packages](README.md#firebox). If it includes `wav`,
  check the desktop output device and the Firefox tab's mute setting.

## Configuration

Check the project's `.qemuboxrc` before launch. It can add mounts and forward
variables through `-v` and `-e`. The launcher reads default flags from `~/.qemuboxrc`,
then command-line flags, then project flags. It ignores `-A`, `-T`, `-n` and `-d` in
the project file. The guest sees a read-only mask over that file.

Write whitespace-separated flags or one `KEY=value` assignment per line, as in
an `.env` file. The launcher ignores blank lines and lines starting with `#`.
It strips matching quotes around a value without expanding or executing it.
`~/.qemuboxrc` accepts any `QEMUBOX_*` variable. Project assignments can set only
`QEMUBOX_CPUS`, `QEMUBOX_MEM`, `QEMUBOX_SWAP` and `QEMUBOX_DISK`. The launcher
names any other key in a warning and ignores it.

```sh
# ~/.qemuboxrc or a project .qemuboxrc
QEMUBOX_CPUS=8
QEMUBOX_MEM=16384
QEMUBOX_DISK=80G
```

| Command-line option | Variable | Accepted value |
|---|---|---|
| `--cpus N`, `-c` | `QEMUBOX_CPUS` | Positive whole number |
| `--mem SIZE`, `-m` | `QEMUBOX_MEM` | MiB or a size such as `16G` or `16GiB` |
| `--swap MiB` | `QEMUBOX_SWAP` | MiB, or zero to disable swap |
| `--disk SIZE`, `-z` | `QEMUBOX_DISK` | Positive size with optional `K`, `M`, `G` or `T` suffix |

For these four settings, command-line flags take priority over exported variables,
then the project `.qemuboxrc`, then `~/.qemuboxrc`. The project file accepts `-c`,
`-m` and `-z`. For swap, use `QEMUBOX_SWAP` there because `--swap` has no short form.
CPU, memory and swap settings apply at boot. Disk size applies only at creation.

Put launcher options before the tool name, a path or `exec`. The launcher reads
options from left to right and checks only the final value for each resource.
For example, `-m invalid --mem 2048` sets 2048 MiB.

Git worktrees also mount their common git directory at its host path.
Claude opens its session selector when the project has JSONL history unless you
pass `-N`. To find the history, qemubox replaces each non-alphanumeric character
in the project path with `-`.

`dispatch models` reads the alias table in `dispatch/dispatch` and gives qemubox
the command and default options for each model. Codex defaults to `gpt-6.2-sol`
at `high` effort. A `--model` or Codex `-m` after the tool name replaces the
alias's model and effort. SSH allocates a tty only if stdin and stdout are terminals.

`-e NAME=value` passes the literal value, including empty values and newlines.
`-e NAME` reads the host environment. SSH agent forwarding requires `-A`, even when
the host SSH configuration enables forwarding.
Codex connects `.agents/skills` to `.claude/skills` when the skills exist.
The bridge preserves custom `.codex/AGENTS.md` files and unrelated symlinks.

If `/tmp/capture.png` exists at boot, qemubox shares it read-only with the guest.
[Firebox](#firebox) skips this private share. Writes to the same host inode appear in guest `/tmp/capture.png`.
The VM does not share the host `/tmp` directory. Creation or inode replacement
after boot requires a new boot.

The guest gets UTC time from QEMU's host-backed real-time clock.
PAM limits grant nice -20, rtprio 99 and unlimited locked memory to the user.
New mount parent directories belong to the user; existing parents keep their owner.

State lives in `~/.local/share/qemubox` (override with `QEMUBOX_HOME`). Each box pins
a base image ID and has a sparse `upper.raw` ext4 disk, sized by `QEMUBOX_DISK`
(default 40G). Writes allocate host disk blocks. The guest mounts ext4 with
continuous discard, so deleting files returns space to the host through the
virtual disk. The base image stays while current or referenced.
`rm` deletes a box's upper, key, config, known-hosts,
port, network mode and idle and stopped stamps.

`make image` builds from its checkout. For `qemubox build-base` from an installed
launcher, set `QEMUBOX_SOURCE` to the tools checkout. `QEMUBOX_DOCKER` selects the
Docker command and defaults to `docker`.
`QEMUBOX_QEMU` selects the qemu binary, default `qemu-system-x86_64`.

## Memory

By default, a VM gets up to 24 GiB of RAM (`QEMUBOX_MEM=24576`) and 16 GiB of
guest swap (`QEMUBOX_SWAP=16384`). Both settings take one to nine decimal digits
in MiB. For RAM you can also use `M`, `MiB`, `G` or `GiB`. Set `QEMUBOX_SWAP=0`
to disable swap. Changes apply at the next boot, even if you open another session now.

The VM boots with all its RAM if the image lacks memory hotplug support or the
ceiling is below 1152 MiB. Otherwise it starts with 1 GiB plus any remainder below
128 MiB. After SSH starts, the launcher requests the rest in 128 MiB blocks to
reach the exact ceiling. Your session can start while RAM comes online.
Memory growth requires QEMU 8.2 or newer.

Swap takes space on the same ext4 filesystem as persistent files and Docker.
The guest allocates `/.qemubox/swap` with mode 0600 and formats it once. It rejects
a request as large as the filesystem or larger before allocation. If the remaining
space is insufficient, boot fails with the allocation error.

On later boots, use the stored size or zero. Any other size stops boot and the
error shows both sizes. Disabling swap keeps the file and its allocated space.
By default, the guest kernel uses zswap (lz4, zsmalloc) to compress pages in RAM
before writing them to swap.

The guest activates swap before mounting `/tmp`. The tmpfs cap is
`3 * (QEMUBOX_MEM * 1024 + SwapTotal) / 4` in whole KiB.
The guest reads active `SwapTotal` from `/proc/meminfo` and sets the cap once at boot.
Only active swap counts toward this cap. Swap can hold cold tmpfs and process pages.
The guest swap file has allocated extents. The host disk stays sparse, with physical
host allocation dependent on writes.

Every 60 seconds, the guest checks the `/qemubox` cgroup, which holds SSH sessions,
Docker services and containers. Init and the reclaim loop stay outside it.
The loop can make two requests through `memory.reclaim` per check.

- If usage exceeds half the RAM currently online, reclaim up to 1 GiB of the excess.
- If the file cache exceeds 1 GiB, reclaim up to 1 GiB of that excess too.
  This request uses `swappiness=0` to spare tmpfs pages. The host already caches
  shared files because virtiofs gives host and guest separate page caches.

Neither request imposes a hard memory limit or shrinks the balloon.
The console records partial reclaim with before and after usage and retains stderr.
A control-file error stops the loop and triggers guest shutdown.

KVM backs guest pages when the guest touches them. The virtio-balloon device
reports free pages to the host. Host RAM release depends on QEMU and virtiofs support;
guest reclaim alone does not prove a reduction in host RAM use.
If the host has swap, the host can also swap cold guest pages.

For an 8 GiB VM: `QEMUBOX_MEM=8192 qemubox -n small .`.

## Native checks

`make test` runs the unit suite. `make test-native` starts disposable VMs.
The [firebox tests](test-firebox.sh) use stand-ins for SSH and xpra. The native
suite does not start Firefox.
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
