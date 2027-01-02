# qemubox architecture

For installation and commands, see the [README](README.md). The [reference](reference.md)
covers the VM lifecycle, mounts, settings and memory.

## The VM build caches the toolchains

```text
[Base packages] ──► [Toolchains and agents] ──► [Local tools] ──► [Firefox, xpra and guest files]
```

One Docker stage builds the image. APT, NVM, Go, uv, npm and Bun clear their caches
in their install layers. Edits to `firebox-session` reuse the Firefox and xpra layer.

Before export, the launcher checks for space on the state filesystem for the merged
root filesystem plus 1 GiB. GNU tar unpacks the Docker export directly into a directory
named after the image ID. It preserves file modes and gives the host user ownership.
The read-only root share maps that user to guest root in both directions. Only this
share uses permanent virtiofs caching because the published files never change.
Project and configuration shares use automatic caching.

The launcher caches the pinned kernel and initrd by a hash of `Dockerfile.kernel`,
`kernel.fragment` and `initrd-init`. The kernel includes all the drivers the guest
needs, so the initrd loads no modules.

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

- `initrd-init` mounts the base image read-only over virtiofs, overlays the
  persistent ext4 disk on it, and runs `tini`, which runs `guest-init`.
  The guest has no systemd.
- `guest-init` starts Docker after it sets up the user. While Docker starts,
  `guest-init` sets up swap, `/tmp`, the shares and agent settings. It starts
  sshd and writes `/run/qemubox/ready` without waiting for Docker to answer.
- The launcher checks for `/run/qemubox/ready` over SSH. Once it finds the file,
  it requests the [remaining RAM](reference.md#memory) through QEMU's control
  protocol (QMP), sends the session variables over SSH and opens the SSH session.

Pi shares JSONL history through `~/.pi` when available. Otherwise, `guest-init` links
`/etc/qemubox/AGENTS.md` for Pi. The [agent settings](reference.md#what-crosses-into-the-vm)
explain why Antigravity keeps its SQLite files in the guest.

## Firebox

Before boot, `ensure_box` checks for `/usr/local/bin/firebox-session` in the image.
QEMU restricts the guest network, so the [firebox session](reference.md#firebox) uses
two forwards over one SSH connection. The host connects to the guest display and
opens outbound TCP connections for the guest through `filter_net`.

```text
guest                                            host
Firefox ◄──► xpra ◄──► xpra.sock ◄─── ssh -L ───► xpra client
Firefox ──► SOCKS5 at 127.0.0.1:1080 ─ ssh -R ──► filter.sock ──► filter_net
```

`firebox-session` starts Firefox as a child of xpra. The socket can appear before
xpra finishes checking its codecs, so connecting immediately can leave the window blank.
To avoid this, `show_window` polls over SSH for `/tmp/work/ready`, which xpra creates
with `touch ready`. It gives up after about 120 seconds or sooner if the session ends.
`XPRA_OPAQUE_REGION=0` tells the server to ignore Firefox's opaque region hint,
which can hide the first window.

In a video test without a VM, the xpra 6.4.4 client and 5.1.7 server
deliver 42 to 49 frames per second with RGB and 11 to 24 with H.264 or WebP.
The client requests RGB for speed and WAV to keep both audio channels.
The client sets `XPRA_SOUND_START_TIMEOUT` and xpra 7's `XPRA_AUDIO_START_TIMEOUT`
to allow the sound helper 60 seconds to start. All 12 consecutive starts in this
setup produce a window and stereo sound.

When the last window closes or Firefox ends, the xpra server exits. The client does not reconnect.
The launcher waits for the client or `filter_net` to exit and returns the first exit status
if cleanup succeeds. During cleanup, `leave_session` ignores repeated hangups and writes
directly to the original standard error. The session takes no terminal input.
`cat -v` makes escape characters visible in the session output.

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
| Keep `pci=lastbus=0` and reduce boot RAM to 1 GiB | 1.10 s |

- `pci=lastbus=0` stops the kernel probing 255 absent PCI buses. With
  `initcall_debug`, that probe took 448 ms in `pci_subsys_init`. ACPI and
  bridge enumeration still find every device.
- With memory growth and a ceiling of at least 1152 MiB, `ensure_box` reserves 1 GiB
  plus any remainder below 128 MiB for boot. The rest arrives after SSH starts.
- `guest-init` creates only an Ed25519 SSH host key, once per disk. Standalone,
  5 runs each in a qemubox guest: 7 ms, against 147 ms for `ssh-keygen -A`.

These tests do not establish a 1 s cold start for an interactive shell. In one nested
KVM run with qboot, a minimal guest with real devices takes 2.19 s just to reach
the device-ready marker, before `guest-init` or SSH. Joining a running VM skips boot.

## Measured options not adopted

| Option | Measured | Why not |
|---|---|---|
| qboot firmware | 95 ms faster, nested KVM | One more pinned build artifact for under 0.1 s |
| Direct `vmlinux` boot, PVH | 125 ms faster, nested KVM | Skips kernel address randomization |
| `microvm` machine | 2.5–2.8 s to init against 0.65–1.06 s for q35, distro kernel, host, 2026-10-20 | QEMU did not exit at guest power-off; the shares and RAM growth use PCI devices |
| Swap set up beside user setup | not measured | Adds a background step to `guest-init` |
| Snapshot and restore | not measured | A restore can replay stale share state over newer host files |

## SSH round trips are the largest open cut

The launcher opens at least three SSH connections in sequence to check readiness,
send the environment file and start the session. The 2026-10-25 measurements include
user, group and swap setup in `guest-init`'s 1.0 s on every boot. They give no separate
times for the launcher, virtiofsd, QEMU startup or firmware before Linux starts.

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

- One service handles forwarding because only the latest connection to bind a guest
  path stays reachable. It connects from `127.0.0.2` so the idle check excludes it.
  systemd restarts it if it exits while the VM runs and stops it with the VM.
- `forward_box` tries `systemctl start` before `systemd-run`: a unit that waits
  for its restart is still loaded, and `systemd-run` refuses its name. When a
  launch reports "already loaded", the cause is in the unit's journal.
- `-A` takes over a host agent only when it answers: `ssh-add -l` exits 1 for a
  live agent without keys and 2 for one it cannot reach.
- Only `ssh -A` marks requests as remote so the host agent refuses to load a provider
  library. Unlike `-R`, `-A` needs a session. The service links `~/.ssh/agent.sock`
  to the socket sshd creates and runs `sleep` to keep the session open.
- No connection to a box reads your SSH config (`-F none`): an `IdentityAgent`
  there would give the box an agent without `-A`, and a `ControlPersist` master
  would keep an idle box up.
- `ssh-agent` in the box's state dir is a link that a `-A` launch points at its
  `SSH_AUTH_SOCK`. Boot deletes it, so without `-A` the guest gets no agent.
- The gpg-agent extra socket allows signing and decryption but refuses secret-key export.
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
