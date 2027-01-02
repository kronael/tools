# qemubox architecture

How a VM boots, where the boot time goes, and how gpg signing reaches the
guest. Usage and flags: [README](README.md). Lifecycle, mounts, settings and
memory: [reference](reference.md).

## The VM build caches the toolchains

```text
[Base packages] ──► [Toolchains and agents] ──► [Local tools] ──► [Firefox, xpra and guest files]
```

One Docker stage produces the VM image. APT, NVM, Go, uv, npm and Bun clear
their caches within their install layers. Edits to `firebox-session` reuse the
Firefox and xpra layer. The launcher exports the rootfs to a
directory named by the Docker image ID.

The launcher caches the pinned kernel and initrd by a hash of
`Dockerfile.kernel`, `kernel.fragment` and `initrd-init`.

## Boot runs launcher, systemd units, QEMU, then guest-init

```
┌──────────────────┐     ┌──────────────────────┐     ┌──────────────────────┐
│ qemubox launcher ├────►│ systemd user units   ├────►│ QEMU q35 with KVM    │
│ start_box        │     │ one virtiofsd/share  │     │ pinned kernel+initrd │
└──────────────────┘     └──────────────────────┘     └──────────┬───────────┘
         ▲                                                       │
         │                                            ┌──────────▼───────────┐
         │                                            │ initrd-init          │
         │                                            │ tini                 │
         │                                            │ guest-init           │
         │                                            │ sshd                 │
         │                                            └──────────┬───────────┘
         │  SSH: ready poll, env file, session                   │
         └───────────────────────────────────────────────────────┘
```

- `qemubox` starts one virtiofsd per share, then QEMU, as systemd user units.
- `Dockerfile.kernel` builds a pinned Linux with every needed driver built in;
  `kernel.fragment` holds the options. The initrd loads no modules.
- `initrd-init` mounts the base image read-only over virtiofs, overlays the
  persistent ext4 disk on it, and runs `tini`, which runs `guest-init`.
  The guest has no systemd.
- `guest-init` sets up the user, swap, `/tmp` and the shares, writes the agent
  guidance (`/etc/qemubox/AGENTS.md`, linked for a guest-only Pi, and the
  Antigravity rule and settings), starts Docker and sshd, then writes
  `/run/qemubox/ready`. Pi history is JSONL and rides the shared `~/.pi`;
  Antigravity keeps conversation SQLite files on the guest overlay because
  sharing their write-ahead logs across host and VM is unsafe.
