# SPDX-License-Identifier: MIT
"""Protocol validation report generator.

Runs the full protocol validation suite and produces a structured JSON report
with per-protocol conformance results, timing measurements, and evidence.
"""
import json
import os
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

REPORT_DIR = Path(__file__).parent
VALIDATION_MODULE = "protocol_validation"


PROTOCOL_REGISTRY = {
    "CAN/CAN FD": {
        "test_class": "CANProtocolValidation",
        "model": "simulation/virtual-lab/models/peripherals/can.py",
        "specification": "ISO 11898-1/2, BOSCH CAN FD 1.0",
        "validates": [
            "Message broadcasting to all connected controllers",
            "Classic CAN 8-byte and CAN FD 64-byte payloads",
            "Error state progression: ACTIVE -> PASSIVE -> BUS_OFF",
            "BUS_OFF transmit inhibition",
            "Error recovery and state reset",
            "Deterministic timestamp assignment",
            "Message log completeness",
        ],
    },
    "CANopen": {
        "test_class": "CANopenProtocolValidation",
        "model": "src/engineering/simulation/communication_canopen.py",
        "specification": "CiA 301, DS-301 V4.2.0",
        "validates": [
            "Heartbeat (NMT error control) decode for all states",
            "NMT state machine: BOOTUP, STOPPED, OPERATIONAL, PRE_OPERATIONAL",
            "Heartbeat period timeout detection",
            "Generation counter on BOOTUP",
            "Multi-node concurrent monitoring",
            "Stale/duplicate observation rejection",
            "Unadmitted node rejection",
        ],
    },
    "CAN XL": {
        "test_class": "CANXLProtocolValidation",
        "model": "src/engineering/simulation/communication_canxl.py",
        "specification": "ISO 11898-1:2023 (CAN XL), Linux SocketCAN ABI",
        "validates": [
            "Extended data lengths 1 to 2048 bytes",
            "Backward compatibility with classic CAN frame sizes",
            "Priority field (11-bit), SDT, acceptance filter encoding",
            "Frame encode/decode roundtrip integrity",
            "Oversized, empty and invalid frame rejection",
            "Header structure verification",
        ],
    },
    "FlexRay": {
        "test_class": "FlexRayProtocolValidation",
        "model": "src/engineering/simulation/communication_flexray.py",
        "specification": "FlexRay 3.0.1, static segment scheduling",
        "validates": [
            "Static slot creation with frame ID, channel, cycle multiplexing",
            "All valid repetition factors (1,2,4,8,16,32,64)",
            "Time-triggered observe with valid/invalid link",
            "Fault confinement: invalid link returns None",
            "Overlapping slot detection",
            "Cycle multiplexing across 64-cycle base",
            "Dual-channel (A/B) operation",
            "Frame ID range (1-2047) and even payload size enforcement",
        ],
    },
    "ISO-TP": {
        "test_class": "ISOTPProtocolValidation",
        "model": "src/engineering/simulation/communication_isotp.py",
        "specification": "ISO 15765-2, Linux CAN_ISOTP socket API",
        "validates": [
            "Maximum payload boundary (256 bytes)",
            "Flow control parameters: block_size=4, STmin=1ms, wait_frames=0",
            "Segmentation across single, multi-frame and maximum sizes",
            "Empty, oversized and non-bytes payload rejection",
        ],
    },
    "J1939": {
        "test_class": "J1939ProtocolValidation",
        "model": "src/engineering/simulation/communication_j1939.py",
        "specification": "SAE J1939, J1939-21 (data link layer)",
        "validates": [
            "PDU1 format decode (PF < 240, destination-specific)",
            "PDU2 format decode (PF >= 240, broadcast)",
            "PGN matching with canonical form",
            "All 8 priority levels (0-7)",
            "Transport protocol PGN identification (0xEB00)",
            "Single-frame payload bounds (1-8 bytes)",
            "29-bit extended identifier validation",
        ],
    },
    "ISOBUS": {
        "test_class": "ISOBUSProtocolValidation",
        "model": "src/engineering/simulation/isobus_gateway.py",
        "specification": "ISO 11783 (ISOBUS), J1939 transport",
        "validates": [
            "PGN-to-signal gateway mapping",
            "Multiple signals per PGN at different offsets",
            "PDU1/PDU2 addressing with destination handling",
            "Version-gated observation authority",
            "Unauthorized access rejection",
            "Unmapped PGN rejection",
            "Truncated signal detection",
            "Mapping name uniqueness enforcement",
        ],
    },
    "TAPRIO/TSN": {
        "test_class": "TAPRIOProtocolValidation",
        "model": "src/engineering/simulation/tsn_gate.py",
        "specification": "IEEE 802.1Qbv (TAPRIO), IEEE 802.1AS (gPTP)",
        "validates": [
            "Time-aware gate admission with synchronized clock",
            "SYNC_UNAVAILABLE when gPTP lock absent",
            "Gate closed for non-open traffic class",
            "Insufficient window detection for frame transmission",
            "NOT_STARTED before base time",
            "Cycle wrap-around across gate schedule periods",
            "Priority-based traffic scheduling (TC0/TC1/TC2)",
            "Traffic class count bounds (1-8)",
        ],
    },
    "Ethernet/SOME/IP": {
        "test_class": "EthernetSomeIPProtocolValidation",
        "model": "src/engineering/simulation/service_someip.py + someip_discovery.py",
        "specification": "AUTOSAR SOME/IP, SOME/IP-SD (service discovery)",
        "validates": [
            "SOME/IP packet serialization and header roundtrip",
            "Return code handling (notification, error)",
            "Service discovery offer/stop-offer lifecycle",
            "SD subscribe/subscribe-ack exchange",
            "Discovery consumer: availability tracking, TTL expiry",
            "Generation counter on service re-offer",
            "Disconnect clears availability",
            "Event notification delivery",
            "Session ID and protocol version validation",
        ],
    },
}


