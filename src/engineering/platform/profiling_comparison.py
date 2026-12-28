"""Compare exact matched profiling-on/off observations, without claiming physical qualification."""
# SPDX-License-Identifier: Apache-2.0
import re

METRICS = ("elapsed_ns", "cpu_ns", "ram_bytes", "flash_bytes", "collection_bytes")
MAX_VALUE = (1 << 63) - 1
MAX_SAMPLES = 10000
#: Upper bound on an *accumulated* uncertainty budget, deliberately tighter than `MAX_VALUE`.
#:
#: Each per-event uncertainty is admitted up to `MAX_VALUE`, so the release-plus-completion sum
#: at `profiling_trace.validate_capture` is reachable to 2**64 - 2 -- past the ceiling every
#: operand was checked against, and far past what an Edition 6 `timing.uncertainty_ns` can carry.
#: The candidate schema (vendored at `154a7585881b06a0e45547a9b7536eec277e62d3`) newly bounds
#: `uncertainty_ns`, `deadline_ns`, `freshness_ns`, `age_ns` and `stages_ns[]` with
#: `maximum: 9007199254740991` = 2**53 - 1, the largest integer a double represents exactly, so
#: that is the widest accumulated budget ZARC may hand to any Edition 6 projection.
#:
#: Stated here rather than imported from `engineering.integration.oaif`: the platform layer keeps
#: its one-directional relationship with the contract consumer, and `tests/platform/
#: test_profiling_trace.py` pins this literal against the ceiling derived from the vendored
#: schema, so the two cannot drift silently. The native runtime guards the same addition by
#: refusing (`src/runtime/core/include/zarc/rt_allocation.h:87`).
MAX_UNCERTAINTY_BUDGET_NS = 9007199254740991


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("invalid digest")
    return value


def _name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}", value):
        raise ValueError("invalid identity")
    return value


def _quantity(value):
    if type(value) is not int or not 0 <= value <= MAX_VALUE:
        raise ValueError("invalid observation quantity")
    return value


def compare_profiling(off, on, *, expected_workload_sha256, expected_configuration_sha256,
                      expected_images, expected_method):
    """Compare caller-provided normalized observations; no implicit equivalence.

    The expected configuration digest identifies the common configuration
    excluding only the declared profiling option. Independent build-diff and
    measurement review must establish that exclusion and instrument validity.
    """
    workload = _digest(expected_workload_sha256)
    config = _digest(expected_configuration_sha256)
    method = _name(expected_method)
    if not isinstance(expected_images, dict) or set(expected_images) != {"off", "on"}:
        raise ValueError("two exact image pins required")
    images = {key: _digest(value) for key,value in expected_images.items()}
    if images["off"] == images["on"]:
        raise ValueError("profiling image identities must differ")
    def parse(record, mode):
        fields = {"schema", "profile", "image_sha256", "configuration_sha256",
                  "workload_sha256", "method", "clock_id", "samples"}
        if not isinstance(record, dict) or set(record) != fields:
            raise ValueError("invalid profiling record")
        if (record["schema"] != "zarc.profiling-observation/1" or record["profile"] != mode
                or record["image_sha256"] != images[mode] or record["configuration_sha256"] != config
                or record["workload_sha256"] != workload or record["method"] != method):
            raise ValueError("incompatible image, configuration, workload or method")
        clock = _name(record["clock_id"])
        samples = record["samples"]
        if not isinstance(samples,list) or not 1 <= len(samples) <= MAX_SAMPLES:
            raise ValueError("invalid sample inventory")
        rows = {}
        for sample in samples:
            if not isinstance(sample,dict) or set(sample) != {"id", *METRICS}:
                raise ValueError("incomplete profiling sample")
            identity = _name(sample["id"])
            if identity in rows:
                raise ValueError("duplicate sample")
            row = {metric: _quantity(sample[metric]) for metric in METRICS}
            if row["elapsed_ns"] == 0:
                raise ValueError("zero elapsed time")
            rows[identity] = row
        return clock, rows
    off_clock, baseline = parse(off,"off")
    on_clock, measured = parse(on,"on")
    if off_clock != on_clock or set(baseline) != set(measured):
        raise ValueError("incompatible clock or sample identity")
    comparisons = []
    for identity in sorted(baseline):
        a,b = baseline[identity],measured[identity]
        rows = {metric: {"off":a[metric], "on":b[metric], "delta":b[metric]-a[metric]}
                for metric in METRICS}
        # Keep bandwidth as an exact rational; no invented denominator or
        # floating point rounding in the evidence record.
        rows["collection_bandwidth_bytes_per_second"] = {
            "off": {"numerator":a["collection_bytes"]*1000000000,"denominator":a["elapsed_ns"]},
            "on": {"numerator":b["collection_bytes"]*1000000000,"denominator":b["elapsed_ns"]}}
        comparisons.append({"id":identity,"metrics":rows})
    return {"schema":"zarc.profiling-comparison/1","images":images,
            "configuration_sha256":config,"workload_sha256":workload,
            "method":method,"clock_id":off_clock,"comparisons":comparisons,
            "build_equivalence":"NOT ASSESSED","instrument_uncertainty":"NOT ASSESSED",
            "physical_timing":"NOT RUN","acceptance":"NOT RUN"}
