"""Bounded provider lifecycle for recorded native observations, never live control."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import re
from typing import Protocol

from engineering.local_exchange.serialization import sha256_object
from .provider import ROLES, VARIANTS, RenodeArtifactProvider
from .topology import validate_topology


class SimulationSession(Protocol):
    """Candidate lifecycle; each provider declares the meaning of its step."""

    def configure(self, topology: dict, coverage: dict, capture: Path,
                  variant: str, expected_digests: dict) -> dict: ...
    def start(self) -> dict: ...
    def stop(self) -> dict: ...
    def step(self) -> dict: ...
    def reset(self) -> dict: ...
    def observe(self) -> dict: ...


class RecordedVehicleSession:
    """Single-owner replay of the four-role fixture, grouped by logical index."""

    def __init__(self):
        self._state = "UNCONFIGURED"
        self._cursor = 0
        self._frames = []
        self._identity = None

    def configure(self, topology, coverage, capture, variant, expected_digests):
        if self._state == "RUNNING":
            raise ValueError("stop session before configuration")
        if (type(variant) is not str or variant not in VARIANTS
                or type(expected_digests) is not dict
                or set(expected_digests) != set(ROLES)
                or not all(type(v) is str and re.fullmatch(r"[0-9a-f]{64}", v)
                           for v in expected_digests.values())):
            raise ValueError("invalid variant or expected capture digests")
        config = validate_topology(topology, coverage)
        record = RenodeArtifactProvider().observe(Path(capture), variant)
        actual = {role: record["nodes"][role]["sha256"] for role in ROLES}
        if actual != expected_digests:
            raise ValueError("capture digest mismatch")
        frames = [{"logical_sequence": index,
                   "observations": [record["nodes"][role]["events"][index]
                                    for role in ROLES]}
                  for index in range(3)]
        identity = {"provider": config["provider"], "scenario": config["scenario"],
                    "variant": variant, "capture_sha256": actual,
                    "configuration_sha256": sha256_object({"topology": topology,
                                                            "coverage": coverage})}
        # Commit new session state only after all inputs have passed validation.
        self._frames = frames
        self._identity = identity
        self._cursor = 0
        self._state = "CONFIGURED"
        return self.observe()

    def _require(self, *states):
        if self._state not in states:
            raise ValueError(f"operation not admitted in {self._state}")

    def start(self):
        self._require("CONFIGURED", "STOPPED")
        self._state = "RUNNING"
        return self.observe()

    def step(self):
        self._require("RUNNING")
        self._cursor += 1
        if self._cursor == len(self._frames):
            self._state = "COMPLETED"
        return self.observe()

    def stop(self):
        self._require("RUNNING")
        self._state = "STOPPED"
        return self.observe()

    def reset(self):
        self._require("CONFIGURED", "STOPPED", "COMPLETED")
        self._cursor = 0
        self._state = "CONFIGURED"
        return self.observe()

    def observe(self):
        return deepcopy({"schema": "zarc.recorded-vehicle-session/1",
                         "state": self._state, "identity": self._identity,
                         "mode": "RECORDED_REPLAY", "clock": "LOGICAL_SEQUENCE",
                         "frame": self._frames[self._cursor - 1] if self._cursor else None,
                         "frames_consumed": self._cursor,
                         "native_execution": "NOT RUN", "acceptance": "NOT RUN",
                         "conformance": "C0"})


def run_replay(session: RecordedVehicleSession) -> dict:
    """Execute a configured replay and return a bounded, digest-bound report."""
    if session.observe()["state"] != "CONFIGURED":
        raise ValueError("replay campaign requires a fresh configuration")
    initial = session.start()
    frames = []
    for _ in range(3):
        frames.append(session.step()["frame"])
    final = session.observe()
    if final["state"] != "COMPLETED":
        raise ValueError("incomplete replay")
    result = {"schema": "zarc.recorded-vehicle-campaign/1",
              "identity": initial["identity"], "frames": frames,
              "mode": "RECORDED_REPLAY", "clock": "LOGICAL_SEQUENCE",
              "replay_result": "PASS", "native_execution": "NOT RUN",
              "acceptance": "NOT RUN", "conformance": "C0"}
    return {"record": result, "record_sha256": sha256_object(result)}
