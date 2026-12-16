# SPDX-License-Identifier: Apache-2.0
"""Derive a bounded live view of the virtual vehicle from its running trace.

The virtual lab writes one JSON line per logical grant. This module turns the
newest complete line into a flat, range-checked display record plus a short
list of observable events: traction admitted, supply available or lost, brake
applied or released, a window moving, a network link going down or up.

It is a display derivative and nothing more. It never advances the model,
never writes the trace, and never upgrades a status: the MODEL_ONLY scope and
NOT RUN acceptance of the campaign are carried through unchanged, so an
illustration of live state can never be mistaken for verification evidence.

Product snapshot export: python -m vehicle_observations --trace TRACE.jsonl --snapshot SNAPSHOT.json
      then open http://127.0.0.1:8767/live
"""
from threading import Lock

WINDOWS = ("window_fl", "window_fr", "window_rl", "window_rr")
LIGHTS = tuple(f"light_{index}" for index in range(1, 9))
LINKS = ("NET-CANFD-001", "NET-CANFD-002", "NET-ETH-001", "NET-FR-001", "NET-LIN-001")
MODES = ("OFF", "STARTING", "ACTIVE", "SLEEP", "BROWNOUT")
ROLE_MODES = ("HOLD", "READY", "DEGRADED")
SCOPE = "MODEL_ONLY"
ACCEPTANCE = "NOT RUN"


class ViewError(ValueError):
    """A trace record does not carry the fields the live view requires."""


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ViewError(label)
    return value


def _boolean(value, label):
    if type(value) is not bool:
        raise ViewError(label)
    return value


def _record(value, keys, label):
    if type(value) is not dict or not set(keys) <= set(value):
        raise ViewError(label)
    return value


def _permille(value, label):
    return _integer(value, 0, 1000, label)


def signals(snapshot):
    """Flatten one retained snapshot into the live display record.

    Only the declared subset of model fields is read; a field this view does
    not display is ignored rather than rejected, so a model addition does not
    silently blank the display. Anything this view does read is range-checked.
    """
    if type(snapshot) is not dict:
        raise ViewError("snapshot")
    capture = snapshot.get("capture")
    if type(capture) is not str or not capture:
        raise ViewError("capture")
    if capture != "AVAILABLE":
        return {"available": False, "capture": capture, "scope": SCOPE,
                "acceptance": ACCEPTANCE}
    grant = _integer(snapshot.get("last_grant"), 1, 2**31 - 1, "grant")
    model = snapshot.get("model")
    if type(model) is not dict or model.get("scope") != SCOPE:
        raise ViewError("model scope")
    logical_ms = _integer(model.get("logical_ms"), 1, 2**31 - 1, "logical_ms")
    if logical_ms != grant * 100:
        raise ViewError("model logical grant mismatch")

    vehicle = _record(model.get("vehicle"), ("plant", "domain", "actuators",
                                            "auxiliary_plant"), "vehicle")
    plant = _record(vehicle["plant"], ("soc_permille", "terminal_mv", "current_ma",
                                      "speed_mm_s", "distance_mm", "traction_admitted",
                                      "auxiliary_powered"), "plant")
    domain = _record(vehicle["domain"], ("mode", "ready"), "domain")
    actuators = _record(vehicle["actuators"], ("brake", "drive"), "actuators")
    drive = _record(actuators["drive"], ("position",), "drive actuator")
    brake = _record(actuators["brake"], ("position",), "brake actuator")
    auxiliary = _record(vehicle["auxiliary_plant"], ("position_permille", "light_duty",
                                                    "fan_rpm", "temperature_dc",
                                                    "supply_available"), "auxiliary plant")
    windows = _record(auxiliary["position_permille"], WINDOWS, "window positions")
    lights = _record(auxiliary["light_duty"], LIGHTS, "light duty")
    fans = _record(auxiliary["fan_rpm"], ("fan_front", "fan_rear"), "fan speed")
    temperatures = _record(auxiliary["temperature_dc"],
                           ("ambient", "front", "rear", "battery"), "temperature")
    networks = _record(model.get("networks"), ("availability", "time_quality", "lin"),
                       "networks")
    availability = _record(networks["availability"], LINKS, "link availability")
    line = _record(networks["lin"], ("status",), "lin")
    mode = domain["mode"]
    if mode not in MODES:
        raise ViewError("power domain mode")

    return {
        "available": True, "capture": capture, "scope": SCOPE, "acceptance": ACCEPTANCE,
        "grant": grant, "logical_ms": logical_ms,
        "vehicle": {
            "speed_mm_s": _integer(plant["speed_mm_s"], 0, 2**32 - 1, "speed"),
            "distance_mm": _integer(plant["distance_mm"], 0, 2**53, "distance"),
            "soc_permille": _permille(plant["soc_permille"], "state of charge"),
            "terminal_mv": _integer(plant["terminal_mv"], 0, 100000, "terminal voltage"),
            "current_ma": _integer(plant["current_ma"], 0, 1000000, "current"),
            "traction_admitted": _boolean(plant["traction_admitted"], "traction"),
            "auxiliary_powered": _boolean(plant["auxiliary_powered"], "supply"),
            "mode": mode,
            "ready": _boolean(domain["ready"], "domain readiness"),
            "drive_permille": _permille(drive["position"], "drive"),
            "brake_permille": _permille(brake["position"], "brake"),
        },
        "windows": {name: _permille(windows[name], name) for name in WINDOWS},
        "lights": {name: _permille(lights[name], name) for name in LIGHTS},
        "fans": {name: _integer(fans[name], 0, 100000, name) for name in fans},
        "temperature_dc": {name: _integer(temperatures[name], -400, 850, name)
                           for name in ("ambient", "front", "rear", "battery")},
        "supply_available": _boolean(auxiliary["supply_available"], "supply flag"),
        "links": {name: _boolean(availability[name], name) for name in LINKS},
        "time_quality": str(networks["time_quality"]),
        "lin_status": str(line["status"]),
        "roles": _roles(snapshot.get("native_roles")),
    }


