"""Follow the admitted P01 native grant trace without controlling a simulator."""
# SPDX-License-Identifier: Apache-2.0
import math
from pathlib import Path
import time

from . import studio_recording as rec


def frame_rows(frame, source_id="p01"):
    """Project only observed native scalars; never fill missing edge data."""
    inventory = (("front", ("adc", "demand", "output", "seq")),
                 ("rear", ("adc", "demand", "output", "seq")),
                 ("hpc", ("front_seq", "rear_seq", "bits")),
                 ("body", ("demand", "epoch", "tx_seq", "matched_zone_rx_seq")),
                 ("power", ("demand", "epoch", "tx_seq", "matched_zone_rx_seq")))
    units = {"adc": "raw", "demand": "boolean", "output": "boolean",
             "seq": "count", "front_seq": "count", "rear_seq": "count", "bits": "bitmask",
             "epoch": "count", "tx_seq": "count", "matched_zone_rx_seq": "count"}
    for role, signals in inventory:
        values = frame["outputs"].get(role)
        if role in ("body", "power") and not values:
            continue
        for signal in signals:
            value = values[signal]
            unit = units[signal]
            yield {"source": source_id, "provider": "P01_GRANT_CAPTURE",
                   "domain": role + ".application-grant", "clock": "APPLICATION_LOGICAL_MS",
                   "tick": frame["end_ms"], "signal": signal, "unit": unit,
                   "value": bool(value) if unit == "boolean" else value,
                   "quality": "NATIVE_CAPTURE_MATCHED"}


def source(directory, guest, expected_steps, *, follow=False, idle_timeout=45,
           duration_limit=3600, poll_interval=1.0, cancelled=None):
    """Emit cross-checked native scalars as grants become available.

    Logical application grants are not device timestamps. A caller-declared
    finite window is required; completion is not native campaign acceptance.
    """
    from engineering.simulation.p01_vehicle_view import capture_frames, MAX_GRANTS, PendingCapture

    rec.require(type(expected_steps) is int and 1 <= expected_steps <= MAX_GRANTS,
                "Invalid P01 capture window")
    rec.require(type(follow) is bool, "Explicit follow mode required")
    rec.require(cancelled is None or callable(cancelled), "Invalid cancellation callback")
    for value, maximum in ((idle_timeout, 300), (duration_limit, 86400), (poll_interval, 5)):
        rec.require(type(value) in (float, int) and math.isfinite(value) and 0 < value <= maximum,
                    "Invalid P01 acquisition timing")
    directory, guest = Path(directory), Path(guest)
    rec.require(not directory.is_symlink() and not guest.is_symlink(), "Invalid P01 capture location")
    previous = []
    deadline = time.monotonic() + duration_limit
    idle = time.monotonic() + idle_timeout

    while True:
        rec.require(cancelled is None or not cancelled(), "P01 acquisition cancelled")
        rec.require(time.monotonic() < deadline, "P01 acquisition duration exceeded")
        try:
            frames, _ = capture_frames(directory, guest)
        except PendingCapture:
            if not follow or time.monotonic() >= idle:
                raise
            time.sleep(min(poll_interval, max(0, deadline - time.monotonic()),
                           max(0, idle - time.monotonic())))
            continue
        rec.require(len(previous) <= len(frames) <= expected_steps, "P01 grant inventory changed or exceeded")
        rec.require(frames[:len(previous)] == previous, "Previously observed P01 grant changed")
        if len(frames) > len(previous):
            for frame in frames[len(previous):]:
                rec.require(cancelled is None or not cancelled(), "P01 acquisition cancelled")
                rec.require(time.monotonic() < deadline, "P01 acquisition duration exceeded")
                yield from frame_rows(frame)
            previous = frames
            idle = time.monotonic() + idle_timeout
        if len(previous) == expected_steps:
            # The consumer may take time or cancel while draining the last frame.
            # Check both before and after the final capture read; never seal an
            # acquisition whose deadline or cancellation occurred during it.
            rec.require(cancelled is None or not cancelled(), "P01 acquisition cancelled")
            rec.require(time.monotonic() < deadline, "P01 acquisition duration exceeded")
            final, _ = capture_frames(directory, guest)
            rec.require(final == previous, "P01 capture changed during completion")
            rec.require(cancelled is None or not cancelled(), "P01 acquisition cancelled")
            rec.require(time.monotonic() < deadline, "P01 acquisition duration exceeded")
            return
        rec.require(follow and time.monotonic() < idle, "Incomplete P01 capture")
        time.sleep(min(poll_interval, max(0, deadline - time.monotonic()),
                       max(0, idle - time.monotonic())))


def completed_run(report):
    """Project the immutable in-process completed report; not admission of arbitrary files."""
    from copy import deepcopy
    import re
    report = deepcopy(report)
    rec.require(type(report) is dict and report.get("state") == "COMPLETED"
                and report.get("native_execution") == "PASS_SCOPED"
                and report.get("acceptance") == "NOT RUN"
                and isinstance(report.get("run_id"), str)
                and re.fullmatch(r"[a-f0-9]{32}", report["run_id"]), "completed P01 report required")
    projection = report["observations"]["projection"]
    frames = projection["frames"]
    rec.require(projection["quality"] == "NATIVE_CAPTURE_MATCHED"
                and len(frames) == report["observations"]["frame_count"] > 0,
                "incomplete P01 projection")
    for frame in frames:
        yield from frame_rows(frame, "p01-" + report["run_id"])
