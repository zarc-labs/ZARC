"""Measure repeated runs of the existing host execution benchmark."""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import statistics
import subprocess

FIELDS = {"object_bytes", "grants", "queue_high_water", "elapsed_ns", "ns_per_submit_grant"}


def parse_output(raw):
    if len(raw) > 1024 or len(raw.splitlines()) != 1:
        raise ValueError("unexpected benchmark output")
    values = {}
    for token in raw.split():
        key, separator, value = token.partition("=")
        if not separator or key not in FIELDS or key in values:
            raise ValueError("unexpected benchmark field")
        if key == "ns_per_submit_grant":
            if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", value):
                raise ValueError("invalid reported rate")
            values[key] = float(value)
        else:
            if not re.fullmatch(r"[0-9]{1,19}", value):
                raise ValueError("invalid counter")
            values[key] = int(value)
    if set(values) != FIELDS:
        raise ValueError("incomplete benchmark output")
    if (values["grants"] != 100000 or values["object_bytes"] <= 0
            or values["queue_high_water"] != 1 or values["elapsed_ns"] <= 0):
        raise ValueError("unexpected benchmark workload")
    exact = values["elapsed_ns"] / values["grants"]
    if (not math.isfinite(values["ns_per_submit_grant"])
            or abs(values["ns_per_submit_grant"] - exact) > max(0.00001, exact * 0.00001)):
        raise ValueError("inconsistent reported rate")
    values["ns_per_submit_grant"] = exact
    return values


def parse_run(raw):
    """Read a legacy sample or the current unprofiled benchmark's five samples."""
    if len(raw) > 8192:
        raise ValueError("unexpected benchmark output")
    lines = raw.splitlines()
    if len(lines) == 1:
        return [parse_output(raw)]
    if (len(lines) != 12 or not re.fullmatch(
            r"benchmark_repetitions=5 compiler=.+ cplusplus=[0-9]+ pointer_bytes=[0-9]+ "
            r"assertions=(?:enabled|disabled) revision_and_environment=external_runner_metadata",
            lines[0])):
        raise ValueError("unexpected benchmark repetition header")
    samples = []
    for i in range(1, 11, 2):
        accounting = re.fullmatch(
            r"profile_enabled=0 cpu_clock_ticks=([0-9]{1,19}) "
            r"cpu_ticks_per_second=([1-9][0-9]{0,18}) trace_storage_bytes=0 collection_bytes=0",
            lines[i])
        if not accounting:
            raise ValueError("invalid unprofiled benchmark accounting")
        sample = parse_output(lines[i + 1])
        sample["cpu_clock_ticks"], sample["cpu_ticks_per_second"] = map(int, accounting.groups())
        samples.append(sample)
    elapsed = sorted(item["elapsed_ns"] for item in samples)
    expected = f"min_elapsed_ns={elapsed[0]} median_elapsed_ns={elapsed[2]} max_elapsed_ns={elapsed[-1]}"
    if lines[-1] != expected:
        raise ValueError("benchmark summary does not match samples")
    return samples


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def measure(executable, revision, config, repeats=5, timeout=30):
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or not re.fullmatch(r"[0-9a-f]{64}", config):
        raise ValueError("exact declared source and configuration identity required")
    if (type(repeats) is not int or not 2 <= repeats <= 20
            or type(timeout) is not int or not 1 <= timeout <= 120):
        raise ValueError("invalid repetition or timeout limit")
    executable = Path(executable).resolve(strict=True)
    if not executable.is_file():
        raise ValueError("benchmark executable must be a regular file")
    sha = digest(executable)
    samples = []
    run_sample_count = None
    tick_frequency = None
    repetition_header = None
    for _ in range(repeats):
        run = subprocess.run([str(executable)], capture_output=True, timeout=timeout, check=True)
        if run.stderr:
            raise ValueError("unexpected benchmark stderr")
        raw = run.stdout.decode("ascii")
        batch = parse_run(raw)
        header = raw.splitlines()[0] if len(batch) > 1 else None
        if run_sample_count is None:
            run_sample_count = len(batch)
            repetition_header = header
        if len(batch) != run_sample_count:
            raise ValueError("benchmark output format changed across runs")
        if header != repetition_header:
            raise ValueError("benchmark build metadata changed across runs")
        for sample in batch:
            if "cpu_ticks_per_second" in sample:
                frequency = sample["cpu_ticks_per_second"]
                if tick_frequency is None:
                    tick_frequency = frequency
                if frequency != tick_frequency:
                    raise ValueError("CPU tick frequency changed across samples")
        samples.extend(batch)
        if digest(executable) != sha:
            raise ValueError("benchmark binary changed during measurement")
    if len({s["object_bytes"] for s in samples}) != 1:
        raise ValueError("object size changed across samples")
    rates = [s["ns_per_submit_grant"] for s in samples]
    return {"schema": "zarc.execution-benchmark/1", "source_commit": revision,
            "configuration_sha256": config, "binary_sha256": sha,
            "host": {"system": platform.system(), "machine": platform.machine(), "release": platform.release()},
            "benchmark_build_metadata": repetition_header,
            "samples": samples, "ns_per_submit_grant": {"min": min(rates), "median": statistics.median(rates),
                "max": max(rates), "sample_stdev": statistics.stdev(rates)},
            "scope": "trusted host executable; source/configuration caller-declared; no WCET or firmware RAM claim",
            "budget_verdict": "NOT ASSESSED", "acceptance": "NOT RUN"}