def _roles(native):
    if native is None:
        return {}
    if type(native) is not dict:
        raise ViewError("native roles")
    result = {}
    for role, state in native.items():
        if type(role) is not str or not role.isascii() or not role.islower() or not role.isalpha():
            raise ViewError("role name")
        if type(state) is not dict or state.get("mode") not in ROLE_MODES:
            raise ViewError(role + " mode")
        metrics = _record(state.get("metrics"), ("uptime_ms", "elapsed_cycles",
                                                "stack_free_bytes"), role + " metrics")
        result[role] = {
            "mode": state["mode"],
            "request": _boolean(state.get("request"), role + " request"),
            "eligible": _boolean(state.get("eligible"), role + " eligibility"),
            "accepted": _boolean(state.get("accepted"), role + " acceptance"),
            "uptime_ms": _integer(metrics["uptime_ms"], 0, 2**53, role + " uptime"),
            "elapsed_cycles": _integer(metrics["elapsed_cycles"], 0, 2**53, role + " cycles"),
            "stack_free_bytes": _integer(metrics["stack_free_bytes"], 0, 2**31, role + " stack"),
        }
    return result


def events(current, previous):
    """Name what an observer can see change between two display records.

    The order is fixed so a log built from these events is reproducible.
    """
    if not current.get("available"):
        return []
    entries = []

    def note(kind, text):
        entries.append({"grant": current["grant"], "kind": kind,
                        "text": f"grant {current['grant']}: {text}"})

    if not previous or not previous.get("available"):
        note("capture", "first observation of this capture")
        return entries

    now, before = current["vehicle"], previous["vehicle"]
    if now["traction_admitted"] != before["traction_admitted"]:
        note("traction", "traction admitted" if now["traction_admitted"]
             else "traction inhibited")
    # The gated supply is the meaningful one: the plant can hold terminal
    # voltage while the power domain is still OFF or STARTING, and no load is
    # powered in that state.
    if current["supply_available"] != previous["supply_available"]:
        note("supply", "supply available" if current["supply_available"] else "supply lost")
    if now["brake_permille"] and not before["brake_permille"]:
        note("brake", f"brake applied ({now['brake_permille']} permille)")
    elif before["brake_permille"] and not now["brake_permille"]:
        note("brake", "brake released")
    for name in WINDOWS:
        if current["windows"][name] != previous["windows"][name]:
            note("window", f"{name} {previous['windows'][name]} -> "
                           f"{current['windows'][name]} permille")
    for name in LINKS:
        if current["links"][name] != previous["links"][name]:
            note("link", f"{name} {'up' if current['links'][name] else 'down'}")
    return entries


class LiveView:
    """Retain the last derived grant so repeated polls do not repeat events."""

    def __init__(self):
        self._lock = Lock()
        self._grant = None
        self._previous = None
        self._events = []

    def observe(self, snapshot):
        try:
            current = signals(snapshot)
        except ViewError:
            current = {"available": False, "capture": "INVALID_RECORD",
                       "scope": SCOPE, "acceptance": ACCEPTANCE}
        with self._lock:
            if not current["available"]:
                self._grant, self._previous, self._events = None, None, []
                return {"signals": current, "events": []}
            if current["grant"] != self._grant:
                self._events = events(current, self._previous)
                self._grant, self._previous = current["grant"], current
            return {"signals": current, "events": list(self._events)}
