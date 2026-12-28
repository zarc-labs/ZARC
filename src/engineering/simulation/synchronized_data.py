"""Verify the bounded native synchronized data experiment's recorded observations."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from pathlib import Path
import re

from engineering.local_exchange.serialization import sha256_bytes, sha256_file, sha256_object, write_json
from ._utilities import require

STEP_NS = 50_000_000
GRANTS = 10
MAX_CAPTURE = 2 * 1024 * 1024


def verify_grant_trace(trace):
    """Check all twelve common one-millisecond SIL Kit fixture grants."""
    require(isinstance(trace, str) and len(trace) <= MAX_CAPTURE, "invalid grant trace")
    rows = [line for line in trace.splitlines() if line.startswith("ZARC-TIME")]
    expected = [f"ZARC-TIME {i} {i} {i}" for i in range(12)]
    expected.append("ZARC-TIME COORDINATED GRANTS PASS")
    require(rows == expected, "SIL Kit coordinated grant trace mismatch")
    return {"grant_count": 12, "step_ns": 1000000, "logical_grants": "PASS",
            "physical_timing": "NOT RUN", "acceptance": "NOT RUN"}


def verify_capture(trace, uart):
    """Check exact grant and payload observations, not just a success marker."""
    require(isinstance(trace, str) and isinstance(uart, str), "text captures required")
    lines = [line.strip() for line in trace.splitlines() if line.startswith("ZARC-DATA")]
    require(len(lines) == GRANTS + 3 and lines[-1] == "ZARC-DATA EXCHANGE PASS",
            "incomplete or unexpected data campaign inventory")
    for index, line in enumerate(lines[:GRANTS]):
        fields = line.split()
        expected = ["ZARC-DATA", "GRANT", str(index), str(index * STEP_NS),
                    str((index+1)*STEP_NS), str(index * STEP_NS)]
        require(fields == expected, "non-contiguous or inconsistent coordinated grant")
    request, response = lines[GRANTS].split(), lines[GRANTS+1].split()
    require(len(request) == 7 and request[:2] == ["ZARC-DATA", "REQUEST"]
            and request[-2:] == ["321", "12345678"], "native request identity mismatch")
    require(len(response) == 6 and response[:2] == ["ZARC-DATA", "RESPONSE"]
            and response[-2:] == ["322", "34567800"], "native response identity mismatch")
    times = request[2:5] + response[2:4]
    require(all(re.fullmatch(r"[0-9]{1,10}", time) for time in times), "invalid observation timestamp")
    native, sent, peer, response_sent, delivered = map(int, times)
    require(0 <= sent <= (GRANTS-3)*STEP_NS and sent % STEP_NS == 0
            and sent <= native <= sent+STEP_NS
            and peer == sent+STEP_NS and response_sent == peer and delivered == peer+STEP_NS,
            "request or response crosses an invalid grant boundary")
    markers = uart.splitlines()
    require(markers.count("ZARC-SILKIT ECHO MATCHED") == 1
            and not any("ZARC-SILKIT FAIL" in line for line in markers),
            "native ECU did not verify exactly one response")
    return {"grant_count": GRANTS, "step_ns": STEP_NS, "native_request_ns": native,
            "publication_grant_ns": sent, "peer_grant_ns": peer,
            "response_publication_grant_ns": response_sent, "delivery_grant_ns": delivered,
            "request_id_hex": request[-2], "request_payload_hex": request[-1],
            "response_id_hex": response[-2], "response_payload_hex": response[-1],
            "native_uart_marker": "ZARC-SILKIT ECHO MATCHED", "development_checks": "PASS"}


def bounded_read(path):
    path = Path(path)
    require(not path.is_symlink() and path.is_file(), "invalid capture path")
    with path.open("rb") as source:
        raw = source.read(MAX_CAPTURE+1)
    require(len(raw) <= MAX_CAPTURE, "oversized capture")
    return raw


def verify_files(trace, uart, elf, source_commit):
    require(isinstance(source_commit, str) and re.fullmatch(r"[a-f0-9]{40}", source_commit),
            "invalid source identity")
    trace_raw, uart_raw = bounded_read(trace), bounded_read(uart)
    elf = Path(elf)
    require(not elf.is_symlink() and elf.is_file(), "invalid ELF path")
    with elf.open("rb") as handle:
        require(handle.read(4) == b"\x7fELF", "firmware is not an ELF file")
    findings = verify_capture(trace_raw.decode("utf-8"), uart_raw.decode("utf-8"))
    record = {"schema": "zarc.synchronized-data-development/1", "source_commit": source_commit,
              "trace_sha256": sha256_bytes(trace_raw), "uart_sha256": sha256_bytes(uart_raw),
              "elf_sha256": sha256_file(elf), "scope": "BOUNDED_CLASSIC_CAN_PAYLOAD_OVER_SILKIT_DATA_TOPICS",
              "findings": findings, "source_authentication": "NOT VERIFIED",
              "physical_timing": "NOT RUN", "acceptance": "NOT RUN", "conformance": "C0"}
    return {"record": record, "record_sha256": sha256_object(record)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("trace", "uart", "elf", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.resolve() in {args.trace.resolve(), args.uart.resolve(), args.elf.resolve()}:
            raise ValueError("output must be a new record")
        write_json(args.output, verify_files(args.trace, args.uart, args.elf, args.source_commit))
    except (OSError, ValueError, UnicodeError) as exc:
        parser.exit(2, f"synchronized data evidence refused: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
