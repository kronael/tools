# qemubox

Real isolation with zero ceremony — **security that gets out of your way.**

A QEMU VM runs a coding agent with its own kernel. Project files and agent
config are shared with the host. The VM powers off twenty minutes after its
last session exits; its disk and guest home survive the next launch.
`qemubox rm` deletes the disk.
Build tmpfs mounts last for one boot. Files written to host shares remain.
[Firebox](#firebox) runs Firefox in a separate, throwaway VM.
Boot path, boot time and gpg signing internals: [ARCHITECTURE](ARCHITECTURE.md).

## Install

```sh
cd qemubox
make install
```

`make install` puts `qemubox` and its `firebox` link in `~/.local/bin` by default, then runs the
same VM build as `make image`, even with parallel Make. If the build fails or
is interrupted, run `make image` to retry it.
`qemubox build-base -f` or `--force` refreshes the agent CLI build layer.
`build-base` and `rm` remove each base that is not current and that no VM uses.

System packages:

```sh
# Debian
sudo apt install qemu-system-x86 virtiofsd openssh-client tar python3 \
    e2fsprogs docker.io docker-cli
# Arch
sudo pacman -S qemu-base virtiofsd openssh tar python e2fsprogs docker
# Fedora
sudo dnf install qemu virtiofsd openssh-clients tar python3 e2fsprogs moby-engine docker-cli
```

The build needs Docker and GNU tar. It streams the Docker export directly to
the state filesystem and preserves file modes. All files in the rootfs belong
to the host user; the read-only root share maps that user to guest root in both
directions. The build checks free space against the merged rootfs size plus
1 GiB before export.
Published rootfs directories stay immutable; only their root share uses permanent
virtiofs caching. Project and config shares keep automatic caching.
Debian installs `mkfs.ext4` in `/usr/sbin`; the launcher adds that directory to PATH.

KVM acceleration needs read and write access to `/dev/kvm`. Without it qemubox falls back to slow
software emulation.

Each VM is a systemd user unit. A launch needs systemd 254 or newer,
`systemctl --user` to answer,
`ss` from iproute2, and lingering, without which the user manager stops every
VM at your last logout. A launch refuses to start without lingering; enable it
once with `loginctl enable-linger $(id -un)`.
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

Each `virtiofsd` unit asks for the manager's full limit; login shells keep
theirs. A running share takes the limit with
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
qemubox -Q -n fresh .      # quarantine: an agent that sees none of your past sessions
qemubox -c 8 -m 16G -z 80G .    # size the VM: --cpus, --mem, --disk (--swap MiB too)
```

`qemubox [tool] [dirs] [args]`. The first bare (non-path) argument is the tool:
`claude` (default, opus @ high), `haiku` / `sonnet` / `opus` / `fable` for
Claude models, `agents` for Claude Code's agent view (`agents` in a box shell too), `codex` / `gpt` / `mini` /
`spark` for Codex, `pi` and `agy` with their own default models and resume
arguments, `helium` (medium) / `neon` / `carbon` (high) for agy on a Gemini model, `bash` / `zsh` for
a login shell, or any binary in the VM. `exec <cmd>` passes every later argument
through untouched. The aliases are the models of the [dispatch](../dispatch/) tool,
which `make install` installs beside `qemubox`; `dispatch/dispatch` holds the one
model table. The default VM name is the project dir basename; `-n name` gives a separate box.

`-T` starts a temporary session: qemubox mounts no project dir, and the
session starts in `/tmp/work` on the guest tmpfs, which power-off clears.
Each `-T` run gets a new random VM name, such as `brave-turing`,
unless `-n` names it. `-v` still adds host paths, a dir argument is an error,
and `-T` implies `-N`. Scratch VMs stay on disk after power-off: `qemubox ls`
lists them and `qemubox rm` removes them.

qemubox does not mount a sensitive path: `/`, a top-level dir such as `/etc`
or `/home`, `$HOME`, an ancestor of `$HOME`, or a hidden dir directly in
`$HOME`. A project dir or `-v` path of that kind is an error. A run from such
a dir with no dir argument starts a scratch VM, as `-T` does. The guest home
then stays the guest's own, so the guest shell uses only the image's `/etc`
defaults and not the host dotfiles. `--mount-sensitive` mounts the path.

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
qemubox build-base       # (re)bake the prebuilt base image
```

## Firebox

`firebox [options] [url...]` opens Firefox ESR with a fresh profile. The xpra client
shows the windows on your desktop and adds `(firebox)` to each title.
Its [display and sound tests](ARCHITECTURE.md#firebox) ran without a VM; no real VM has run it yet.

Follow [Install](#install), even if you already use qemubox. The host also needs Python 3.11
or newer and [xpra](https://github.com/Xpra-org/xpra/wiki/Download) 6 or newer; the 5.1 series does not start.
For sound, install GStreamer with Python bindings and WAV support. On Arch the audio packages
are `gst-python` and `gst-plugins-good`. Try either command in a desktop terminal.

```sh
firebox
firebox -m 8G https://example.org/ https://example.com/
```

By default the VM gets no project, agent credentials or host Firefox profile.
Sites still see your public IP address. Close the last window to discard the VM and its downloads. See [access limits, downloads, cleanup and troubleshooting](reference.md#firebox).

## Security posture

For coding sessions, qemubox gives you:

- **Host-filesystem confinement.** The guest is a real VM with its own kernel;
  it can only touch the project dir(s) you mount and its own persistent disk.
  Host paths outside the shares stay inaccessible unless explicitly forwarded.
- **Persistent guest storage.** The ext4 upper keeps installs and guest
  files across boots. `qemubox rm` deletes it.
- **A seccomp filter on qemu.** `-sandbox on` blocks exec, setuid and other
  calls qemu does not need, as libvirt does for every VM.

What it does **not** give you — do **not** run genuinely hostile code here:

- **Your real agent credentials are shared read-write.** Qemubox
  shares your live `~/.claude` / `~/.codex` / `~/.pi` (tokens included) and the agent
  token variables, and copies your Antigravity sign-in.
  Guest code can read, change and exfiltrate those tokens and config files.
  `-Q` [shares none of these directories](reference.md#quarantine).
- **Each box except `-U` can use your keys until it powers off.** It signs and decrypts
  through your gpg-agent, and after `-A` uses your SSH agent, also with no
  session open.
- **Writable shares reach host code.** The project dir is shared read-write,
  also under `-U`. Guest code can change `.git/hooks`, a `Makefile` or a
  package script there, or a hook in `~/.claude` or `~/.pi`; the host runs
  that change at your next host `git`, `make` or agent start. To inspect
  untrusted code, use `-U -T -v <dir>`: no credentials, no network, the
  project read-only; `-v` mounts in `~/.qemuboxrc` still apply.
- **Outbound network is on by default.** Pass `-H` (egress kill-switch) to
  disable it, or `-U` for a credential-free, network-off inspection mode.
  Without either, the path for exfiltration is open.
- **In-guest agents run with permission checks bypassed**
  (`--dangerously-skip-permissions` / `--dangerously-bypass-approvals-and-sandbox`;
  Antigravity through `"toolPermission": "always-proceed"`; Pi keeps its own policy)
  and the guest user has passwordless sudo.

## Reference

[reference.md](reference.md) holds the details:

- [Lifecycle](reference.md#lifecycle) — the systemd unit, readiness, idle power-off, `stop`, `rm` and `prune`
- [Build directories](reference.md#build-directories) — the dependency dirs each box overmounts
- [What crosses into the VM](reference.md#what-crosses-into-the-vm) — mounts, agent config, tokens and sockets
- [Configuration](reference.md#configuration) — `.qemuboxrc` files, resource flags and their precedence
- [Memory](reference.md#memory) — the RAM ceiling, hotplug, swap and zswap
- [Native checks](reference.md#native-checks) — `make test-native` against real VMs
