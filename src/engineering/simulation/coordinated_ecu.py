"""Adapt the existing WP04 native ECU implementations to the WP05 lifecycle."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from pathlib import Path

from ._utilities import require
from .native_progress import stage

LIVE_FIELDS = {"ecu", "image", "binary", "metadata", "output", "lifetime_seconds"}
CASE_FIELDS = {"ecu", "image", "source_root", "runner", "metadata", "output"}
STIMULUS_CASES = {"gpio", "adc-voltage"}


def validate_paths(value, fields, paths):
    require(type(value) is dict and set(value) == fields, "invalid native ECU session fields")
    for key in paths:
        require(isinstance(value[key], (str, Path)) and bool(str(value[key])),
                "invalid native ECU path: " + key)
    output = Path(value["output"]).resolve()
    # Independence is mutual: neither tree may contain the other.
    require(not output.exists() and all(output != Path(value[key]).resolve()
            and output not in Path(value[key]).resolve().parents
            and Path(value[key]).resolve() not in output.parents
            for key in paths if key != "output"), "fresh independent output required")
    return output


class LiveSession:
    """Own one live QEMU process. Observe never manufactures hardware time."""

    def __init__(self, value):
        from .native_ecu_live import LiveECU
        self.output = validate_paths(value, LIVE_FIELDS, ("image", "binary", "output"))
        require(type(value["lifetime_seconds"]) is int and 1 <= value["lifetime_seconds"] <= 120,
                "invalid live lifetime")
        self.lifetime = value["lifetime_seconds"]
        self.ecu = LiveECU(deepcopy(value["ecu"]))
        self.raw = self.ecu.assign(value["image"], value["binary"], deepcopy(value["metadata"]))
        self.state = "CONFIGURED"
        self.failure = None

    def observe(self):
        return {"schema": "zarc.provider-session/1", "provider_mode": "qemu-live",
                "state": self.state, "provider_observation": deepcopy(self.raw),
                "batch_report": None, "failure": deepcopy(self.failure), "acceptance": "NOT RUN"}

    def _fail(self, operation, error):
        cleanup = None
        try:
            self.raw = self.ecu.close()
        except BaseException as exc:
            cleanup = type(exc).__name__
        self.raw = dict(self.raw, state="FAILED", provider_status=None)
        self.state = "FAILED"
        self.failure = {"operation": operation, "type": type(error).__name__,
                        "cleanup_error": cleanup, "recovery": "FRESH_CONFIGURATION"}

    def _apply(self, operation, function, allowed):
        require(self.state in allowed, "operation not admitted in " + self.state)
        try:
            self.raw = function()
            self.state = self.raw["state"]
            if self.state == "FAILED":
                self.failure = {"operation": operation, "type": "NATIVE_FAILURE",
                                "recovery": "FRESH_CONFIGURATION"}
            return self.observe()
        except BaseException as exc:
            self._fail(operation, exc)
            raise

    def start(self):
        return self._apply("start", lambda: self.ecu.open(self.output, self.lifetime), ("CONFIGURED",))

    def pause(self):
        return self._apply("pause", self.ecu.pause, ("RUNNING",))

    def resume(self):
        return self._apply("resume", self.ecu.resume, ("PAUSED",))

    def reset(self):
        return self._apply("reset", self.ecu.reset, ("PAUSED",))

    def stop(self):
        return self._apply("stop", self.ecu.close, ("RUNNING", "PAUSED"))

    def sample_ram(self, address, size):
        require(self.state == "PAUSED", "RAM sample requires paused native ECU")
        from .native_ecu_live import MAX_SNAPSHOT
        base, length = self.ecu.windows["ram"]
        require(type(address) is int and type(size) is int and 0 < size <= MAX_SNAPSHOT
                and base <= address and address + size <= base + length,
                "RAM sample outside admitted window")
        require(len(self.raw.get("runtime_memory", [])) < 64, "RAM sample inventory exceeded")
        def sample():
            self.ecu.sample_ram(address, size)
            return self.ecu.observe()
        return self._apply("sample_ram", sample, ("PAUSED",))

    def refresh(self):
        if self.state not in ("RUNNING", "PAUSED"):
            return self.observe()
        try:
            raw = self.ecu.observe()
            status = raw.get("provider_status")
            require(type(status) is dict and type(status.get("running")) is bool,
                    "live status missing")
            require(status["running"] == (self.state == "RUNNING"),
                    "live status changed unexpectedly")
            self.raw = raw
        except Exception as exc:
            self._fail("progress", exc)
        return self.observe()


class RenodeCaseSession:
    """Run the pinned WP04 native peripheral oracle with admitted firmware."""

    def __init__(self, value):
        from .native_ecu_renode import RenodeECU
        self.output = validate_paths(value, CASE_FIELDS, ("image", "runner", "output"))
        require(isinstance(value["source_root"], (str, Path)) and bool(str(value["source_root"])),
                "invalid native ECU path: source_root")
        source = Path(value["source_root"]).resolve()
        require(source != self.output and source not in self.output.parents
                and self.output not in source.parents,
                "case output must be outside source")
        self.ecu = RenodeECU(deepcopy(value["ecu"]))
        self.case = value["ecu"]["case"]
        self.raw = self.ecu.assign(value["image"], value["source_root"], value["runner"],
                                   deepcopy(value["metadata"]))
        self.state = "CONFIGURED"
        self.report = None

    def observe(self):
        return {"schema": "zarc.provider-session/1", "provider_mode": "renode-case-native",
                "state": self.state, "provider_observation": deepcopy(self.raw),
                "batch_report": deepcopy(self.report), "acceptance": "NOT RUN"}

    def run_batch(self):
        require(self.state == "CONFIGURED", "fresh native case required")
        self.state = "RUNNING"
        try:
            stage("EXECUTE_NATIVE_CASE")
            self.raw = self.ecu.run(self.output)
            stage("VALIDATE_NATIVE_CASE")
            report = self.raw.get("report")
            require(self.raw["state"] == "COMPLETED" and type(report) is dict
                    and report.get("native_result") == "PASS" and report.get("acceptance") == "NOT RUN",
                    "native case did not pass its oracle")
            self.report = report
            self.state = "COMPLETED"
            return self.observe()
        except BaseException:
            # Terminate the state machine first, then report best-effort:
            # a raising observer must never mask the batch failure or
            # strand the batch state at RUNNING.
            self.report = None
            self.state = "FAILED"
            try:
                self.raw = self.ecu.observe()
            except BaseException as observer_error:
                self.raw = {"state": "FAILED",
                            "observation_error": type(observer_error).__name__}
            raise
