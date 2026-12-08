"""Read-only UI projection of the admitted multi-ECU capture stream."""
# SPDX-License-Identifier: MIT
from copy import deepcopy

ROLES = ("sensor", "gateway", "body", "observer")


class CaptureView:
    def __init__(self, mode, variant):
        if mode not in ("LIVE_CAPTURE", "RECORDED_REPLAY") or variant not in ("baseline", "revised"):
            raise ValueError("Invalid capture identity")
        self.mode, self.variant, self.state = mode, variant, "PROVISIONAL"
        self.nodes = {role: {"lifecycle": "UNAVAILABLE", "observations": []} for role in ROLES}

    def append(self, row):
        if (self.state != "PROVISIONAL" or type(row) is not dict
                or row.get("schema") != "zarc.multi-ecu-observation/1"
                or row.get("mode") != self.mode or row.get("variant") != self.variant
                or row.get("role") not in ROLES or row.get("quality") != "UNVERIFIED_OBSERVATION"
                or row.get("environment") != "SIL" or row.get("acceptance") != "NOT RUN"
                or row.get("reverse_authority") is not False):
            raise ValueError("Unexpected capture observation identity")
        role = row["role"]
        if row.get("clock_domain") != role + ".device-uptime":
            raise ValueError("Unexpected capture clock domain")
        node = self.nodes[role]
        marker, event = row.get("lifecycle"), row.get("observation")
        current, previous = node["lifecycle"], node["observations"]
        if marker is not None:
            if event is not None:
                raise ValueError("Mixed lifecycle and signal record")
            if marker == "READY" and current == "UNAVAILABLE":
                node["lifecycle"] = marker
            elif (marker == "REJECTED_MALFORMED_FIXTURE" and role == "gateway"
                  and current == "READY" and not previous):
                node["lifecycle"] = marker
            elif marker == "DONE" and len(previous) == 3 and current != "DONE":
                node["lifecycle"] = marker
            else:
                raise ValueError("Unexpected capture lifecycle")
            return
        expected = "REJECTED_MALFORMED_FIXTURE" if role == "gateway" else "READY"
        if (current != expected or type(event) is not dict or set(event) != {
                "role", "sequence", "device_uptime_ms", "button", "duty"}
                or event["role"] != role or type(event["sequence"]) is not int
                or event["sequence"] != len(previous) or len(previous) >= 3
                or type(event["device_uptime_ms"]) is not int
                or not 0 <= event["device_uptime_ms"] <= 0xffffffff
                or (previous and event["device_uptime_ms"] <= previous[-1]["device_uptime_ms"])
                or type(event["button"]) is not bool or type(event["duty"]) is not int
                or not 0 <= event["duty"] <= 100):
            raise ValueError("Invalid capture signal sequence or value")
        previous.append(deepcopy(event))

    def finish(self, success):
        if self.state != "PROVISIONAL" or type(success) is not bool:
            raise ValueError("Invalid capture completion")
        if success and any(node["lifecycle"] != "DONE" for node in self.nodes.values()):
            self.state = "STALE"
            raise ValueError("Incomplete ECU capture")
        self.state = "HISTORICAL" if success else "STALE"

    def snapshot(self):
        return deepcopy({"mode": self.mode, "variant": self.variant,
                         "freshness": self.state, "nodes": self.nodes,
                         "source_authentication": "NOT VERIFIED", "reverse_authority": False,
                         "cross_clock_order": "NOT ASSERTED", "acceptance": "NOT RUN"})
