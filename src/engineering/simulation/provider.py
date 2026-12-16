"""Read-only provider contract and native Renode artifact adapter."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from stat import S_ISREG
from typing import Protocol
from engineering.local_exchange.serialization import sha256_bytes

ROLES = ("sensor", "gateway", "body", "observer")
VARIANTS = {"baseline": 50, "revised": 25}
MARKER = re.compile(r"ZARC-VEH (sensor|gateway|body|observer) ([0-2]) ([0-9]{1,10}) ([01]) ([0-9]{1,3})")
MAX_CAPTURE = 1024 * 1024


@dataclass(frozen=True)
class Capability:
    provider: str
    environment: str
    time_model: str
    limits: tuple[str, ...]


class Provider(Protocol):
    """INT-016 candidate observation boundary; control API still pending."""
    capability: Capability
    def observe(self, capture: Path, variant: str) -> dict: ...


def read_capture(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"capture unavailable or outside size limit: {path.name}")
    with path.open("rb") as handle:
        raw = handle.read(MAX_CAPTURE + 1)
    if len(raw) > MAX_CAPTURE:
        raise ValueError(f"capture unavailable or outside size limit: {path.name}")
    return raw


def capture_mode(path: Path, follow: bool) -> str:
    """Classify the subscription baseline; file arrival is not producer authentication."""
    if not follow:
        return "RECORDED_REPLAY"
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "LIVE_CAPTURE"
    except OSError:
        return "RECORDED_REPLAY"
    # Even a partially populated file contains historical bytes. Keep its whole
    # subscription historical instead of claiming fresh native observations.
    return "LIVE_CAPTURE" if S_ISREG(info.st_mode) and info.st_size == 0 else "RECORDED_REPLAY"


def parse_event(line: str, role: str) -> dict:
    match = MARKER.fullmatch(line)
    if not match or match[1] != role:
        raise ValueError("invalid or mismatched native event")
    seq, tick, button, duty = map(int, match.groups()[1:])
    if tick > 0xffffffff or duty > 100:
        raise ValueError("native event outside field range")
    return {"role": role, "sequence": seq, "device_uptime_ms": tick,
            "button": bool(button), "duty": duty}


def parse_capture(raw: bytes, role: str, variant: str) -> dict:
    if role not in ROLES or variant not in VARIANTS or len(raw) > MAX_CAPTURE:
        raise ValueError("unknown fixture or oversized capture")
    events, markers, stream = [], [], []
    for line in raw.decode("utf-8").splitlines():
        if not line.startswith("ZARC-VEH "):
            continue
        if line.startswith("ZARC-VEH FAIL"):
            raise ValueError(line)
        if line in (f"ZARC-VEH READY {role}", f"ZARC-VEH DONE {role}"):
            markers.append(line)
            stream.append(line)
        elif line == "ZARC-VEH REJECT gateway malformed" and role == "gateway":
            markers.append(line)
            stream.append(line)
        else:
            event = parse_event(line, role)
            events.append(event)
            stream.append(event["sequence"])
    expected_markers = [f"ZARC-VEH READY {role}"]
    if role == "gateway":
        expected_markers += ["ZARC-VEH REJECT gateway malformed"]
    expected_markers += [f"ZARC-VEH DONE {role}"]
    expected_stream = expected_markers[:-1] + [0,1,2,expected_markers[-1]]
    if stream != expected_stream:
        raise ValueError("lifecycle and native event ordering mismatch")
    if markers != expected_markers:
        raise ValueError("missing or duplicate lifecycle/fault markers")
    expected = [(i, bool(v), VARIANTS[variant] if role == "body" and v else 0)
                for i, v in enumerate([0, 1, 0])]
    if [(e["sequence"], e["button"], e["duty"]) for e in events] != expected:
        raise ValueError("native event sequence or oracle mismatch")
    if any(b["device_uptime_ms"] <= a["device_uptime_ms"] for a,b in zip(events,events[1:])):
        raise ValueError("non-increasing native uptime")
    return {"sha256": sha256_bytes(raw), "markers": markers, "events": events}


class RenodeArtifactProvider:
    capability = Capability("renode-1.17.1", "SIL", "native uptime; logical ordering",
                            ("no physical timing", "no exact cross-provider synchronization",
                             "PWM commanded not independently measured in this fixture"))
    def observe(self, capture: Path, variant: str) -> dict:
        if capture.is_symlink() or not capture.is_dir():
            raise ValueError("invalid capture directory")
        if {p.name for p in capture.iterdir()} != {f"{r}.uart" for r in ROLES}:
            raise ValueError("unexpected capture inventory")
        nodes = {role: parse_capture(read_capture(capture / f"{role}.uart"), role, variant)
                 for role in ROLES}
        return {"provider": self.capability.provider, "environment": "SIL",
                "variant": variant, "acceptance": "NOT RUN", "nodes": nodes}


def compare_replays(a: dict, b: dict) -> dict:
    if a["variant"] != b["variant"] or a["provider"] != b["provider"]:
        raise ValueError("replay configuration mismatch")
    def logical(record):
        return {r: [(e["sequence"], e["button"], e["duty"])
                    for e in record["nodes"][r]["events"]] for r in ROLES}
    if logical(a) != logical(b):
        raise ValueError("logical replay mismatch")
    return {"logical_state": "MATCH", "exact_timing": "NOT ASSERTED"}


def change_impact() -> dict:
    return {"requirement": "DEMO-REQ-LIGHT-001", "from_revision": 1, "to_revision": 2,
            "changed_value": {"from": 50, "to": 25, "unit": "percent"},
            "affected": ["body", "vehicle-test", "evidence", "twin"],
            "unaffected_candidate": ["sensor", "gateway", "observer"],
            "old_evidence": "INVALIDATED_FOR_REVISED_CONFIGURATION",
            "source_verdict_changed": False, "acceptance": "NOT RUN"}
