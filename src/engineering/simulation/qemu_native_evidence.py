"""Verify retained QEMU provider evidence, without asserting execution authenticity."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

BOARDS = {"qemu_cortex_m3": ("qemu-arm-native", 40),
          "qemu_riscv32": ("qemu-riscv32-native", 243)}
FIELDS = {"schema", "provider", "source_commit", "zephyr_commit", "sdk_version",
          "qemu_version", "qemu_sha256", "board", "elf_sha256", "uart_sha256",
          "observations", "native_result", "acceptance", "limitations"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hex_value(value, length):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{%d}" % length, value)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def regular(path):
    require(path.is_file() and not path.is_symlink(), "missing or nonregular artifact")


def file_identity(path, limit, header_size=0):
    regular(path)
    digest = hashlib.sha256()
    count = 0
    with path.open("rb") as stream:
        header = stream.read(header_size)
        digest.update(header)
        count += len(header)
        while chunk := stream.read(1024 * 1024):
            count += len(chunk)
            require(count <= limit, "artifact exceeds limit")
            digest.update(chunk)
    require(0 < count <= limit, "invalid artifact size")
    return digest.hexdigest(), header


def verify(root, expected_commit, expected_record_digest, binary=None):
    from .cross_provider import qemu_observations, read_bounded
    from .qemu_provider import ZEPHYR_COMMIT

    require(hex_value(expected_commit, 40) and hex_value(expected_record_digest, 64),
            "invalid external identity")
    root = Path(root)
    for folder in (root, root / "build", root / "build/zephyr"):
        require(folder.is_dir() and not folder.is_symlink(), "invalid evidence directory")
    raw = read_bounded(root / "qemu-provider.json")
    require(hashlib.sha256(raw).hexdigest() == expected_record_digest, "record digest mismatch")
    record = json.loads(raw, object_pairs_hook=unique_object)
    require(type(record) is dict and set(record) == FIELDS, "invalid record fields")
    require(record["schema"] == "zarc.qemu-native-provider/1" and
            record["source_commit"] == expected_commit and record["zephyr_commit"] == ZEPHYR_COMMIT and
            record["sdk_version"] == "0.17.2" and record["native_result"] == "PASS" and
            record["acceptance"] == "NOT RUN", "invalid record identity or status")
    board = record["board"]
    require(type(board) is str and board in BOARDS and record["provider"] == BOARDS[board][0],
            "invalid provider/board pair")
    require(all(hex_value(record[k], 64) for k in ("elf_sha256", "uart_sha256", "qemu_sha256")),
            "invalid artifact digest")
    require(type(record["qemu_version"]) is str and 0 < len(record["qemu_version"]) <= 8192 and
            type(record["limitations"]) is list and bool(record["limitations"]) and
            all(type(x) is str and x for x in record["limitations"]), "invalid tool metadata")
    elf_hash, header = file_identity(root / "build/zephyr/zephyr.elf", 128 * 1024**2, 52)
    require(elf_hash == record["elf_sha256"], "ELF digest mismatch")
    require(len(header) == 52 and header[:7] == b"\x7fELF\x01\x01\x01" and
            struct.unpack_from("<HHI", header, 16) == (2, BOARDS[board][1], 1) and
            struct.unpack_from("<H", header, 40)[0] == 52, "ELF target/header mismatch")
    uart = read_bounded(root / "uart.txt")
    require(hashlib.sha256(uart).hexdigest() == record["uart_sha256"], "UART digest mismatch")
    observations = qemu_observations(uart)
    # JSON encoding distinguishes booleans from integers, unlike Python equality.
    require(json.dumps(observations, sort_keys=True) == json.dumps(record["observations"], sort_keys=True),
            "declared observations differ from capture")
    if binary is not None:
        binary_hash, _ = file_identity(Path(binary), 512 * 1024**2)
        require(binary_hash == record["qemu_sha256"], "QEMU executable digest mismatch")
    return {"schema": "zarc.qemu-native-evidence-verification/1", "source_commit": expected_commit,
            "record_sha256": expected_record_digest, "board": board, "elf_sha256": elf_hash,
            "uart_sha256": record["uart_sha256"], "observations": observations,
            "artifact_consistency": "PASS", "binary_digest": "MATCH" if binary is not None else "NOT CHECKED",
            "execution_authenticity": "NOT ASSERTED", "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--expected-record-digest", required=True)
    parser.add_argument("--binary", type=Path)
    args = parser.parse_args()
    try:
        result = verify(args.root, args.expected_commit, args.expected_record_digest, args.binary)
    except (ValueError, OSError, RecursionError) as exc:
        parser.exit(1, f"evidence refused: {exc}\n")
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
