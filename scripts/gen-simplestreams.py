#!/usr/bin/env python3
"""Generate Incus simplestreams v1 index from a GitHub Release JSON and checksum files.

Usage:
  python3 scripts/gen-simplestreams.py \
    --release-json release.json \
    --sums-dir sums \
    --out-dir pages/streams/v1 \
    [--base-url https://github.com/heyitslumi/solstice-images]
"""
import argparse
from datetime import datetime, timezone
from email.utils import format_datetime
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

ASSET_RE = re.compile(
    r"^(?P<distro>[^-]+)-(?P<release>.+)-(?P<arch>amd64|arm64)-(?P<mode>vm|container)"
    r"-(?P<kind>incus\.tar\.xz|rootfs\.qcow2|rootfs\.squashfs|root\.tar\.xz|rootfs\.tar\.xz)$"
)

OS_TITLES = {
    "almalinux": "AlmaLinux",
    "alpine": "Alpine",
    "archlinux": "Archlinux",
    "centos": "CentOS",
    "debian": "Debian",
    "fedora": "Fedora",
    "rockylinux": "RockyLinux",
    "ubuntu": "Ubuntu",
}

RELEASE_ALIASES = {
    ("debian", "bullseye"): "11",
    ("debian", "bookworm"): "12",
    ("debian", "trixie"): "13",
    ("ubuntu", "focal"): "20.04",
    ("ubuntu", "jammy"): "22.04",
    ("ubuntu", "noble"): "24.04",
    ("ubuntu", "resolute"): "26.04",
}

ROOTFS_TYPES = {
    "rootfs.qcow2": ("disk-kvm.img", "combined_disk-kvm-img_sha256"),
    "rootfs.squashfs": ("squashfs", "combined_squashfs_sha256"),
    "root.tar.xz": ("root.tar.xz", "combined_rootxz_sha256"),
    "rootfs.tar.xz": ("root.tar.xz", "combined_rootxz_sha256"),
}

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def parse_timestamp(release: dict) -> datetime:
    raw = release.get("publishedAt") or release.get("createdAt")
    if not raw:
        return datetime.now(timezone.utc)
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)


def load_checksums(sums_dir: Path, prefix: str) -> tuple[dict[str, str], str]:
    file_hashes: dict[str, str] = {}
    sha_file = sums_dir / f"{prefix}.sha256"
    if sha_file.is_file():
        for line in sha_file.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and HEX64_RE.match(parts[0].lower()):
                name = parts[1].lstrip("*").removeprefix("./")
                file_hashes[name] = parts[0].lower()

    combined = ""
    combined_file = sums_dir / f"{prefix}.combined.sha256"
    if combined_file.is_file():
        token = combined_file.read_text(encoding="utf-8").strip().split()
        if token and HEX64_RE.match(token[0].lower()):
            combined = token[0].lower()

    return file_hashes, combined


def asset_path(tag: str, name: str, base_url: str) -> str:
    rel = f"releases/download/{quote(tag, safe='.-_~+')}/{quote(name, safe='.-_~+')}"
    if base_url:
        return f"{base_url.rstrip('/')}/{rel}"
    return rel


def generate(release: dict, sums_dir: Path, base_url: str = "") -> tuple[dict, dict]:
    tag = (release.get("tagName") or "").strip()
    if not tag:
        raise ValueError("release JSON is missing tagName")
    ts = parse_timestamp(release)
    base_version = ts.strftime("%Y%m%d_%H:%M")

    # Group image assets by (distro, release, arch, mode).
    groups: dict[tuple[str, str, str, str], dict[str, dict]] = {}
    for asset in release.get("assets", []):
        name = asset.get("name", "")
        match = ASSET_RE.match(name)
        if not match:
            continue
        key = (
            match.group("distro"),
            match.group("release"),
            match.group("arch"),
            match.group("mode"),
        )
        groups.setdefault(key, {})[match.group("kind")] = asset

    products: dict[str, dict] = {}
    for (distro, rel, arch, mode), items_by_kind in sorted(groups.items()):
        meta_asset = items_by_kind.get("incus.tar.xz")
        root_kind = next((k for k in ROOTFS_TYPES if k in items_by_kind), None)
        if not meta_asset or not root_kind:
            print(f"warning: skipping incomplete image {distro}-{rel}-{arch}-{mode}", file=sys.stderr)
            continue

        root_asset = items_by_kind[root_kind]
        prefix = f"{distro}-{rel}-{arch}-{mode}"
        file_hashes, combined = load_checksums(sums_dir, prefix)

        meta_sha = file_hashes.get(meta_asset["name"], "")
        root_sha = file_hashes.get(root_asset["name"], "")
        if not meta_sha or not root_sha:
            print(f"warning: skipping {prefix}: missing sha256 in {prefix}.sha256", file=sys.stderr)
            continue
        if not combined:
            print(f"warning: skipping {prefix}: missing combined sha256 in {prefix}.combined.sha256", file=sys.stderr)
            continue

        ftype, combined_field = ROOTFS_TYPES[root_kind]
        product_key = f"{distro}:{rel}:{arch}:cloud"
        alias_ver = RELEASE_ALIASES.get((distro, rel), rel)
        alias = f"solstice/{distro}/{alias_ver}/cloud"
        version_key = base_version if mode == "vm" else f"{base_version}-container"

        product = products.setdefault(
            product_key,
            {
                "aliases": alias,
                "arch": arch,
                "os": OS_TITLES.get(distro, distro.capitalize()),
                "release": rel,
                "release_title": rel,
                "variant": "cloud",
                "versions": {},
            },
        )

        # Incus computes fingerprint as sha256(incus.tar.xz || rootfs) and looks up combined_*_sha256.
        meta_item = {
            "ftype": "incus.tar.xz",
            "sha256": meta_sha,
            "size": int(meta_asset["size"]),
            "path": asset_path(tag, meta_asset["name"], base_url),
            combined_field: combined,
        }
        if ftype == "root.tar.xz":
            meta_item["combined_sha256"] = combined

        product["versions"][version_key] = {
            "items": {
                "incus.tar.xz": meta_item,
                ftype: {
                    "ftype": ftype,
                    "sha256": root_sha,
                    "size": int(root_asset["size"]),
                    "path": asset_path(tag, root_asset["name"], base_url),
                },
            }
        }

    index = {
        "format": "index:1.0",
        "index": {
            "images": {
                "datatype": "image-downloads",
                "path": "streams/v1/images.json",
                "format": "products:1.0",
                "products": sorted(products.keys()),
            }
        },
    }
    images = {
        "content_id": "images",
        "datatype": "image-downloads",
        "format": "products:1.0",
        "updated": format_datetime(ts),
        "products": products,
    }
    return index, images


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-json", required=True, type=Path)
    parser.add_argument("--sums-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument(
        "--base-url",
        default="",
        help="Optional origin/repo prefix to emit full URLs instead of relative releases/download/<tag>/<asset> paths",
    )
    args = parser.parse_args()

    release = json.loads(args.release_json.read_text(encoding="utf-8"))
    try:
        index, images = generate(release, args.sums_dir, base_url=args.base_url)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not images["products"]:
        print("error: no complete images found to publish", file=sys.stderr)
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    (args.out_dir / "images.json").write_text(json.dumps(images, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(images['products'])} product(s) to {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
