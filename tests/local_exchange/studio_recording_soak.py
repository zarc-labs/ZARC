"""Opt-in, paced synthetic Studio acquisition soak; never native acceptance evidence."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
import time
import tracemalloc

from engineering.local_exchange import studio_recording as rec


def run(path, revision, seconds, rate, source_count):
    if (type(seconds) is not int or not 1 <= seconds <= 86400 or type(rate) is not int
            or not 1 <= rate <= 10000 or type(source_count) is not int or not 1 <= source_count <= 32):
        raise ValueError("Invalid soak profile")
    per_source = seconds * rate
    total = per_source * source_count
    if total > rec.MAX_ROWS or total * 512 > rec.MAX_BYTES - rec.MAX_LINE:
        raise ValueError("Soak exceeds bounded storage; reduce rate, duration or source count")
    started = time.monotonic()
    max_lateness = 0.0

    def source(index):
        nonlocal max_lateness
        for tick in range(1, per_source + 1):
            target = started + tick / rate
            remaining = target - time.monotonic()
            if remaining > 0:
                # TIMING-DEPENDENT: this is the soak's own pacing contract - it measures
                # recording lateness against a real arrival schedule at a declared rate.
                # A fake clock would measure nothing about the recorder's timing.
                time.sleep(remaining)
            max_lateness = max(max_lateness, time.monotonic() - target)
            yield {"source": "synthetic-" + str(index), "provider": "FUNCTIONAL_MODEL",
                   "clock": "LOGICAL_TICK", "domain": "logical", "tick": tick,
                   "signal": "sample", "unit": "count", "value": tick % 1024,
                   "quality": "FUNCTIONAL_MODEL"}

    tracemalloc.start()
    try:
        result = rec.record(path, [source(i) for i in range(source_count)], revision,
                          revision_state="MEASURED")
        duration = time.monotonic() - started
        query_start = time.monotonic()
        for index in range(source_count):
            page = rec.query(path, source="synthetic-" + str(index), offset=per_source - 1, limit=1)
            if (page["matched"] != per_source or page["observations"][0]["tick"] != per_source
                    or page["truncated"] or page["recording"]["sha256"] != result["sha256"]):
                raise ValueError("Soak observation loss or seal mismatch")
        query_seconds = time.monotonic() - query_start
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if result["rows"] != total:
        raise ValueError("Soak observation loss")
    return {"scope": "PACED_SYNTHETIC_ACQUISITION", "duration_requested_s": seconds,
            "duration_actual_s": duration, "target_rate_per_source_hz": rate, "sources": source_count,
            "rows": total, "bytes": Path(path).stat().st_size, "query_seconds": query_seconds,
            "max_host_schedule_lateness_s": max_lateness, "peak_traced_python_bytes": peak,
            "recording_sha256": result["sha256"], "source_commit": revision,
            "integrity_verdict": "PASS", "timing_acceptance": "NOT RUN", "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--seconds", type=int, default=3600)
    parser.add_argument("--rate", type=int, default=25)
    parser.add_argument("--sources", type=int, default=2)
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.revision, args.seconds, args.rate, args.sources), indent=2))


if __name__ == "__main__":
    main()
