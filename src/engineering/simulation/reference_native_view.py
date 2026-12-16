"""Adapter from the existing verified four-ECU native evidence package.

Sequence alignment is not synchronized device time; lamp duty is command
visualization only. No live hardware, physical feedback or reverse authority.
"""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from pathlib import Path

from .provider import ROLES, VARIANTS
from .reference_twin import POSITIONS
from .reference_vehicle_view import (geometry_profiles, configured_profiles,
                                     geometry_document, validate_geometry)
from .vehicle_presentation import presentation
from .vehicle_scene import make_scene
from .twin_viewer import recorded_frames


def native_geometry_profiles():
    profile = geometry_profiles()[0]
    parts = [p for p in profile["components"] if p["id"] == "chassis" or p["id"].startswith("wheel:")]

    def part(id_, label, role, field, center, size=(.18, .18, .18), color="#42b9a2"):
        parts.append({"id": id_, "label": label, "role": role, "output_field": field,
                      "center": list(center), "size": list(size), "color": color})

    for role in ROLES:
        part("ecu:" + role, "Recorded " + role, role, "duty" if role == "body" else "button", POSITIONS[role])
    for z, side in ((-.65, "left"), (.65, "right")):
        part("headlamp:" + side, "Low-beam command (not physical feedback): " + side,
             "body", "duty", (2, .5, z), (.1, .15, .3), "#526273")
    reference = {"id": "native-reference", "label": "Native capture illustrative layout", "components": parts}
    extended = deepcopy(reference)
    extended.update(id="native-extended", label="Native capture extended layout")
    for p in extended["components"]:
        for key in ("center", "size"):
            p[key][0] *= 1.25
            p[key][2] *= 1.1
    return [reference, extended]


def _payload(data, variant, run, geometry):
    if (data.get("integrity") != "PASS" or data.get("mode") != "RECORDED_REPLAY"
            or data.get("environment") != "SIL" or data.get("acceptance") != "NOT RUN"):
        raise ValueError("unexpected native evidence scope")
    scene = make_scene(data, variant, run)
    grouped = recorded_frames(scene)
    nodes = data["variants"][variant]["runs"][run]
    frames, comparisons = [], []
    for group in grouped:
        sequence = group["sequence"]
        outputs, expected = {}, {}
        for role in ROLES:
            event = next(e for e in nodes[role]["events"] if e["sequence"] == sequence)
            outputs[role] = {"button": event["button"], "duty": event["duty"],
                             "device_uptime_ms": event["device_uptime_ms"],
                             "clock_domain": role + ".device-uptime",
                             "capture_sha256": nodes[role]["sha256"]}
            active = sequence == 1
            expected[role] = {"button": active, "duty": VARIANTS[variant] if role == "body" and active else 0}
        result = {role: ("MATCH" if all(outputs[role][key] == value for key, value in fields.items())
                         else "MISMATCH") for role, fields in expected.items()}
        frames.append({"sequence": sequence, "end_ms": sequence * 1000, "inputs": {},
                       "outputs": outputs, "observations": group["signals"]})
        comparisons.append({"sequence": sequence, "result": "MATCH" if set(result.values()) == {"MATCH"} else "MISMATCH",
                            "expected_inputs": {}, "expected_outputs": expected, "role_results": result,
                            "basis": "Recorded fixture sequence command oracle; no physical feedback comparison"})
    components = {role: {"source": "VERIFIED_RECORDED_SIL_CAPTURE",
                         "outputs": {"button": "boolean", "duty": "percent (fixture command)",
                                     "device_uptime_ms": "local ms (unsynchronized)",
                                     "clock_domain": "role-local label", "capture_sha256": "digest"}}
                  for role in ROLES}
    return {"schema": "zarc.reference-studio/1", "state": "COMPLETED", "quality": "VERIFIED_RECORDED_ENVELOPE",
            "time_basis": "illustrative display ms (not synchronized device time)",
            "topology": {"networks": [], "routes": []}, "components": components,
            "topology_basis": "RECORDED_FOUR_ECU_FIXTURE", "steps": len(frames), "frames": frames,
            "evidence_sha256": data["manifest_sha256"], "transport_mode": "RECORDED_SIL_NATIVE_ENVELOPE",
            "transport_evidence_sha256": None, "delivery": None, "communication": None,
            "target_execution": "RETAINED_NATIVE_EVIDENCE", "wire_execution": "NOT CLAIMED",
            "reverse_authority": False, "acceptance": "NOT RUN", "conformance": "C0",
            "vehicle_view": {"schema": "zarc.reference-interactive-vehicle/1",
                             "source": "VERIFIED_NATIVE_RECORDING", "reverse_authority": False,
                             "fidelity": {"geometry": "ILLUSTRATIVE_NOT_CAD", "signals": "RECORDED_FIXTURE_COMMANDS",
                                          "physics": "NOT VALIDATED", "environment": "NO SPATIAL ENVIRONMENT MODEL",
                                          "clock": "SEQUENCE_ALIGNED_NOT_SYNCHRONIZED_DEVICE_TIME",
                                          "producer_authentication": "NOT VERIFIED", "acceptance": "NOT RUN"},
                             "models": configured_profiles(native_geometry_profiles(), geometry),
                             "motion": [], "comparisons": comparisons}}


class NativeRecordingProvider:
    def __init__(self, bundle, expected_sha256, variant, run, *, geometry=None):
        data = presentation(Path(bundle), expected_sha256)
        if geometry is not None:
            geometry = validate_geometry(geometry_document(geometry), native_geometry_profiles()[0])
        self._state = _payload(data, variant, run, geometry)

    def snapshot(self):
        return deepcopy(self._state)