def assess_budget(report, budget_bytes, expected_sha256):
    """Compare measured host samples to separately supplied, exact-scope limits."""
    if (type(expected_sha256) is not str
            or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256)
            or type(budget_bytes) is not bytes or not 0 < len(budget_bytes) <= 16384
            or hashlib.sha256(budget_bytes).hexdigest() != expected_sha256):
        raise ValueError("benchmark budget identity mismatch")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate benchmark budget field")
            result[key] = value
        return result

    budget = json.loads(budget_bytes.decode("utf-8"), object_pairs_hook=unique)
    identity_fields = ("source_commit", "configuration_sha256", "binary_sha256", "host")
    if (type(budget) is not dict
            or set(budget) != {"schema", *identity_fields, "min_samples", "max_median_ns", "max_sample_ns"}
            or budget["schema"] != "zarc.execution-benchmark-budget/1"
            or any(budget[key] != report[key] for key in identity_fields)):
        raise ValueError("benchmark budget scope mismatch")
    minimum = budget["min_samples"]
    median_limit, sample_limit = budget["max_median_ns"], budget["max_sample_ns"]
    if (type(minimum) is not int or not 2 <= minimum <= 100
            or any(type(value) is not int or not 1 <= value <= 10**15
                   for value in (median_limit, sample_limit))
            or median_limit > sample_limit):
        raise ValueError("invalid benchmark budget limits")
    rates = [sample["ns_per_submit_grant"] for sample in report["samples"]]
    enough = len(rates) >= minimum
    verdict = "INCOMPLETE" if not enough else (
        "WITHIN_DECLARED_LIMITS" if statistics.median(rates) <= median_limit
        and max(rates) <= sample_limit else "EXCEEDS_DECLARED_LIMITS")
    return {**report, "budget_verdict": verdict,
            "budget_sha256": expected_sha256, "budget": budget,
            "budget_scope": "Observed host samples only; budget authority and host equivalence not authenticated"}



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable")
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--configuration-sha256", required=True)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--budget", type=Path, help="Separately reviewed host budget JSON")
    parser.add_argument("--budget-sha256", help="Independent expected SHA-256 of budget bytes")
    args = parser.parse_args()
    if (args.budget is None) != (args.budget_sha256 is None):
        parser.error("--budget and --budget-sha256 must be supplied together")
    try:
        report = measure(args.executable, args.source_commit, args.configuration_sha256, args.repeats, args.timeout)
        if args.budget is not None:
            with args.budget.open("rb") as stream:
                report = assess_budget(report, stream.read(16385), args.budget_sha256)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f"measurement refused: {error}\n")
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    return int(report["budget_verdict"] not in ("NOT ASSESSED", "WITHIN_DECLARED_LIMITS"))


if __name__ == "__main__":
    raise SystemExit(main())
