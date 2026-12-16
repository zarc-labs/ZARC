"""Verify repeatability of retained Renode/SIL Kit grant-barrier captures."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from .synchronized_data import verify_capture, STEP_NS, GRANTS


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(value, length):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{%d}" % length, value)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate manifest key")
        result[key] = value
    return result


def read(path, limit):
    require(path.is_file() and not path.is_symlink(), "invalid test evidence file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    require(0 < len(raw) <= limit, "evidence size outside limit")
    return raw


def directory(path):
    require(path.is_dir() and not path.is_symlink(), "invalid evidence directory")


def verify(root, expected_commit, expected_digest):
    """Verify content, not whether the claimed distinct native executions occurred."""
    require(identity(expected_commit, 40) and identity(expected_digest, 64), "invalid external identity")
    root = Path(root)
    directory(root)
    raw = read(root / "manifest.json", 64 * 1024)
    require(digest(raw) == expected_digest, "manifest digest mismatch")
    manifest = json.loads(raw, object_pairs_hook=unique)
    require(type(manifest) is dict and set(manifest) == {"schema", "source_commit", "toolchain_sha256", "runs"}
            and manifest["schema"] == "zarc.synchronized-replay-campaign/1"
            and manifest["source_commit"] == expected_commit
            and identity(manifest["toolchain_sha256"], 64), "invalid campaign identity")
    runs = manifest["runs"]
    require(type(runs) is list and 2 <= len(runs) <= 16, "require two to sixteen run records")
    results = []
    seen = set()
    firmware = None
    reference = None
    for run in runs:
        require(type(run) is dict and set(run) == {"id", "trace_sha256", "uart_sha256", "elf_sha256"},
                "invalid run record")
        name = run["id"]
        require(type(name) is str and re.fullmatch(r"run-[a-z0-9-]{1,32}", name) and name not in seen,
                "invalid or duplicate run identity")
        seen.add(name)
        folder = root / name
        directory(folder)
        require(set(p.name for p in folder.iterdir()) == {"trace.txt", "uart.txt", "firmware.elf"},
                "unexpected run artifact inventory")
        blobs = {}
        for field, filename, limit in (("trace_sha256", "trace.txt", 2 * 1024**2),
                                       ("uart_sha256", "uart.txt", 2 * 1024**2),
                                       ("elf_sha256", "firmware.elf", 32 * 1024**2)):
            require(identity(run[field], 64), "invalid artifact identity")
            value = read(folder / filename, limit)
            require(digest(value) == run[field], "run artifact digest mismatch")
            blobs[field] = value
        elf = blobs.pop("elf_sha256")
        require(len(elf) >= 52 and elf[:7] == b"\x7fELF\x01\x01\x01"
                and struct.unpack_from("<HHI", elf, 16) == (2, 40, 1)
                and struct.unpack_from("<H", elf, 40)[0] == 52, "expected ARM ELF32 executable header")
        if firmware is None:
            firmware = run["elf_sha256"]
        require(firmware == run["elf_sha256"], "firmware differs between runs")
        findings = verify_capture(blobs["trace_sha256"].decode("utf-8"), blobs["uart_sha256"].decode("utf-8"))
        logical = {key: value for key, value in findings.items() if key != "native_request_ns"}
        if reference is None:
            reference = logical
        require(logical == reference, "logical grant or payload replay mismatch")
        results.append({"id": name, "trace_sha256": run["trace_sha256"], "uart_sha256": run["uart_sha256"],
                        "native_request_ns": findings["native_request_ns"]})
    require(set(p.name for p in root.iterdir()) == {"manifest.json", *seen}, "unexpected campaign inventory")
    results.sort(key=lambda result: result["id"])
    stamps = [result["native_request_ns"] for result in results]
    return {"schema": "zarc.synchronized-replay-result/1", "source_commit": expected_commit,
            "manifest_sha256": expected_digest, "declared_toolchain_sha256": manifest["toolchain_sha256"],
            "elf_sha256": firmware, "runs": results, "logical_replay": "MATCH",
            "native_request_timestamp_span_ns": max(stamps) - min(stamps),
            "exact_observed_request_timestamp": "MATCH" if len(set(stamps)) == 1 else "DIFFERENT",
            "timeline": {"clock": "RECORDED_VIRTUAL_GRANT_NS", "quality": "RECORDED_CAPTURE",
                         "grants": [{"index": i, "start_ns": i * STEP_NS, "end_ns": (i + 1) * STEP_NS}
                                    for i in range(GRANTS)], "exchange": reference},
            "reverse_authority": False, "execution_authenticity": "NOT ASSERTED",
            "distinct_execution_authenticity": "NOT ASSERTED", "physical_timing": "NOT ASSERTED",
            "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--expected-manifest-digest", required=True)
    args = parser.parse_args()
    try:
        result = verify(args.root, args.expected_commit, args.expected_manifest_digest)
    except (ValueError, OSError, RecursionError) as exc:
        parser.exit(1, f"campaign refused: {exc}\n")
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
