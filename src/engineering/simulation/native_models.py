"""Native development fixtures with explicit tool availability and scoped evidence."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

CPP = r'''#include <algorithm>
#include <cstdint>
#include <iostream>
int main() {
    unsigned n; uint32_t seed; int speed;
    if (!(std::cin >> n >> seed >> speed) || n < 1 || n > 1000 || speed < 0 || speed > 40000) return 2;
    int64_t position = 0;
    for (unsigned i = 0; i < n; ++i) {
        int target, missing;
        if (!(std::cin >> target >> missing) || target < 0 || target > 40000 || missing < 0 || missing > 1) return 2;
        seed = 1664525u * seed + 1013904223u;
        int sensor = missing ? -1 : std::clamp(speed + int(seed % 21) - 10, 0, 40000);
        int command = missing ? 0 : std::clamp(2 * (target - sensor), -2000, 2000);
        int delta = command / 10 - (command < 0 && command % 10 != 0);
        int next = std::clamp(speed + delta, 0, 40000);
        position += (speed + next) / 20;
        speed = next;
        std::cout << i << ' ' << sensor << ' ' << command << ' ' << speed << ' ' << position << '\n';
    }
}
'''
MODELICA = '''model Fixture
  Real x(start=0, fixed=true);
equation
  der(x) = 2;
end Fixture;
'''
MOS = '''loadFile("Fixture.mo");
simulate(Fixture, startTime=0, stopTime=1, numberOfIntervals=10, outputFormat="csv");
getErrorString();
'''
RTL = '''module bench;
  logic [7:0] value;
  initial begin
    value = 8'd10;
    #1;
    value = value + 8'd5;
    #1;
    if (value !== 8'd15) $fatal(1, "fixture mismatch");
    $display("ZARC_RTL_RESULT 15");
    $finish;
  end
endmodule
'''


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _tool(name):
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"required local tool unavailable: {name}")
    return str(Path(path).resolve())


def _run(args, root, stdin=None, timeout=60):
    return subprocess.run(args, cwd=root, input=stdin, text=True, capture_output=True,
                          check=True, timeout=timeout).stdout


def _report(provider, version, sources, result):
    record = {"schema": "zarc.native-model-fixture/1", "provider": provider,
              "tool_version": version, "source_sha256": {name: _hash(text.encode())
                for name, text in sources.items()}, "result": result,
              "native_execution": "EXECUTED", "independent_organization": "NOT ASSESSED",
              "physical_correlation": "NOT RUN", "acceptance": "NOT RUN"}
    return {"record": record, "record_sha256": _hash(json.dumps(record, sort_keys=True,
                separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode())}


def _stimulus(seed, initial, targets, missing):
    if (type(seed) is not int or not 0 <= seed <= 0xffffffff or type(initial) is not int
            or not 0 <= initial <= 40000 or type(targets) is not list
            or not 1 <= len(targets) <= 1000
            or any(type(v) is not int or not 0 <= v <= 40000 for v in targets)
            or type(missing) is not list or any(type(v) is not int or not 0 <= v < len(targets)
                                                for v in missing)
            or missing != sorted(set(missing))):
        raise ValueError("invalid bounded native fixture stimulus")
    return f"{len(targets)} {seed} {initial}\n" + "".join(
        f"{target} {int(i in missing)}\n" for i, target in enumerate(targets))


def run_cpp_peer(seed, initial, targets, missing):
    stimulus = _stimulus(seed, initial, targets, missing)
    compiler = _tool("g++")
    with tempfile.TemporaryDirectory(prefix="zarc-cpp-") as temp:
        root = Path(temp)
        (root / "fixture.cpp").write_text(CPP, encoding="utf-8")
        version = _run([compiler, "--version"], root).splitlines()[0]
        _run([compiler, "-std=c++17", "-O2", "fixture.cpp", "-o", "fixture"], root)
        output = _run([str(root / "fixture")], root, stimulus)
        frames = []
        for line in output.splitlines():
            seq, sensor, command, speed, position = map(int, line.split())
            if (seq != len(frames) or not -1 <= sensor <= 40000 or not -2000 <= command <= 2000
                    or not 0 <= speed <= 40000 or not 0 <= position <= 4000000):
                raise ValueError("invalid native output")
            frames.append({"sequence": seq, "sensor": None if sensor == -1 else sensor,
                           "command": command, "speed": speed, "position": position})
        if len(frames) != len(targets):
            raise ValueError("incomplete native output")
        return _report("cpp17-functional-peer", version, {"fixture.cpp": CPP},
                       {"stimulus_sha256": _hash(stimulus.encode()), "frames": frames})


def review_modelica_samples(rows):
    """Validate the entire fixed analytic trajectory and all requested sample points.

    Modelica tools may emit extra points (including repeated event timestamps).
    They are permitted only when ordered and consistent with the analytic model.
    """
    sampled = set()
    previous = -math.inf
    errors = []
    for row in rows:
        try:
            time, value = float(row["time"]), float(row["x"])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError("invalid Modelica sample") from exc
        if not math.isfinite(time) or not math.isfinite(value):
            raise ValueError("nonfinite Modelica sample")
        if time < -1e-8 or time > 1 + 1e-8 or time < previous:
            raise ValueError("Modelica sample time outside ordered fixture interval")
        expected = 2 * time
        if not math.isclose(value, expected, rel_tol=0, abs_tol=1e-6):
            raise ValueError("Modelica analytic fixture mismatch")
        index = round(time * 10)
        if 0 <= index <= 10 and math.isclose(time, index / 10, rel_tol=0, abs_tol=1e-8):
            sampled.add(index)
        errors.append(abs(value - expected))
        previous = time
    if sampled != set(range(11)):
        raise ValueError("Modelica fixture missing requested sample points")
    return {"sample_count": len(errors), "requested_points": len(sampled),
            "max_absolute_error": max(errors), "final_time_s": previous,
            "final_x": float(rows[-1]["x"]), "analytic_tolerance": 1e-6}


def run_openmodelica():
    omc = _tool("omc")
    with tempfile.TemporaryDirectory(prefix="zarc-omc-") as temp:
        root = Path(temp)
        sources = {"Fixture.mo": MODELICA, "run.mos": MOS}
        for name, source in sources.items():
            (root / name).write_text(source, encoding="utf-8")
        version = _run([omc, "--version"], root).strip()
        _run([omc, "run.mos"], root, timeout=120)
        output = root / "Fixture_res.csv"
        if not output.is_file() or output.stat().st_size > 1024*1024:
            raise ValueError("Modelica result missing or oversized")
        with output.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        return _report("OpenModelica", version, sources, review_modelica_samples(rows))


def run_verilator():
    verilator = _tool("verilator")
    with tempfile.TemporaryDirectory(prefix="zarc-rtl-") as temp:
        root = Path(temp)
        (root / "bench.sv").write_text(RTL, encoding="utf-8")
        version = _run([verilator, "--version"], root).strip()
        _run([verilator, "--binary", "--timing", "--top-module", "bench", "bench.sv"], root, timeout=120)
        output = _run([str(root / "obj_dir" / "Vbench")], root)
        if output.splitlines().count("ZARC_RTL_RESULT 15") != 1:
            raise ValueError("RTL fixture result missing")
        return _report("Verilator", version, {"bench.sv": RTL}, {"value": 15})
