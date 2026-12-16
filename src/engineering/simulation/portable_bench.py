"""Portable numeric oracle, USDA observation export and isolated SUMO fixture."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _frames(envelope):
    if type(envelope) is not dict or set(envelope) != {"record", "record_sha256"}:
        raise ValueError("invalid observation envelope")
    record = envelope["record"]
    if type(record) is not dict or digest(record) != envelope["record_sha256"]:
        raise ValueError("observation digest mismatch")
    if record.get("schema") != "zarc.closed-loop-run/1":
        raise ValueError("unsupported observation schema")
    frames = record.get("frames")
    if type(frames) is not list or not 1 <= len(frames) <= 1000:
        raise ValueError("invalid frame inventory")
    for index, frame in enumerate(frames):
        if (type(frame) is not dict or type(frame.get("sequence")) is not int
                or frame["sequence"] != index or type(frame.get("logical_time_ms")) is not int
                or frame["logical_time_ms"] != (index + 1) * 100
                or type(frame.get("signals")) is not list or len(frame["signals"]) > 32
                or frame.get("mode") != "FUNCTIONAL_SIMULATION"
                or frame.get("reverse_authority") is not False):
            raise ValueError("invalid logical observation frame")
    return frames


def _finite(value):
    return type(value) in (int, float) and abs(value) <= 10**12 and math.isfinite(value)


def _signal(frame, identifier, unit):
    matches = [signal for signal in frame["signals"]
               if type(signal) is dict and signal.get("id") == identifier]
    if len(matches) != 1 or matches[0].get("unit") != unit:
        raise ValueError("missing, ambiguous or unit-incompatible signal")
    return matches[0]


def evaluate(envelope, checks):
    frames = _frames(envelope)
    if type(checks) is not list or not 1 <= len(checks) <= 1000:
        raise ValueError("invalid check inventory")
    results = []
    for check in checks:
        if type(check) is not dict or set(check) != {"sequence", "id", "unit", "min", "max"}:
            raise ValueError("invalid portable check")
        seq, lower, upper = check["sequence"], check["min"], check["max"]
        if (type(seq) is not int or not 0 <= seq < len(frames)
                or not _finite(lower) or not _finite(upper) or lower > upper
                or type(check["id"]) is not str or type(check["unit"]) is not str):
            raise ValueError("invalid check bounds or identity")
        signal = _signal(frames[seq], check["id"], check["unit"])
        value = signal.get("value")
        quality = signal.get("quality")
        if quality not in ("SIMULATED", "SIMULATED_COMMAND") or not _finite(value):
            verdict = "UNAVAILABLE"
        else:
            verdict = "PASS" if lower <= value <= upper else "FAIL"
        results.append({"check": dict(check), "value": value, "quality": quality,
                        "verdict": verdict})
    verdicts = {result["verdict"] for result in results}
    verdict = "FAIL" if "FAIL" in verdicts else "UNAVAILABLE" if "UNAVAILABLE" in verdicts else "PASS"
    record = {"schema": "zarc.portable-bench/1", "source_sha256": envelope["record_sha256"],
              "checks_sha256": digest(checks), "verdict": verdict, "results": results,
              "scope": "FUNCTIONAL_SIMULATION", "acceptance": "NOT RUN"}
    return {"record": record, "record_sha256": digest(record)}


def export_usda(envelope):
    """Export only a private position signal as a time-sampled illustrative Xform."""
    frames = _frames(envelope)
    positions = []
    for frame in frames:
        signal = _signal(frame, "Zarc.Bench.PlantPosition", "mm")
        value = signal.get("value")
        if (signal.get("quality") != "SIMULATED" or not _finite(value) or value < 0
                or signal.get("logical_time_ms") != frame["logical_time_ms"]):
            raise ValueError("unavailable or invalid simulated position")
        positions.append((frame["logical_time_ms"], value / 1000))
    samples = ",\n".join(f"        {time}: ({position:.9f}, 0, 0)" for time, position in positions)
    return ('#usda 1.0\n(\n    defaultPrim = "Vehicle"\n    metersPerUnit = 1\n'
            f'    startTimeCode = {positions[0][0]}\n    endTimeCode = {positions[-1][0]}\n'
            '    timeCodesPerSecond = 1000\n    upAxis = "Y"\n)\n\n'
            'def Xform "Vehicle" {\n'
            f'    custom string zarc:sourceSha256 = "{envelope["record_sha256"]}"\n'
            '    custom string zarc:mode = "FUNCTIONAL_SIMULATION"\n'
            '    double3 xformOp:translate.timeSamples = {\n' + samples + '\n    }\n'
            '    uniform token[] xformOpOrder = ["xformOp:translate"]\n}\n')


def sumo_inputs():
    """Fixed, self-contained 100 m synthetic road; no user-controlled commands."""
    return {
        "nodes.nod.xml": '<nodes><node id="A" x="0" y="0"/><node id="B" x="50" y="0"/><node id="C" x="100" y="0"/></nodes>',
        "edges.edg.xml": '<edges><edge id="AB" from="A" to="B" numLanes="1" speed="10"/><edge id="BC" from="B" to="C" numLanes="1" speed="10"/></edges>',
        "route.rou.xml": '<routes><vType id="fixture" accel="2" decel="4" sigma="0" length="4" maxSpeed="10"/><route id="road" edges="AB BC"/><vehicle id="ego" type="fixture" route="road" depart="0" departSpeed="0"/></routes>',
    }


def run_sumo_fixture():
    """Execute real locally installed SUMO tools only; missing tools fail explicitly."""
    from .interchange import inspect_sumo_tripinfo
    binaries = {name: shutil.which(name) for name in ("sumo", "netconvert")}
    if not all(binaries.values()):
        raise RuntimeError("SUMO and netconvert must be provisioned locally")
    inputs = sumo_inputs()
    with tempfile.TemporaryDirectory(prefix="zarc-sumo-") as temporary:
        root = Path(temporary)
        for name, value in inputs.items():
            (root / name).write_text(value, encoding="utf-8")

        def run(name, args):
            return subprocess.run([binaries[name], *args], cwd=root, check=True,
                                  capture_output=True, text=True, timeout=30)

        versions = {name: run(name, ["--version"]).stdout.splitlines()[0]
                    for name in binaries}
        run("netconvert", ["--node-files", "nodes.nod.xml", "--edge-files", "edges.edg.xml",
                           "--output-file", "network.net.xml", "--xml-validation", "never"])
        run("sumo", ["--net-file", "network.net.xml", "--route-files", "route.rou.xml",
                     "--tripinfo-output", "trips.xml", "--seed", "42", "--step-length", "0.1",
                     "--end", "60", "--xml-validation", "never", "--no-step-log", "true"])
        output = root / "trips.xml"
        if not output.is_file() or output.stat().st_size > 1024*1024:
            raise ValueError("SUMO trip evidence missing or oversized")
        observation = inspect_sumo_tripinfo(output.read_bytes())
        if set(observation["trips"]) != {"ego"} or observation["trips"]["ego"]["route_length_m"] <= 0:
            raise ValueError("fixture trip did not complete")
        record = {"schema": "zarc.sumo-fixture/1", "versions": versions,
                  "inputs_sha256": digest(inputs), "seed": 42, "step_s": 0.1,
                  "observation": observation, "native_execution": "EXECUTED",
                  "independent_interoperability": "NOT RUN", "acceptance": "NOT RUN"}
        return {"record": record, "record_sha256": digest(record)}