- The launcher polls that file over SSH, asks QMP for the rest of the RAM,
  sends the session variables over SSH, then opens the session over SSH.
  The RAM split is in [reference § Memory](reference.md#memory).

## Firebox

The [firebox session](reference.md#firebox) uses one SSH connection for two forwards.
QEMU restricts the guest network. The host opens both the display connection and
the outbound TCP connections.

```text
guest                                            host
Firefox ◄──► xpra ◄──► xpra.sock ◄─── ssh -L ───► xpra client
Firefox ──► SOCKS5 at 127.0.0.1:1080 ─ ssh -R ──► filter.sock ──► filter_net
```

`firebox-session` starts Firefox as a child of xpra. A socket can appear before xpra
finishes its codec checks. To avoid a blank window, `show_window` waits about 120 seconds
for xpra to run `touch ready` in `/tmp/work`. `XPRA_OPAQUE_REGION=0` tells the server to ignore
Firefox's opaque region hint, which can hide the first window.

In a video test without a VM, xpra 6.4.4 on the host side and 5.1.7 on the guest side
deliver 42 to 49 frames per second with RGB and 11 to 24 with H.264 or WebP.
The client requests RGB for speed and WAV to keep both audio channels.
`XPRA_SOUND_START_TIMEOUT`, in xpra 7 `XPRA_AUDIO_START_TIMEOUT`, gives the sound helper
60 seconds to start.
All 12 consecutive starts in this setup produce a window and stereo sound.

When the last window closes or Firefox ends, the xpra server exits. The client does not reconnect.
The launcher runs `leave_session` when the client or `filter_net` ends. The signal
handlers ignore repeated hangups during cleanup. The session takes no terminal
input, and `cat -v` makes escape characters visible in its output.

## A cold boot took 3.8 s to the ready file

Measured 2026-10-25 on the host: KVM, QEMU 11.1, the full image, 2 GiB boot
RAM, no `pci=lastbus=0`. Times count from the start of the VM's systemd unit,
read from the host journal and the guest kernel log.

| Phase | Time |
|---|---:|
| Unit start to Linux start, inferred | about 0.8 s |
| Linux start to `/init` | 1.99 s |
| `guest-init` to the ready file | about 1.0 s |
| Ready file to an authenticated SSH session | 0.76 s |
| Unit start to the ready file, best run | 3.79 s |

The ready file came at 3.8–5.5 s over all runs.

## Three cuts shorten the boot

Measured 2026-11-11 in nested KVM: QEMU 11.1.2, the pinned Linux 6.12.114,
4 vCPUs, `-machine q35`, a static test init, no disks, shares or network.
Time from QEMU start to the first serial line of init, median of 3 runs.

| Configuration | Median |
|---|---:|
| 2 GiB boot RAM | 1.93 s |
| Add `pci=lastbus=0` | 1.31 s |
| Add 1 GiB boot RAM, as shipped | 1.10 s |

- `pci=lastbus=0` stops the kernel probing 255 absent PCI buses. With
  `initcall_debug`, that probe took 448 ms in `pci_subsys_init`. ACPI and
  bridge enumeration still find every device.
- `ensure_box` boots with 1 GiB when the image supports memory growth and the
  ceiling is 1152 MiB or more. The rest arrives after SSH starts.
- `guest-init` creates only an Ed25519 SSH host key, once per disk. Standalone,
  5 runs each in a qemubox guest: 7 ms, against 147 ms for `ssh-keygen -A`.

A cold interactive shell in about 1 s is unproven. In nested KVM, a minimal
guest with the real devices took 2.19 s to a device-ready marker, before
`guest-init` and SSH; one run, with qboot. Re-entering a running VM skips the
boot.

## Measured options not adopted

| Option | Measured | Why not |
|---|---|---|
| qboot firmware | 95 ms faster, nested KVM | One more pinned build artifact for under 0.1 s |
| Direct `vmlinux` boot, PVH | 125 ms faster, nested KVM | Skips kernel address randomization |
| `microvm` machine | 2.5–2.8 s to init against 0.65–1.06 s for q35, distro kernel, host, 2026-10-20 | QEMU did not exit at guest power-off; the shares and RAM growth use PCI devices |
| Swap set up beside user setup | not measured | Adds a background step to `guest-init` |
| Snapshot and restore | not measured | A restore can replay stale share state over newer host files |

## SSH round trips are the largest open cut

By the 2026-10-25 phases, largest first:

- SSH: the launcher opens at least three connections in sequence: the ready
  poll, the env file and the session.
- `guest-init`: user and group setup and swap setup run on every boot,
  about 1.0 s together with the rest of `guest-init`.
- Before Linux: launcher, virtiofsd start, QEMU start and firmware are not
  timed apart.

## One service per trusted box holds the gpg and SSH agent sockets

```
host               qemubox-fwd@<name>      guest
┌──────────────────────┐   ssh -A   ┌───────────────────────────┐
│ SSH agent, through   │◄───────────┤ ~/.ssh/agent.sock         │
│ <state>/ssh-agent    │            │ ssh, git push             │
└──────────────────────┘            └───────────────────────────┘
┌──────────────────────┐   ssh -R   ┌───────────────────────────┐
│ gpg-agent            │◄───────────┤ ~/.gnupg/S.gpg-agent      │
│ extra socket         │            │ gpg, git commit -S        │
└──────────────────────┘            └─────────────▲─────────────┘
┌──────────────────────┐  virtiofs  ┌─────────────┴─────────────┐
│ gpg --export         ├───────────►│ ~/.gnupg/pubring.kbx      │
│ hostcfg/.gnupg/      │  ro mount  │ link to /mnt/qemubox-home │
└──────────────────────┘            └───────────────────────────┘
```

- Sessions open no agent forward: of two connections that bind one guest path, only
  the newer one is reachable.
- The service connects from `127.0.0.2`, so the idle check does not count it as
  a session. It is bound to the VM unit and stops with it; any other end restarts it.
- `forward_box` tries `systemctl start` before `systemd-run`: a unit that waits
  for its restart is still loaded, and `systemd-run` refuses its name. When a
  launch reports "already loaded", the cause is in the unit's journal.
- `-A` takes over a host agent only when it answers: `ssh-add -l` exits 1 for a
  live agent without keys and 2 for one it cannot reach.
- The SSH agent goes through `ssh -A`, not `-R`: only `-A` tells the host agent
  that a request is remote, so it refuses to load a provider library. `-A` needs
  a session, so the service runs `sleep`, after it links `~/.ssh/agent.sock` to
  the socket sshd made.
- No connection to a box reads your SSH config (`-F none`): an `IdentityAgent`
  there would give the box an agent without `-A`, and a `ControlPersist` master
  would keep an idle box up.
- `ssh-agent` in the box's state dir is a link that a `-A` launch points at its
  `SSH_AUTH_SOCK`. Boot deletes it, so without `-A` the guest gets no agent.
- The gpg forward uses the agent's extra socket. The guest can sign and decrypt;
  the agent refuses secret-key export.
- The guest has no systemd, so `/run/user/<uid>` does not exist and guest gpg
  looks for its agent in `~/.gnupg`, where the forward lands.
- On trusted boots, `guest-init` adds `no-autostart` to `~/.gnupg/gpg.conf`
  if missing and keeps guest edits. If the forward goes down, OpenPGP signing
  with Git fails without starting a local agent over the socket. Untrusted
  boots (`-U`) leave the file alone. The setting applies only to `gpg`.
  `gpgsm`, `gpg-connect-agent` and `gpgconf --launch gpg-agent` can still
  start a local agent.
- The launcher deletes every staged `pubring.*`, then writes
  `gpg --no-armor --output - --export`. The export reads any host store,
  keyboxd included, and ignores `armor` and `output` in `gpg.conf`.
  Guest gpg reads the OpenPGP export under the keybox name.
- The launcher also stages the host `~/.gitconfig`, which carries git's
  signing settings.
