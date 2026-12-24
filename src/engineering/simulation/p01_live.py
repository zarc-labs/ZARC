"""Bounded provisional observation transport for the existing native P01 runner."""
# SPDX-License-Identifier: Apache-2.0
import json
import os
from pathlib import Path
import tempfile
import threading


def publish(path, value):
    """Atomic replacement in an operator-owned directory; not sealed evidence."""
    path = Path(path)
    raw = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
    if len(raw) > 65536:
        raise ValueError("live P01 snapshot exceeds bound")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".p01-live-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def run_observed(demo, path, input_sha256, interval=.5):
    """Follow matched short-campaign frames while the existing runner owns execution.

    Provisional snapshots have no campaign digest or acceptance authority.
    Failure to observe does not replace or change the native runner verdict.
    """
    import re
    if not re.fullmatch(r"[a-f0-9]{64}", input_sha256) or not 0 < interval <= 5:
        raise ValueError("invalid observation configuration")
    count = len(demo.scenario["demands"]) if demo.scenario is not None else 7
    if not 1 <= count <= 32:
        raise ValueError("short observation profile required")
    done = threading.Event()

    previous = []
    counters = {"polls": 0, "published": 0, "skipped_incomplete": 0,
                "failed_transient": 0, "observer_aborted": 0}
    last_failure = []

    def describe(error):
        return {"exception_type": type(error).__name__,
                "message": " ".join(str(error).split())[:200]}

    def document(frames, published):
        """Provisional snapshot: the frames seen so far plus how the polling went."""
        record = {"schema": "zarc.p01-live-observation/1",
                  "project_input_sha256": input_sha256,
                  "requested_grants": count, "frames": frames,
                  "observation": {**counters, "published": published},
                  "acceptance": "NOT RUN"}
        if last_failure:
            record["last_transient_failure"] = last_failure[-1]
        return record

    def observe_once():
        nonlocal previous
        counters["polls"] += 1
        try:
            view = demo.snapshot()
            frames = view.get("frames", [])
            if view.get("quality") == "NATIVE_CAPTURE_MATCHED" and (
                    len(previous) < len(frames) <= count and frames[:len(previous)] == previous
                    and all(f["outputs"]["body"] and f["outputs"]["power"] for f in frames)):
                publish(path, document(frames, counters["published"] + 1))
                previous = frames
                counters["published"] += 1
            else:
                # A projection that has not extended the published prefix is a skipped
                # poll. It is counted rather than dropped so an empty run is explainable.
                counters["skipped_incomplete"] += 1
        except (OSError, ValueError) as error:
            # Temporary incomplete captures must not fabricate a frame. This covers the
            # capture transport and decode surface only; TypeError and KeyError mean the
            # frame structure or the publish API changed, and those propagate as
            # programming errors instead of being logged as a transient gap.
            counters["failed_transient"] += 1
            last_failure[:] = [describe(error)]

    def follow():
        while not done.is_set():
            try:
                observe_once()
            except (KeyError, TypeError):
                # The observer stops on a programming error; it is recorded here and the
                # post-run drain re-raises it into the caller's thread.
                counters["observer_aborted"] += 1
                raise
            done.wait(interval)

    observer = threading.Thread(target=follow, name="p01-provisional-observer", daemon=True)
    observer.start()
    try:
        result = demo.run()
    finally:
        done.set()
        observer.join()
    # The runner can finish between polling intervals. Drain its final matched
    # projection only after the observer has stopped, without sealing evidence.
    if result.get("state") == "COMPLETED":
        observe_once()
    if not counters["published"]:
        # A completed run that never produced a matched frame has to say so in the
        # evidence instead of leaving the provisional file absent and unexplained.
        try:
            publish(path, document([], counters["published"]))
        except (OSError, ValueError) as error:
            last_failure[:] = [describe(error)]
    return result
