"""Execute a common logical scenario and bind compared observations to twin assets."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
from engineering.local_exchange.serialization import sha256_object
from .closed_loop_scenario import run_scenario, validate_scenario, verify_replay
from .native_models import run_cpp_peer
from .portable_bench import evaluate, export_usda

FIELDS = {"sensor": "Zarc.Bench.SensorSpeed", "command": "Zarc.Bench.AccelerationCommand",
          "speed": "Zarc.Bench.PlantSpeed", "position": "Zarc.Bench.PlantPosition"}


def run_campaign(scenario, checks):
    scenario = validate_scenario(scenario)
    logical = run_scenario(scenario)
    verify_replay(scenario, logical)
    native = run_cpp_peer(scenario["seed"], scenario["initial_speed_mm_s"],
                          scenario["targets_mm_s"], scenario["sensor_unavailable_steps"])
    if native["record_sha256"] != sha256_object(native["record"]):
        raise ValueError("native observation digest mismatch")
    expected = []
    for frame in logical["record"]["frames"]:
        signals = {signal["id"]: signal["value"] for signal in frame["signals"]}
        expected.append({"sequence": frame["sequence"], **{
            field: signals[identifier] for field, identifier in FIELDS.items()}})
    actual = native["record"]["result"]["frames"]
    if sha256_object(expected) != sha256_object(actual):
        raise ValueError("functional implementation mismatch; no twin asset exported")
    verdict = evaluate(logical, checks)
    asset = export_usda(logical)
    record = {"schema": "zarc.simulation-campaign/1", "scenario_sha256": sha256_object(scenario),
              "logical_run_sha256": logical["record_sha256"], "native_run_sha256": native["record_sha256"],
              "comparison": {"verdict": "MATCH", "frames": len(expected), "absolute_tolerance": 0,
                             "scope": "INTEGER_FUNCTIONAL_MODEL"},
              "portable_checks": verdict, "usda_sha256": hashlib.sha256(asset.encode()).hexdigest(),
              "independent_organization": "NOT ASSESSED", "native_firmware": "NOT RUN",
              "physical_correlation": "NOT RUN", "acceptance": "NOT RUN"}
    return {"record": record, "record_sha256": sha256_object(record),
            "logical_run": logical, "native_run": native, "usda": asset}
