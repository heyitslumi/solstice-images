# solstice-images

Solstice-branded Incus cloud images, built with
[distrobuilder](https://github.com/lxc/distrobuilder).

The definitions in `images/` are derived from the official Incus
definitions in [lxc/lxc-ci](https://github.com/lxc/lxc-ci/tree/main/images)
(`debian.yaml`, `ubuntu.yaml`, `almalinux.yaml`, `rockylinux.yaml`,
`alpine.yaml`, `fedora.yaml`, `archlinux.yaml`, `centos.yaml`), with
Solstice branding added on top:

- `/etc/motd` + `/etc/issue.net` — "Welcome to Solstice ..."
- `/etc/cloud/cloud.cfg.d/99-solstice.cfg` — Solstice cloud-init defaults
  (`preserve_hostname: false`, `ssh_pwauth: true`)

Everything else (packages, cloud-init templates, growpart, incus-agent,
network config) comes straight from upstream.

Only the `cloud` variant is kept — upstream `default`/`desktop`
variant blocks were stripped from the definitions, since Solstice
only builds cloud-init images.

## Images

| File | Releases | Alias pattern (planned) |
| --- | --- | --- |
| `images/debian.yaml` | Debian 11 (Bullseye), 12 (Bookworm), 13 (Trixie) | `solstice/debian/<11\|12\|13>/cloud` |
| `images/ubuntu.yaml` | Ubuntu 20.04 (Focal), 22.04 (Jammy), 24.04 (Noble), 26.04 (Resolute) | `solstice/ubuntu/<20.04\|22.04\|24.04\|26.04>/cloud` |
| `images/almalinux.yaml` | AlmaLinux 8, 9, 10 | `solstice/almalinux/<8\|9\|10>/cloud` |
| `images/rockylinux.yaml` | Rocky Linux 8, 9, 10 | `solstice/rockylinux/<8\|9\|10>/cloud` |
| `images/alpine.yaml` | Alpine Linux 3.22, 3.23, 3.24, 3.25, edge | `solstice/alpine/<3.22\|3.23\|3.24\|3.25\|edge>/cloud` |
| `images/fedora.yaml` | Fedora 44, 45 | `solstice/fedora/<44\|45>/cloud` |
| `images/archlinux.yaml` | Arch Linux (`current`) | `solstice/archlinux/current/cloud` |
| `images/centos.yaml` | CentOS Stream 9, 10 | `solstice/centos/<9-Stream\|10-Stream>/cloud` |

All releases are built from the same definition per distro —
the release is a build-time option (`-o image.release=...`), so
there is one yaml per distro, not per release.

> Note: Debian Bullseye and Ubuntu Focal support was restored from
> older upstream revisions (lxc-ci dropped bullseye on 2026-09-06
> and focal on 2025-06-28). If an old release stops building
> upstream, check the bullseye/focal-specific blocks in the yamls
> first.
>
> Upstream `archlinux` cloud images are `amd64`-only. Upstream
> `almalinux`/`rockylinux`/`centos` `aaarch64` typos were fixed to
> `aarch64`; `centos.yaml` still only gates `grub2-efi-aarch64` on
> releases `7`/`8-Stream` upstream.

## Architectures

Only **amd64** and **arm64** are built. Other upstream architectures
(armhf, riscv64, ppc64le, s390x, ...) are intentionally skipped — no
nodes need them. `scripts/build.sh` rejects any other architecture.

## Build

Requirements: `distrobuilder` (>= 3.0), `qemu-img`, `debootstrap`,
`btrfs-progs`, `rsync`, `tar`, `xz` (or run distrobuilder in a
privileged container).

```sh
# VM (cloud) image — amd64 or arm64 only
sudo distrobuilder build-incus images/debian.yaml --vm -o image.release=trixie -o image.architecture=amd64
sudo distrobuilder build-incus images/debian.yaml --vm -o image.release=trixie -o image.architecture=arm64

# Container image
sudo distrobuilder build-incus images/debian.yaml -o image.release=trixie -o image.architecture=amd64
```

This produces `incus.tar.xz` + `rootfs.qcow2` (VM) / `rootfs.squashfs`
(container) in the current directory.

Or use the wrapper:

```sh
./scripts/build.sh debian bullseye amd64        # Debian 11
./scripts/build.sh debian bookworm arm64        # Debian 12, arm64
./scripts/build.sh debian trixie amd64          # Debian 13
./scripts/build.sh ubuntu focal amd64           # Ubuntu 20.04
./scripts/build.sh ubuntu jammy arm64           # Ubuntu 22.04, arm64
./scripts/build.sh ubuntu noble amd64           # Ubuntu 24.04
./scripts/build.sh ubuntu resolute amd64        # Ubuntu 26.04
./scripts/build.sh almalinux 9 amd64            # AlmaLinux 9
./scripts/build.sh rockylinux 9 amd64           # Rocky Linux 9
./scripts/build.sh alpine 3.22 amd64            # Alpine Linux 3.22
./scripts/build.sh fedora 44 amd64              # Fedora 44
./scripts/build.sh archlinux current amd64      # Arch Linux (amd64 only upstream)
./scripts/build.sh centos 9-Stream amd64        # CentOS Stream 9
./scripts/build.sh ubuntu noble amd64 --container
```

## Publish (simplestreams)

Scheduled (`0 3 * * 0`), `v*` tag, and `workflow_dispatch` runs with
`publish_release=true` upload image artifacts to a GitHub Release and
publish a static simplestreams v1 index (`streams/v1/index.json` +
`streams/v1/images.json`) to GitHub Pages via
`scripts/gen-simplestreams.py`. By default it emits relative artifact
paths (`releases/download/<tag>/<asset>`); pass `--base-url` if you
want full URLs instead.

Because Incus's simplestreams client joins `item.path` onto the remote
URL via `url.JoinPath`, deploy the Cloudflare Worker in `worker/` and
point Incus at the Worker URL:

- `/streams/v1/*` proxies from `https://heyitslumi.github.io/solstice-images/streams/v1/*`
- `/releases/download/<tag>/<asset>` returns `302` to `https://github.com/heyitslumi/solstice-images/releases/download/<tag>/<asset>`

```sh
cd worker && wrangler deploy

incus remote add solstice https://<worker-host>/ --protocol=simplestreams --public
incus launch solstice:solstice/debian/13/cloud my-vm --vm
```

For a local standalone tree, `scripts/publish.sh` wraps
`incus-simplestreams`:

```sh
# pack a built image into a local stream dir
./scripts/publish.sh ./incus.tar.xz ./rootfs.qcow2 solstice/debian/13/cloud
```

See `scripts/publish.sh` for the exact commands.

## Using with the Solstice panel

The [solstice panel](https://github.com/heyitslumi/solstice) lists cloud
images in the admin template form (image alias dropdown). Templates
pointing at `solstice/...` aliases are provisioned from the Solstice
image remote instead of `images.linuxcontainers.org`.

> Status: definitions + build/publish scripts only. The image server
> and panel wiring are not deployed yet — templates currently use
> upstream `images.linuxcontainers.org` aliases. Re-add the
> `solstice/` server selection in the panel API when hosting lands.

## Upstream

- Image definitions: https://github.com/lxc/lxc-ci/tree/main/images
- Builder: https://github.com/lxc/distrobuilder
- Official image server: https://images.linuxcontainers.org
- CI reference: https://jenkins.linuxcontainers.org/view/Images/

When upstream definitions change, re-sync `images/*.yaml` from
lxc-ci and re-apply the Solstice `files:` block at the top of the
`files:` list.
