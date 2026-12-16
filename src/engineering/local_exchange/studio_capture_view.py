"""Read-only UI projection of the admitted multi-ECU capture stream."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy

ROLES = ("sensor", "gateway", "body", "observer")


class CaptureView:
    def __init__(self, mode, variant):
        if mode not in ("LIVE_CAPTURE", "RECORDED_REPLAY") or variant not in ("baseline", "revised"):
            raise ValueError("Invalid capture identity")
        self.mode, self.variant, self.state = mode, variant, "PROVISIONAL"
        self._timeline = []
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
            self._timeline.append(self._timeline_record(row))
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
        self._timeline.append(self._timeline_record(row))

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


    @staticmethod
    def _timeline_record(row):
        return {key: deepcopy(row.get(key)) for key in (
            "schema", "mode", "variant", "role", "quality", "environment",
            "acceptance", "reverse_authority", "clock_domain", "lifecycle", "observation")}

    def timeline(self, *, role=None, signal=None, start_ms=None, end_ms=None):
        """Return bounded, read-only observations in stream arrival order.

        Device uptime filters operate only within an explicitly selected role.
        Lifecycle markers have no device timestamp and are never interpolated.
        """
        if role is not None and role not in ROLES:
            raise ValueError("Invalid capture role")
        if signal is not None and signal not in ("button", "duty"):
            raise ValueError("Invalid capture signal")
        for bound in (start_ms, end_ms):
            if bound is not None and (type(bound) is not int or not 0 <= bound <= 0xffffffff):
                raise ValueError("Invalid device uptime bound")
        if ((start_ms is not None or end_ms is not None) and role is None
                or start_ms is not None and end_ms is not None and start_ms > end_ms):
            raise ValueError("Invalid capture clock filter")
        result = []
        for ordinal, row in enumerate(self._timeline):
            if role is not None and row["role"] != role:
                continue
            event = row["observation"]
            if event is None:
                if signal is not None or start_ms is not None or end_ms is not None:
                    continue
            else:
                time = event["device_uptime_ms"]
                if start_ms is not None and time < start_ms or end_ms is not None and time > end_ms:
                    continue
                if signal is not None:
                    event = {key: event[key] for key in ("role", "sequence", "device_uptime_ms", signal)}
            result.append(dict(row, arrival_ordinal=ordinal, observation=event))
        return deepcopy(result)

    def signal_series(self, role, signals=("button", "duty"), *, start_ms=None, end_ms=None):
        """Project the selected signals onto one device's own uptime clock."""
        if (role not in ROLES or type(signals) not in (tuple, list) or not signals
                or any(name not in ("button", "duty") for name in signals)
                or len(set(signals)) != len(signals)):
            raise ValueError("Invalid signal selection")
        rows = self.timeline(role=role, start_ms=start_ms, end_ms=end_ms)
        return {
            "role": role, "clock_domain": role + ".device-uptime",
            "mode": self.mode, "variant": self.variant, "freshness": self.state,
            "cross_clock_order": "NOT ASSERTED", "source_authentication": "NOT VERIFIED",
            "reverse_authority": False, "acceptance": "NOT RUN",
            "series": [{
                "signal": name, "unit": "boolean" if name == "button" else "%",
                "points": [{"device_uptime_ms": row["observation"]["device_uptime_ms"],
                            "sequence": row["observation"]["sequence"],
                            "value": row["observation"][name]}
                           for row in rows if row["observation"] is not None],
            } for name in signals],
        }

    def compare_recording(self, other, role, signals=("button", "duty")):
        """Return two completed recordings without claiming cross-run alignment."""
        if (not isinstance(other, CaptureView) or other is self
                or self.state != "HISTORICAL" or other.state != "HISTORICAL"):
            raise ValueError("Two distinct completed recordings are required")
        return {"alignment": "NOT ASSERTED", "acceptance": "NOT RUN",
                "recordings": [self.signal_series(role, signals), other.signal_series(role, signals)]}

    def retention(self):
        """Describe the fixed fixture inventory; no silent truncation or eviction."""
        return {"retained_records": len(self._timeline), "maximum_records": 21,
                "policy": "FIXED_FIXTURE_REJECT_EXCESS", "freshness": self.state}
