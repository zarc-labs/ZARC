"""Inspect the provisioned P01 vehicle fixture build inventory."""
# SPDX-License-Identifier: Apache-2.0
from .lockstep_native_campaign import hash_file, require
from .synchronized_campaign import digest, read

ROLES = ("front", "rear", "body", "power")


def build_inventory():
    """Exact fixture build inventory, including required role variants."""
    return {
        "p01-network-evidence": {f"build/p01-network/{role}/zephyr/zephyr.{ext}"
                                 for role in (*ROLES, "front-variant", "front-supply", "front-position")
                                 for ext in ("elf", "bin", "hex")},
        "p01-hpc-evidence": {"build/p01-hpc/overlay/p01-hpc",
                             "build/p01-hpc/buildroot/images/Image",
                             "build/p01-hpc/buildroot/images/rootfs.ext4"},
    }


def verify_build_inventory(source, commit, *, include_hpc=True):
    """Check provisioned build bytes; no compiler or simulator execution."""
    identities = {}
    for folder, expected in build_inventory().items():
        if not include_hpc and folder == "p01-hpc-evidence":
            continue
        directory = source / "build" / folder
        identity = directory / "source-commit.txt"
        manifest = directory / "images.sha256"
        require(identity.is_file() and identity.stat().st_size <= 128
                and identity.read_text().strip() == commit, "build source identity mismatch")
        require(manifest.is_file() and 0 < manifest.stat().st_size <= 65536,
                "missing build manifest")
        raw = read(manifest, 65536)
        seen = set()
        for line in raw.decode("utf-8").splitlines():
            parts = line.split(maxsplit=1)
            require(len(parts) == 2, "invalid image manifest row")
            sha, relative = parts[0], parts[1].lstrip("*")
            require(relative in expected and relative not in seen, "unexpected image identity")
            require(hash_file(source / relative) == sha, "native image digest mismatch")
            identities[relative] = sha
            seen.add(relative)
        require(seen == expected, "incomplete native image inventory")
        require(read(manifest, 65536) == raw, "build manifest changed during inspection")
        identities[str(manifest.relative_to(source))] = digest(raw)
    return identities
