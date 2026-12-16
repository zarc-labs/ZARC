# SPDX-License-Identifier: Apache-2.0
"""Selected read-only Android power/readiness observation (HOST-004).

No permission to set power properties is granted. A power request or Android
report alone is not proof of ZARC controller readiness.
"""
from .vhal_observation import AOSP_TAG

POWER_REQUEST = 0x11410A00
POWER_REPORT = 0x11410A01
# Selected subset; all other values are explicitly unsupported.
REQUEST = {0: "ON", 1: "SHUTDOWN_PREPARE", 2: "CANCEL_SHUTDOWN"}
REPORT = {1: "WAIT_FOR_VHAL", 6: "ON"}
PROPERTIES = {
    POWER_REQUEST: ("AP_POWER_STATE_REQ", "READ", REQUEST),
    POWER_REPORT: ("AP_POWER_STATE_REPORT", "READ_WRITE", REPORT),
}


def _time(value):
    return type(value) is int and 0 <= value < 2**63


def inspect_power(record, *, release):
    if release != AOSP_TAG:
        raise ValueError("unadmitted AAOS release")
    if not isinstance(record, dict) or set(record) != {
            "prop", "area_id", "timestamp_ns", "status", "int32_values"}:
        raise ValueError("invalid power record")
    prop = record["prop"]
    if type(prop) is not int or prop not in PROPERTIES:
        raise ValueError("unsupported power property")
    if type(record["area_id"]) is not int or record["area_id"] != 0:
        raise ValueError("expected global power property")
    if not _time(record["timestamp_ns"]):
        raise ValueError("invalid elapsed realtime timestamp")
    status = record["status"]
    if status not in ("AVAILABLE", "UNAVAILABLE", "ERROR"):
        raise ValueError("unsupported availability")
    values = record["int32_values"]
    if not isinstance(values, list):
        raise ValueError("invalid value vector")
    name, access, states = PROPERTIES[prop]
    state, parameter = None, None
    if status == "AVAILABLE":
        if (len(values) != 2 or any(type(x) is not int or not -2**31 <= x < 2**31 for x in values)
                or values[0] not in states):
            raise ValueError("unsupported power state")
        state, parameter = states[values[0]], values[1]
        # Selected non-transition states do not carry a parameter.
        if state != "SHUTDOWN_PREPARE" and parameter != 0:
            raise ValueError("unexpected power parameter")
        # Retain the shutdown parameter, but never use it to initiate an action.
    elif values:
        raise ValueError("unavailable power record cannot carry local values")
    return {"property_id": prop, "property": name, "declared_vhal_access": access,
            "zarc_access": "READ_ONLY", "state": state, "parameter": parameter,
            "status": status, "timestamp_ns": record["timestamp_ns"],
            "release": release, "control_authority": False}


def project_readiness(request, report, *, release, now_ns, max_age_ns,
                      controller_ready):
    """Combine fresh independent power observations with local readiness.

    Input timestamps must use the same elapsed realtime clock. A caller owns
    the provenance and epoch. Returned readiness is observational only.
    """
    if (release != AOSP_TAG or not _time(now_ns) or not _time(max_age_ns)
            or type(controller_ready) is not bool):
        raise ValueError("invalid readiness inputs")
    results = {}
    for prop, record in ((POWER_REQUEST, request), (POWER_REPORT, report)):
        if record is None:
            results[prop] = None
            continue
        row = inspect_power(record, release=release)
        if row["property_id"] != prop or row["timestamp_ns"] > now_ns:
            raise ValueError("power source or clock mismatch")
        if now_ns - row["timestamp_ns"] > max_age_ns:
            row.update(status="UNAVAILABLE", state=None, parameter=None)
        results[prop] = row
    available = all(row is not None and row["status"] == "AVAILABLE"
                    for row in results.values())
    ready = bool(available and controller_ready and
                 all(row["state"] == "ON" for row in results.values()))
    return {"ready": ready, "status": "AVAILABLE" if available else "UNAVAILABLE",
            "power_request": results[POWER_REQUEST], "power_report": results[POWER_REPORT],
            "controller_ready": controller_ready, "control_authority": False,
            "native_interoperability": "NOT RUN"}
