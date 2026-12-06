"""Compare portable logical observations, never infer target or timing equivalence."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from .provider import VARIANTS
from .verification_package import verify

MAX_BYTES = 1024 * 1024
COMMIT = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
EVENT = re.compile(r"ZARC-QEMU ([01]) ([0-2]) ([01]) ([0-9]{1,3})")
STACK = re.compile(r"ZARC-QEMU STACK (?:UNUSED [0-9]+|UNAVAILABLE -?[0-9]+)")


def read_bounded(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError("invalid input file")
    with path.open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("input exceeds size limit")
    return raw


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def qemu_observations(raw: bytes) -> dict:
    if len(raw) > MAX_BYTES:
        raise ValueError("oversized QEMU capture")
    rows = []
    done = False
    stack = None
    for line in raw.decode("utf-8", errors="strict").splitlines():
        line = line.strip()
        if not line.startswith("ZARC-QEMU"):
            continue
        if done:
            raise ValueError("unexpected marker after completion")
        if line == "ZARC-QEMU DONE":
            done = True
            continue
        if STACK.fullmatch(line):
            if stack is not None or len(rows) != 6:
                raise ValueError("invalid stack marker ordering")
            stack = line
            continue
        match = EVENT.fullmatch(line)
        if not match or stack is not None:
            raise ValueError("invalid QEMU fixture marker")
        variant, sequence, button, duty = map(int, match.groups())
        if duty > 100:
            raise ValueError("QEMU duty outside bounds")
        rows.append((variant, sequence, bool(button), duty))
    expected = [(v, i, bool(b), d if b else 0)
                for v, d in enumerate(VARIANTS.values())
                for i, b in enumerate((0, 1, 0))]
    if not done or stack is None or rows != expected:
        raise ValueError("incomplete or incorrect QEMU logical scenario")
    return {
        variant: [{"sequence": i, "button": button, "duty": duty}
                  for v, i, button, duty in rows if v == n]
        for n, variant in enumerate(VARIANTS)
    }


def compare_logical(renode: dict, qemu: dict) -> dict:
    if set(renode) != set(VARIANTS) or set(qemu) != set(VARIANTS):
        raise ValueError("variant inventory mismatch")
    comparisons = {}
    for variant in VARIANTS:
        for run in ("first", "second"):
            events = renode[variant][run]["nodes"]["body"]["events"]
            logical = [{key: row[key] for key in ("sequence", "button", "duty")}
                       for row in events]
            if logical != qemu[variant]:
                raise ValueError(f"{variant}/{run}: cross-provider logical mismatch")
        comparisons[variant] = {"logical_state": "MATCH", "observations": len(qemu[variant]),
                                "renode_runs_compared": 2}
    return comparisons


def make_report(bundle: Path, expected_digest: str, uart: Path, record: Path,
                expected_record_digest: str) -> dict:
    if not DIGEST.fullmatch(expected_record_digest):
        raise ValueError("invalid expected record digest")
    record_bytes = read_bounded(record)
    if digest(record_bytes) != expected_record_digest:
        raise ValueError("QEMU provenance digest mismatch")
    metadata = json.loads(record_bytes)
    if (set(metadata) != {"schema", "source_commit", "uart_sha256", "elf_sha256"}
        or metadata["schema"] != "zarc.qemu-logical-capture/1"
        or not COMMIT.fullmatch(metadata["source_commit"])
        or not DIGEST.fullmatch(metadata["uart_sha256"])
        or not DIGEST.fullmatch(metadata["elf_sha256"])):
        raise ValueError("invalid QEMU provenance")
    raw = read_bounded(uart)
    if digest(raw) != metadata["uart_sha256"]:
        raise ValueError("QEMU capture digest mismatch")
    verify(bundle, expected_digest)
    manifest_bytes = read_bounded(bundle / "manifest.json")
    if digest(manifest_bytes) != expected_digest:
        raise ValueError("Renode manifest changed")
    manifest = json.loads(manifest_bytes)
    if any(manifest["provenance"][v]["source_commit"] != metadata["source_commit"]
           for v in VARIANTS):
        raise ValueError("provider source revisions differ")
    return {
        "schema": "zarc.cross-provider-logical-comparison/1",
        "source_commit": metadata["source_commit"],
        "renode_manifest_sha256": expected_digest,
        "qemu_record_sha256": expected_record_digest,
        "qemu_uart_sha256": metadata["uart_sha256"],
        "qemu_declared_elf_sha256": metadata["elf_sha256"],
        "environment": "SIL",
        "comparisons": compare_logical(manifest["provider_observations"], qemu_observations(raw)),
        "target_equivalence": "NOT ASSERTED",
        "synchronized_data_exchange": "NOT ASSERTED",
        "exact_timing": "NOT ASSERTED",
        "acceptance": "NOT RUN",
        "limitations": [
            "shared logical fixture only; QEMU and Renode use different target models",
            "QEMU ELF digest is declared by producer; ELF bytes not verified here",
            "trusted external digests and independent review remain necessary",
            "no physical, network timing, or safety equivalence"
        ]
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--expected-digest", required=True)
    parser.add_argument("--qemu-uart", type=Path, required=True)
    parser.add_argument("--qemu-record", type=Path, required=True)
    parser.add_argument("--expected-record-digest", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = make_report(args.bundle, args.expected_digest, args.qemu_uart,
                         args.qemu_record, args.expected_record_digest)
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(result, target, indent=2, sort_keys=True)
        target.write("\n")


if __name__ == "__main__":
    main()
