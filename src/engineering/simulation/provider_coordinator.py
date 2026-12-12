"""WP05: bounded independent provider coordination, without a shared native clock."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
from threading import RLock
from uuid import uuid4

from ._utilities import require
from .provider_session import ProviderSession
from .native_progress import observe_progress
from . import qemu_control
from engineering.local_exchange.serialization import sha256_object

SCHEMA = "zarc.studio-provider-config/1"
MAX_SESSIONS = 32
OPERATIONS = ("start", "stop", "step", "schedule", "reset", "restart",
              "run_batch", "progress", "pause", "resume", "native_stimulus",
              "cross_provider_sync", "physical_timing")


def capabilities(mode):
    base = ProviderSession.capabilities()
    base["combined-native"] = {
        "clock": "COORDINATED_GRANT_NS", "step": False, "stimulus": False, "batch": True,
        "observation_origin": "NATIVE_BATCH", "fidelity": "selected native scalar exchange",
        "device_coverage": ["Renode CAN", "SIL Kit coordinated grants", "QEMU guest application"],
        "limitations": ["fixed native scenario", "isolated provisioned POSIX host required",
                        "QEMU guest time is not emulator time", "no physical timing"]}
    require(type(mode) is str and mode in base, "unsupported provider mode")
    info = base[mode]
    step, batch = info["step"], info["batch"]
    info["operations"] = dict.fromkeys(OPERATIONS, False)
    info["operations"].update(start=step, stop=step, step=step,
                              schedule=info["stimulus"], reset=step or batch,
                              restart=True, run_batch=batch, progress=True,
                              cross_provider_sync=mode == "combined-native")
    # Stage boundaries come from the runner, not simulated-time estimates.
    info["progress_scope"] = "NATIVE_RUNNER_STAGE" if batch else "LOGICAL_OBSERVATION"
    info["native_stimulus_scope"] = "PRE_RUN_VARIANT" if mode == "renode-native" else "UNSUPPORTED"
    info["operations"]["native_stimulus"] = mode == "renode-native"
    control = mode == "qemu-native" and qemu_control.available()
    info["operations"].update(pause=control, resume=control)
    info["pause_resume_scope"] = "QMP_LOCAL_VM" if control else "UNSUPPORTED"
    info["reset_scope"] = "FRESH_NATIVE_RUN" if batch else "STEP_SESSION"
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
    # The normal batch is unchanged. Explicit control negotiation starts QEMU
    # paused and requires an owner resume within the bounded fixture timeout.
    control = info["operations"]["pause"] and bool({"pause", "resume"} & set(config["required"]))
    info["operations"].update(pause=control, resume=control)
    info["pause_resume_scope"] = "QMP_LOCAL_VM" if control else "NOT ENABLED"
    if config["mode"] == "combined-native":
        from .combined_native_campaign import CombinedSession
        provider = CombinedSession(config["configuration"])
    else:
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
                "error": None, "stage": None, "last_work_stage": None, "endpoint": None, "vm_state": None,
                "snapshot": provider.observe()}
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
                raw["state"] = ("PAUSED" if entry["vm_state"] == "PAUSED" else
                                "CONTROL_UNKNOWN" if entry["vm_state"] == "UNKNOWN" else "RUNNING")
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
                             "cross_provider_sync": ("SELECTED_NATIVE_SCALAR_EXCHANGE" if
                                 raw["state"] == "COMPLETED" and info["operations"]["cross_provider_sync"]
                                 else "NOT ASSERTED")},
                    "origin": info["observation_origin"],
                    "capabilities": deepcopy(info), "state": raw["state"],
                    "progress": {"scope": info["progress_scope"], "state": raw["state"],
                                 "stage": entry["stage"], "native_vm_state": entry["vm_state"]},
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
            if operation in ("pause", "resume"):
                require(not arguments and entry["info"]["operations"][operation]
                        and entry["busy"] and entry["endpoint"] is not None,
                        "native QMP control not admitted at this stage")
                try:
                    entry["vm_state"] = qemu_control.change(entry["endpoint"], operation)
                except (OSError, ValueError):
                    entry["vm_state"] = "UNKNOWN"
                    entry["sequence"] += 1
                    raise
                entry["sequence"] += 1
                return self.observe(session_id)
            self._check(entry, operation)
            provider = entry["provider"]
            if operation == "restart" or (operation == "reset" and entry["info"]["batch"]):
                require(entry["snapshot"]["state"] != "RUNNING",
                        "stop step-wise execution before restart")
                config = deepcopy(entry["config"])
                if operation == "reset":
                    require(set(arguments) == {"output"}, "native reset requires a fresh output")
                    key = "output_dir" if config["mode"] == "renode-native" else "output"
                    config["configuration"][key] = arguments["output"]
                else:
                    require(set(arguments) == {"configuration"}, "restart needs fresh configuration")
                    config["configuration"] = deepcopy(arguments["configuration"])
                # Native outputs must not overwrite previous execution evidence.
                if entry["info"]["batch"]:
                    from pathlib import Path
                    key = "output_dir" if config["mode"] == "renode-native" else "output"
                    require(type(config["configuration"]) is dict and key in config["configuration"],
                            "restart requires a new native output path")
                    old = Path(entry["config"]["configuration"][key]).resolve()
                    new_value = config["configuration"][key]
                    require(isinstance(new_value, (str, Path)) and bool(str(new_value)), "invalid native output")
                    new = Path(new_value).resolve()
                    require(new != old and old not in new.parents and new not in old.parents
                            and not new.exists(), "restart requires a new native output path")
                candidate, info = admit(config)
                entry.update(provider=candidate, info=info, config=config, run_id=uuid4().hex,
                             sequence=0, error=None, stage=None, last_work_stage=None, endpoint=None,
                             vm_state=None, snapshot=candidate.observe())
                return self.observe(session_id)
            if operation == "native_stimulus":
                require(entry["snapshot"]["state"] == "CONFIGURED" and set(arguments) == {"variant"},
                        "native stimulus is a pre-run fixture variant only")
                config = deepcopy(entry["config"])
                config["configuration"]["variant"] = arguments["variant"]
                candidate, info = admit(config)
                entry.update(provider=candidate, info=info, config=config,
                             snapshot=candidate.observe(), sequence=entry["sequence"] + 1)
                return self.observe(session_id)
            if operation in ("run_batch", "cross_provider_sync"):
                require(not arguments and entry["snapshot"]["state"] == "CONFIGURED",
                        "native batch requires a fresh configuration")
                entry["busy"] = True
                entry["stage"] = entry["last_work_stage"] = "STARTING"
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
        def on_stage(name):
            with self._lock:
                entry["stage"] = name
                if not name.startswith("CLEANUP"):
                    entry["last_work_stage"] = name
                entry["sequence"] += 1

        def on_control(endpoint):
            with self._lock:
                entry["endpoint"] = endpoint
                entry["vm_state"] = None
                entry["sequence"] += 1

        try:
            with observe_progress(on_stage, on_control if entry["info"]["operations"]["pause"] else None):
                provider.run_batch()
        except BaseException as exc:
            with self._lock:
                entry["snapshot"] = provider.observe()
                entry["busy"] = False
                entry["endpoint"] = entry["vm_state"] = None
                entry["sequence"] += 1
                entry["error"] = {"type": type(exc).__name__, "stage": entry["stage"],
                                  "last_work_stage": entry["last_work_stage"],
                                  "provider": entry["config"]["mode"],
                                  "recovery": "FRESH_CONFIGURATION"}
            raise
        with self._lock:
            entry["snapshot"] = provider.observe()
            entry["busy"] = False
            entry["endpoint"] = entry["vm_state"] = None
            entry["stage"] = "COMPLETED"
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
            result = provider.step()["step_result"]
            if config["mode"] == "functional":
                trace.append({"tick": result["observation"]["tick"], "applied": result["applied"]})
            else:
                trace.append(result["frame"])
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


def verify_native_replay(first, second):
    """Compare two actual native batches with matching configuration and firmware.

    Output directories must be distinct; each runner retains its own evidence.
    Only logical equality is asserted, never exact time or physical equivalence.
    """
    from pathlib import Path
    from .provider import compare_replays

    require(type(first) is dict and type(second) is dict
            and first.get("mode") == second.get("mode")
            and first.get("mode") in ("renode-native", "qemu-native"),
            "matching native provider modes required")
    mode = first["mode"]
    require(not any(op in config.get("required", []) for config in (first, second)
                    for op in ("pause", "resume")), "unattended replay does not admit interactive control")
    key = "output" if mode == "qemu-native" else "output_dir"
    a, b = deepcopy(first), deepcopy(second)
    require(type(a.get("configuration")) is dict and type(b.get("configuration")) is dict
            and key in a["configuration"] and key in b["configuration"], "missing output paths")
    out_a = Path(a["configuration"].pop(key)).resolve()
    out_b = Path(b["configuration"].pop(key)).resolve()
    require(out_a != out_b and out_a not in out_b.parents and out_b not in out_a.parents
            and not out_a.exists() and not out_b.exists(), "distinct fresh output directories required")
    require(a == b, "native replay configurations differ")
    sessions = [admit(config)[0] for config in (first, second)]
    reports = [session.run_batch()["batch_report"] for session in sessions]
    left, right = reports
    if mode == "qemu-native":
        identity = ("provider", "source_commit", "zephyr_commit", "sdk_version",
                    "qemu_sha256", "board", "elf_sha256")
        require(all(k in left and k in right and left[k] == right[k] for k in identity),
                "native replay identity mismatch")
        require(left.get("native_result") == right.get("native_result") == "PASS",
                "QEMU execution did not pass")
        require(left.get("observations") is not None
                and left["observations"] == right.get("observations"), "native logical mismatch")
        comparison = left["observations"]
    else:
        identity = ("provider", "scenario", "variant", "firmware")
        require(all(k in left and k in right and left[k] == right[k] for k in identity),
                "native replay identity mismatch")
        require(left.get("replay", {}).get("logical_state") == right.get("replay", {}).get("logical_state") == "MATCH",
                "Renode internal replay did not match")
        comparison = compare_replays(left["observations"]["a"], right["observations"]["a"])
    return {"schema": "zarc.studio-native-replay/1", "mode": mode,
            "logical_replay": "MATCH", "comparison": comparison,
            "report_sha256": [sha256_object(report) for report in reports],
            "outputs": [str(out_a), str(out_b)], "exact_timing": "NOT ASSERTED",
            "physical_timing": "NOT ASSERTED", "acceptance": "NOT RUN"}