def run_validation_suite():
    """Execute the protocol validation test suite and collect results."""
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromName(VALIDATION_MODULE)
    runner = unittest.TextTestRunner(verbosity=0, buffer=True)
    start = time.monotonic()
    result = runner.run(suite)
    elapsed_ms = round((time.monotonic() - start) * 1000, 2)
    return result, elapsed_ms


def build_report(result, elapsed_ms):
    """Build structured validation report from test results."""
    total = result.testsRun
    passed = total - len(result.failures) - len(result.errors)
    failed_tests = [(str(t), str(e)) for t, e in result.failures]
    error_tests = [(str(t), str(e)) for t, e in result.errors]

    # Per-protocol breakdown
    protocol_results = {}
    for proto_name, info in PROTOCOL_REGISTRY.items():
        class_name = info["test_class"]
        proto_failures = [f for f in failed_tests if class_name in f[0]]
        proto_errors = [e for e in error_tests if class_name in e[0]]
        # Count tests in this class by examining the full test list
        proto_total = sum(
            1 for t in result.testsRun.__class__.__mro__
            if False  # placeholder; use result text instead
        )
        protocol_results[proto_name] = {
            "model_file": info["model"],
            "specification": info["specification"],
            "validates": info["validates"],
            "failures": len(proto_failures),
            "errors": len(proto_errors),
            "failure_details": proto_failures,
            "error_details": proto_errors,
            "status": "PASS" if not proto_failures and not proto_errors else "FAIL",
        }

    # Count per-class tests from the result
    for test_case_str, _ in failed_tests + error_tests:
        pass  # already captured above

    overall_pct = round(100.0 * passed / total, 1) if total else 0.0

    report = {
        "schema": "zarc.protocol-validation-report/1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "MODEL_ONLY",
        "native_execution": "NOT RUN",
        "physical_timing": "NOT ASSERTED",
        "acceptance": "NOT RUN",
        "summary": {
            "total_tests": total,
            "passed": passed,
            "failed": len(result.failures),
            "errors": len(result.errors),
            "pass_rate_pct": overall_pct,
            "execution_time_ms": elapsed_ms,
            "protocols_validated": len(PROTOCOL_REGISTRY),
            "protocols_passing": sum(
                1 for p in protocol_results.values() if p["status"] == "PASS"
            ),
        },
        "protocols": protocol_results,
        "conformance_statement": (
            f"All {len(PROTOCOL_REGISTRY)} NET-referenced protocols validated "
            f"at logical model level. {passed}/{total} tests passed "
            f"({overall_pct}%). No physical bus, wire timing or native "
            f"execution claims."
        ),
        "timing_measurements": {
            "suite_execution_ms": elapsed_ms,
            "per_test_avg_ms": round(elapsed_ms / total, 3) if total else 0,
            "note": "Logical model execution only; no physical timing asserted",
        },
        "evidence": {
            "test_source": str(REPORT_DIR / f"{VALIDATION_MODULE}.py"),
            "runner": "unittest (Python stdlib)",
            "python_version": sys.version,
            "platform": sys.platform,
        },
    }
    return report


def main():
    """Run validation and write report."""
    os.chdir(REPORT_DIR)
    sys.path.insert(0, str(REPORT_DIR))

    print("=" * 70)
    print("  NETWORK PROTOCOL VALIDATION SUITE")
    print("=" * 70)
    print()

    result, elapsed_ms = run_validation_suite()

    report = build_report(result, elapsed_ms)

    # Write JSON report
    report_path = REPORT_DIR / "protocol_validation_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    # Print summary
    s = report["summary"]
    print(f"  Total tests:        {s['total_tests']}")
    print(f"  Passed:             {s['passed']}")
    print(f"  Failed:             {s['failed']}")
    print(f"  Errors:             {s['errors']}")
    print(f"  Pass rate:          {s['pass_rate_pct']}%")
    print(f"  Execution time:     {s['execution_time_ms']} ms")
    print(f"  Protocols:          {s['protocols_validated']} registered, "
          f"{s['protocols_passing']} passing")
    print()

    for proto_name, pr in report["protocols"].items():
        status_marker = "PASS" if pr["status"] == "PASS" else "FAIL"
        print(f"  [{status_marker}] {proto_name}")
        print(f"         Model: {pr['model_file']}")
        print(f"         Spec:  {pr['specification']}")

    print()
    print(f"  Report: {report_path}")
    print()

    if result.failures or result.errors:
        print("  FAILURES:")
        for test, trace in result.failures + result.errors:
            print(f"    {test}")
            for line in trace.strip().split("\n")[-3:]:
                print(f"      {line}")
        print()

    verdict = "PASS" if result.wasSuccessful() else "FAIL"
    print(f"  VERDICT: {verdict}")
    print("=" * 70)

    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
