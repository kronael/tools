# qemubox

Real isolation with zero ceremony — **security that gets out of your way.**

Run `qemubox` in a project directory to start Claude Code in a QEMU virtual machine (VM).
The VM has its own kernel, but it shares your project files and agent settings with
the host. **Guest edits to shared files change your host files.** Read the
[security warnings](#security-posture) before you run unfamiliar code.

By default, the VM powers off about twenty minutes after the last session ends
unless a container is still running. Power-off clears temporary build directories
but keeps the guest home and installed software until you run `qemubox rm`.
For Firefox in a separate, throwaway VM, see [Firebox](#firebox).

## Install

Install the system packages for your distribution first.

```sh
# Debian
sudo apt install qemu-system-x86 virtiofsd openssh-client tar python3 \
    e2fsprogs docker.io docker-cli
# Arch
sudo pacman -S qemu-base virtiofsd openssh tar python e2fsprogs docker
# Fedora
sudo dnf install qemu virtiofsd openssh-clients tar python3 e2fsprogs moby-engine docker-cli
```

Make sure your account can run Docker and GNU tar. Start in the repository root.

```sh
cd qemubox
make install
```

`make install` puts `qemubox` and its `firebox` link in `~/.local/bin` by default.
Even with parallel Make, installation finishes before `make image` builds the VM image.
If the build fails or stops early, retry with `make image`.
See the [architecture guide](ARCHITECTURE.md) for disk space, caching, boot times and gpg signing.
To refresh the agent tools, set [`QEMUBOX_SOURCE`](reference.md#configuration) and run
`qemubox build-base -f` or `qemubox build-base --force`. Both `build-base` and `rm`
remove unused base images except the current one.

KVM acceleration needs read and write access to `/dev/kvm`. Without it qemubox falls back to slow
software emulation.

Each VM runs as a systemd user unit. You need systemd 254 or newer, a user manager
that answers `systemctl --user` and `ss` from iproute2. Before the first launch, run
`loginctl enable-linger $(id -un)` once. qemubox requires lingering so the user manager
keeps your VMs running when you log out.

On Debian the launcher adds `/usr/sbin` to `PATH` to find `mkfs.ext4`.
The launcher finds `virtiofsd` in PATH, `/usr/lib/virtiofsd`, or
`/usr/libexec/virtiofsd`. The daemon must support `--readonly` and
`--translate-uid`/`--translate-gid` with `map:` mappings.
`virtiofsd` holds one open file for each share file the guest caches, so a
share with millions of files needs a high open-file limit. The systemd
default of 524288 fails in the guest with "Too many open files". As root,
raise the limit of your systemd user manager, then log in again:

```sh
mkdir -p /etc/systemd/system/user@.service.d
printf '[Service]\nLimitNOFILE=16777216\n' \
    > /etc/systemd/system/user@.service.d/nofile.conf
```

Each `virtiofsd` unit requests the manager's full limit. Login shells keep
their own limits. To raise the limit for a running share, use
`prlimit --pid <virtiofsd pid> --nofile=16777216:16777216`.

## Usage

```sh
qemubox                    # mount current dir, run claude in the VM
qemubox ~/src/repo         # mount a repo, run claude there
qemubox haiku ~/src/repo   # pick a Claude model alias
qemubox codex ~/src/repo   # run Codex instead
qemubox pi ~/src/repo      # run Pi (qemubox pi --continue resumes)
qemubox agy ~/src/repo     # run Antigravity (qemubox agy --continue resumes)
qemubox neon ~/src/repo    # agy on a Gemini model: helium, neon or carbon
qemubox agents ~/src/repo  # Claude Code agent view; jobs stop when the box idles out
qemubox cargo test .       # run any command in the mounted dir
qemubox zsh                # shell into the project's VM (-n name for a separate box)
qemubox mzsh               # zsh for a phone: host name prompt, history search on Up, suggestions
qemubox exec make test     # run a command in the project's VM
qemubox -v ~/src/lib .     # extra read-only mount (:rw for read-write)
qemubox -T zsh             # new scratch VM: no project mount, works in /tmp/work
qemubox -N                 # new Claude session, no resume picker
qemubox -Q -n fresh .      # quarantine keeps host session history out of the box
qemubox -c 8 -m 16G -z 80G .    # size the VM: --cpus, --mem, --disk (--swap MiB too)
```

Use `qemubox [tool] [dirs] [args]`. The first argument after the options selects the tool
unless it starts with `/` or `./` or is `.`. The last directory sets the working directory.
Its last path component gives the VM its default name.
Use `-n name` for a separate box. To pass every argument unchanged, use `exec <cmd>`.

| Tool | What runs in the VM |
|---|---|
| `claude` or no tool | Claude Code with Opus at high effort |
| `haiku`, `sonnet`, `opus`, `fable` | Claude Code with the named model |
| `agents` | Claude Code's agent view, also available as `agents` in a box shell |
| `codex`, `gpt`, `mini`, `spark` | Codex |
| `pi`, `agy` | Pi or Antigravity with its own default model and resume options |
| `helium`, `neon`, `carbon` | Antigravity with Gemini (Helium at medium effort, Neon and Carbon at high) |
| `bash`, `zsh`, `sh` | A login shell (`sh` starts zsh) |
| Any other command | The corresponding binary in the VM |

`make install` includes [dispatch](../dispatch/). Its model table in `dispatch/dispatch`
defines the aliases.

Use `-T` to work without a project mount. The session starts in `/tmp/work`,
which disappears at power-off. The VM disk remains. Find it with `qemubox ls`
and remove it with `qemubox rm`. Unless you supply `-n`, each `-T` run gets a
random name such as `brave-turing`. `-T` implies `-N` and rejects project
directories. You can still share host paths with `-v`.

By default, qemubox rejects sensitive paths as project directories or `-v` mounts.
These include `/`, top-level directories such as `/etc` and `/home`, `$HOME`, its ancestors
and hidden directories directly under `$HOME`. Use `--mount-sensitive` to allow the mount.
If you start there without naming a directory, qemubox defaults to a scratch VM.
The guest shell uses the image's `/etc` defaults and its own dotfiles, but qemubox
still shares agent settings by default.

Management:

```sh
qemubox ls               # list NAME STATUS USE RAM USED CACHE TMPFS DISK MOUNT
qemubox status repo      # one VM's unit, state, ssh and port without a shell
qemubox start repo       # open a VM on the project dir it was made for
qemubox stop repo        # power one VM off, keep its disk (-f: SIGTERM qemu at once)
qemubox stop -a          # power every running VM off
qemubox rm repo          # remove one VM by exact name
qemubox rm 'repo-*'      # remove by glob (only * or ? trigger glob matching)
qemubox rm -a            # remove all VMs (bare `rm` refuses; -a or '*' means all)
qemubox rm --stopped 72  # remove VMs stopped for over 72 whole hours
qemubox prune            # stop running idle VMs past 4h; reclaim unused bases
qemubox build-base       # build the base image
```

## Firebox

`firebox [options] [url...]` starts Firefox ESR with a fresh profile in a new VM.
The xpra client shows the windows on your desktop with `(firebox)` in each title.
The [display and sound tests](ARCHITECTURE.md#firebox) run without a VM.
**Real VM testing covers boot only. A complete firebox session remains untested.**

Follow [Install](#install) even if you already use qemubox. The host also needs Python 3.11
or newer and [xpra](https://github.com/Xpra-org/xpra/wiki/Download) 6 or newer.
The 5.1 client cannot start with these options.
For sound, install GStreamer with Python bindings and WAV support. On Arch the audio packages
are `gst-python` and `gst-plugins-good`. Try either command in a desktop terminal.

```sh
firebox
firebox -m 8G https://example.org/ https://example.com/
```

By default the VM gets no project, agent credentials or host Firefox profile.
Sites still see your public IP address. Closing the last window discards the VM
and its downloads. See [access limits, saving files and troubleshooting](reference.md#firebox).

## Security posture

**Do not run hostile code here.** The VM has its own kernel and persistent ext4 disk.
The guest sees host files through shares and explicit forwards. QEMU's seccomp filter
(`-sandbox on`) blocks `exec`, `setuid` and other system calls. It does not protect
the files and credentials you share with a coding session.

- Guest code can change your project even under `-U`. It can edit `.git/hooks`,
  a `Makefile`, a package script or a shared hook in `~/.claude` or `~/.pi`.
  Your next `git`, `make` or agent run on the host can execute those changes.
- By default, the guest can read and change files in `~/.claude`, `~/.codex`,
  `~/.agents` and `~/.pi`, including credentials. It also gets agent tokens and a copy
  of your Antigravity sign-in file. [Quarantine with `-Q`](reference.md#quarantine) hides host
  session history but still passes tokens and the sign-in file.
- Except under `-U`, guest processes can sign and decrypt through your gpg-agent.
  After `-A` they can also use your SSH agent. Access lasts until power-off,
  even with no session open.
- Outbound networking defaults to on, so guest code can send your data and tokens
  elsewhere. Use `-H` or `-U` at boot to disable it for coding sessions.
- The guest user has passwordless sudo. Claude uses `--dangerously-skip-permissions`
  and Codex uses `--dangerously-bypass-approvals-and-sandbox`. Antigravity gets
  `"toolPermission": "always-proceed"`. Pi keeps its own policy.

Before inspecting unfamiliar code, check `~/.qemuboxrc` for extra `-v` mounts and
`-e` variables. Use `-U -T -v <dir>` to mount the project read-only without automatic
credential forwarding or outbound networking. [Check what still crosses into the VM](reference.md#what-crosses-into-the-vm).

## Reference

[reference.md](reference.md) holds the details:

- [Lifecycle](reference.md#lifecycle) — the systemd unit, readiness, idle power-off, `stop`, `rm` and `prune`
- [Build directories](reference.md#build-directories) — the dependency dirs each box overmounts
- [What crosses into the VM](reference.md#what-crosses-into-the-vm) — mounts, agent config, tokens and sockets
- [Configuration](reference.md#configuration) — `.qemuboxrc` files, resource flags and their precedence
- [Memory](reference.md#memory) — the RAM ceiling, hotplug, swap and zswap
- [Native checks](reference.md#native-checks) — `make test-native` against real VMs
