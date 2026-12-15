# SPDX-License-Identifier: Apache-2.0
"""Read-only VHAL provider boundary for explicitly selected float and power properties."""
from copy import deepcopy
import re

from engineering.local_exchange.serialization import sha256_object
from .vhal_observation import AOSP_TAG, PROPERTIES, inspect_observation
from .vhal_stream import inspect_stream
from .vhal_power import POWER_REQUEST, POWER_REPORT, PROPERTIES as POWER_PROPERTIES, inspect_power, project_readiness


class ReadOnlyVhalSession:
    """Single-owner polling adapter for a caller-supplied read-only provider.

    A provider supplies open(), read(property_id), close() and a stable identity.
    This adapter owns no Android service permissions or Binder implementation.
    The caller owns provider authentication, clock identity and actual lifecycle.
    """
    def __init__(self, provider, *, manifest, expected_manifest_sha256):
        if (not isinstance(manifest, dict) or set(manifest) !=
                {"schema", "release", "provider", "interface_revision", "properties", "max_age_ns"}
                or manifest["schema"] not in ("zarc.vhal-read-session/1", "zarc.vhal-read-session/2") or manifest["release"] != AOSP_TAG
                or not isinstance(expected_manifest_sha256, str)
                or re.fullmatch(r"[0-9a-f]{64}", expected_manifest_sha256) is None
                or sha256_object(manifest) != expected_manifest_sha256):
            raise ValueError("invalid or unpinned VHAL manifest")
        for field in ("provider", "interface_revision"):
            value = manifest[field]
            if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
                raise ValueError("invalid provider identity")
        selected = manifest["properties"]
        power_enabled = manifest["schema"] == "zarc.vhal-read-session/2"
        admitted = {**PROPERTIES, **POWER_PROPERTIES} if power_enabled else PROPERTIES
        if (not isinstance(selected, list) or not 1 <= len(selected) <= len(admitted)
                or any(type(p) is not int or p not in admitted for p in selected)
                or len(set(selected)) != len(selected)
                or (power_enabled and not {POWER_REQUEST, POWER_REPORT} <= set(selected))
                or type(manifest["max_age_ns"]) is not int
                or not 0 <= manifest["max_age_ns"] < 2**63):
            raise ValueError("invalid selected VHAL inventory")
        if (getattr(provider, "identity", None) != manifest["provider"]
                or getattr(provider, "interface_revision", None) != manifest["interface_revision"]
                or any(not callable(getattr(provider, k, None)) for k in ("open", "read", "close"))):
            raise ValueError("provider identity or read-only interface mismatch")
        self._power_enabled = power_enabled
        self._provider = provider
        self._manifest = deepcopy(manifest)
        self._pin = expected_manifest_sha256
        self._state = "CLOSED"
        self._epoch = None
        self._used_epochs = set()
        self._last = {}
        self._clock = None

    def open(self, epoch):
        if (self._state != "CLOSED" or not isinstance(epoch, str)
                or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", epoch) is None
                or epoch in self._used_epochs or len(self._used_epochs) >= 256):
            raise ValueError("invalid lifecycle transition or reused epoch")
        # A failed opening may have acquired resources: require explicit close.
        self._state = "CLEANUP_REQUIRED"
        self._used_epochs.add(epoch)
        if self._provider.open() is not True:
            raise ValueError("provider opening unavailable")
        self._epoch = epoch
        self._clock = None
        self._last = {}
        self._state = "OPEN"

    def close(self):
        if self._state == "CLOSED":
            return
        self._state = "CLEANUP_REQUIRED"
        self._last = {}
        if self._provider.close() is not True:
            raise ValueError("provider cleanup unavailable")
        self._state = "CLOSED"
        self._epoch = None
        self._clock = None

    def poll(self, now_ns, *, controller_ready=False):
        if (self._state != "OPEN" or type(now_ns) is not int or not 0 <= now_ns < 2**63
                or type(controller_ready) is not bool
                or (self._clock is not None and now_ns < self._clock)):
            raise ValueError("session unavailable or invalid clock")
        records, unavailable, power = [], {}, {}
        for prop in self._manifest["properties"]:
            try:
                raw = self._provider.read(prop)
                obs = (inspect_power if prop in POWER_PROPERTIES else inspect_observation)(raw, release=AOSP_TAG)
                if obs["property_id"] != prop or obs["timestamp_ns"] > now_ns:
                    raise ValueError("unexpected property or clock")
                prior = self._last.get(prop)
                if prior is not None and (raw["timestamp_ns"] < prior["timestamp_ns"]
                        or (raw["timestamp_ns"] == prior["timestamp_ns"] and raw != prior)):
                    raise ValueError("regressing or contradictory observation")
            except (OSError, ValueError, TypeError, KeyError):
                # A read the provider cannot serve, or a record the inspectors
                # refuse, is unavailable for this poll rather than a retained
                # healthy value. Any other exception is a defect in this session
                # and is allowed to propagate instead of being reported as an
                # unavailable property.
                unavailable[(POWER_PROPERTIES if prop in POWER_PROPERTIES else PROPERTIES)[prop][0]] = "PROVIDER_READ_UNAVAILABLE"
                continue
            self._last[prop] = deepcopy(raw)
            if prop in POWER_PROPERTIES:
                power[prop] = deepcopy(raw)
            else:
                records.append(deepcopy(raw))
        self._clock = now_ns
        report = inspect_stream(records, release=AOSP_TAG, epoch=self._epoch,
                                now_ns=now_ns, max_age_ns=self._manifest["max_age_ns"])
        selected = {PROPERTIES[p][0] for p in self._manifest["properties"] if p in PROPERTIES}
        report["properties"] = {name: row for name, row in report["properties"].items() if name in selected}
        for name in unavailable:
            if name in report["properties"]:
                report["properties"][name]["status"] = "UNAVAILABLE"
        report.update(schema="zarc.vhal-read-session-report/1", manifest_sha256=self._pin,
                      provider=self._manifest["provider"],
                      interface_revision=self._manifest["interface_revision"],
                      unavailable_reasons=unavailable, lifecycle=self._state,
                      provider_authentication="NOT RUN", native_interoperability="NOT RUN")
        if self._power_enabled:
            report["schema"] = "zarc.vhal-read-session-report/2"
            report["power_readiness"] = project_readiness(
                power.get(POWER_REQUEST), power.get(POWER_REPORT), release=AOSP_TAG,
                now_ns=now_ns, max_age_ns=self._manifest["max_age_ns"],
                controller_ready=controller_ready)
            report["power_observations_sha256"] = sha256_object(
                [power[p] for p in sorted(power)])
        return report
