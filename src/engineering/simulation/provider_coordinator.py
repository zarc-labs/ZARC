"""WP05: bounded independent provider coordination, without a shared native clock."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
from threading import RLock
from uuid import uuid4

from ._utilities import require
from .provider_session import ProviderSession
from engineering.local_exchange.serialization import sha256_object

SCHEMA = "zarc.studio-provider-config/1"
MAX_SESSIONS = 32
OPERATIONS = ("start", "stop", "step", "schedule", "reset", "restart",
              "run_batch", "progress", "pause", "resume", "native_stimulus",
              "cross_provider_sync", "physical_timing")


def capabilities(mode):
    base = ProviderSession.capabilities()
    require(type(mode) is str and mode in base, "unsupported provider mode")
    info = base[mode]
    step, batch = info["step"], info["batch"]
    info["operations"] = dict.fromkeys(OPERATIONS, False)
    info["operations"].update(start=step, stop=step, step=step,
                              schedule=info["stimulus"], reset=step,
                              restart=True, run_batch=batch, progress=True)
    # Native progress is lifecycle-only, not process telemetry.
    info["progress_scope"] = "BATCH_LIFECYCLE" if batch else "LOGICAL_OBSERVATION"
    info["native_firmware"] = "FIXTURE_ONLY" if batch else "NOT RUN"
    return info


def negotiate(mode, required):
    info = capabilities(mode)
    require(type(required) is list and len(required) <= len(OPERATIONS)
            and all(type(op) is str and op in OPERATIONS for op in required)
            and len(set(required)) == len(required), "invalid required capabilities")
    denied = [op for op in required if not info["operations"][op]]
    require(not denied, "unsupported provider capabilities: " + ", ".join(denied))
    return info


def admit(config):
    require(type(config) is dict and set(config) == {
        "schema", "mode", "configuration", "required"}
        and config["schema"] == SCHEMA, "invalid common provider configuration")
    info = negotiate(config["mode"], config["required"])
    provider = ProviderSession()
    provider.configure(config["mode"], deepcopy(config["configuration"]))
    return provider, info


class ProviderCoordinator:
    """Independent, bounded sessions; no cross-provider time or implicit routing.

    A batch call is synchronous. Other threads may inspect its lifecycle but
    cannot mutate that session until the real provider returns.
    """

    def __init__(self):
        self._lock = RLock()
        self._sessions = {}

    def configure(self, session_id, config):
        require(type(session_id) is str and 0 < len(session_id) <= 64,
                "invalid session identity")
        with self._lock:
            require(session_id not in self._sessions and len(self._sessions) < MAX_SESSIONS,
                    "duplicate session or capacity exceeded")
            provider, info = admit(config)
            self._sessions[session_id] = {
                "provider": provider, "info": info, "config": deepcopy(config),
                "run_id": uuid4().hex, "sequence": 0, "busy": False,
                "error": None, "snapshot": provider.observe()}
            return self.observe(session_id)

    def _entry(self, session_id):
        require(type(session_id) is str and session_id in self._sessions,
                "unknown session")
        return self._sessions[session_id]

    def observe(self, session_id):
        with self._lock:
            entry = self._entry(session_id)
            raw = deepcopy(entry["snapshot"])
            if entry["busy"]:
                raw["state"] = "RUNNING"
                raw["batch_report"] = None
            info = entry["info"]
            observation = raw.get("provider_observation") or {}
            frame = observation.get("frame") or {}
            clock = info["clock"]
            value = (observation.get("tick") if clock == "LOGICAL_TICK"
                     else frame.get("logical_sequence") if clock == "LOGICAL_SEQUENCE"
                     else None)
            return {"schema": "zarc.studio-provider-observation/1",
                    "identity": {"session_id": session_id, "run_id": entry["run_id"],
                                 "sequence": entry["sequence"]},
                    "time": {"domain": clock, "value": value,
                             "physical_timing": "NOT ASSERTED",
                             "cross_provider_sync": "NOT ASSERTED"},
                    "origin": info["observation_origin"],
                    "capabilities": deepcopy(info), "state": raw["state"],
                    "progress": {"scope": info["progress_scope"], "state": raw["state"]},
                    "error": deepcopy(entry["error"]), "provider": raw,
                    "acceptance": "NOT RUN"}

    def inventory(self):
        with self._lock:
            return {name: self.observe(name) for name in sorted(self._sessions)}

    def _check(self, entry, operation):
        require(type(operation) is str and operation in OPERATIONS,
                "unknown provider operation")
        require(entry["info"]["operations"][operation],
                "unsupported provider capability: " + operation)
        require(not entry["busy"], "native batch is in progress")

    def operate(self, session_id, operation, arguments=None):
        """Dispatch only enumerated operations; never translate unsupported commands."""
        if arguments is None:
            arguments = {}
        require(type(arguments) is dict, "invalid operation arguments")
        with self._lock:
            entry = self._entry(session_id)
            if operation == "progress":
                require(not arguments, "unexpected operation arguments")
                return self.observe(session_id)
            self._check(entry, operation)
            provider = entry["provider"]
            if operation == "restart":
                require(entry["snapshot"]["state"] != "RUNNING",
                        "stop step-wise execution before restart")
                require(set(arguments) == {"configuration"}, "restart needs fresh configuration")
                config = deepcopy(entry["config"])
                config["configuration"] = deepcopy(arguments["configuration"])
                # Native outputs must not overwrite previous execution evidence.
                if entry["info"]["batch"]:
                    from pathlib import Path
                    key = "output" if config["mode"] == "qemu-native" else "output_dir"
                    require(type(config["configuration"]) is dict and key in config["configuration"],
                            "restart requires a new native output path")
                    old = Path(entry["config"]["configuration"][key]).resolve()
                    new = Path(config["configuration"][key]).resolve()
                    require(new != old and not new.exists(), "restart requires a new native output path")
                candidate, info = admit(config)
                entry.update(provider=candidate, info=info, config=config, run_id=uuid4().hex,
                             sequence=0, error=None, snapshot=candidate.observe())
                return self.observe(session_id)
            if operation == "run_batch":
                require(not arguments and entry["snapshot"]["state"] == "CONFIGURED",
                        "native batch requires a fresh configuration")
                entry["busy"] = True
                entry["sequence"] += 1
            else:
                if operation == "schedule":
                    require(set(arguments) == {"tick", "ecu", "port", "value"},
                            "invalid stimulus arguments")
                    provider.schedule(**arguments)
                else:
                    require(not arguments, "unexpected operation arguments")
                    # All remaining admitted operations are fixed step-wise methods.
                    {"start": provider.start, "stop": provider.stop,
                     "step": provider.step, "reset": provider.reset}[operation]()
                entry["snapshot"] = provider.observe()
                if operation == "reset":
                    entry.update(run_id=uuid4().hex, sequence=0, error=None)
                else:
                    entry["sequence"] += 1
                return self.observe(session_id)
        try:
            provider.run_batch()
        except BaseException as exc:
            with self._lock:
                entry["snapshot"] = provider.observe()
                entry["busy"] = False
                entry["sequence"] += 1
                entry["error"] = {"type": type(exc).__name__, "recovery": "FRESH_CONFIGURATION"}
            raise
        with self._lock:
            entry["snapshot"] = provider.observe()
            entry["busy"] = False
            entry["sequence"] += 1
            return self.observe(session_id)

    def remove(self, session_id):
        with self._lock:
            entry = self._entry(session_id)
            require(not entry["busy"] and entry["snapshot"]["state"] != "RUNNING",
                    "stop before removing provider")
            del self._sessions[session_id]


def verify_logical_replay(config, events):
    """Repeat an admitted logical run; compare actual ordered observations.

    Never asserts native repeatability, time equivalence or source authenticity.
    """
    require(type(config) is dict and config.get("mode") in ("functional", "recorded"),
            "logical replay requires functional or recorded mode")
    require(type(events) is list and len(events) <= 1024, "invalid event inventory")
    require(config["mode"] == "functional" or not events, "recorded stimulus unsupported")
    traces = []
    for _ in range(2):
        provider, _info = admit(config)
        for event in events:
            require(type(event) is dict and set(event) == {"tick", "ecu", "port", "value"},
                    "invalid replay event")
            provider.schedule(**event)
        initial = provider.start()["provider_observation"]
        trace = []
        steps = len({event["tick"] for event in events}) if config["mode"] == "functional" else 3
        for _ in range(steps):
            trace.append(provider.step()["step_result"])
        if provider.observe()["state"] == "RUNNING":
            provider.stop()
        traces.append({"initial": initial, "steps": trace,
                       "final": provider.observe()["provider_observation"]})
    require(traces[0] == traces[1], "logical replay mismatch")
    return {"schema": "zarc.studio-logical-replay/1",
            "mode": config["mode"], "logical_replay": "MATCH",
            "trace": traces[0], "trace_sha256": sha256_object(traces[0]),
            "native_execution": "NOT RUN", "physical_timing": "NOT ASSERTED",
            "acceptance": "NOT RUN"}
