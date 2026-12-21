# SPDX-License-Identifier: Apache-2.0
"""Bounded external-monitor status reference (ZARC-ASR-013).

Reports valid status for allocated external safety monitors (PMIC, clock,
voltage, thermal) while explicitly preserving, never replacing, their independent
hardware protection responsibilities. The reference is synthetic: it reads no
real sensor, assumes no hardware protection and grants no authority. Reviewed
ownership and approved bench status fixtures remain external obligations.
"""
from engineering.services.composition import is_valid_identifier, validate_exact_fields


class MonitorStatusRejection(ValueError):
    """Refusal tied to the declared monitor constraint, not product authority."""


MONITOR_FIELDS = ("kind", "owner")
MONITOR_KINDS = ("pmic", "clock", "voltage", "thermal")
STATUSES = ("VALID", "INVALID", "UNAVAILABLE")
MAX_MONITORS = 64


class ExternalMonitorStatus:
    """Owner-gated monitor status reporting that never assumes hardware protection."""

    def __init__(self, *, owner, monitors):
        if not is_valid_identifier(owner):
            raise MonitorStatusRejection("owner must be a valid identifier")
        if type(monitors) is not dict or not monitors or len(monitors) > MAX_MONITORS:
            raise MonitorStatusRejection("monitors must be a bounded non-empty mapping")
        self._monitors = {}
        for monitor_id, declaration in monitors.items():
            if not is_valid_identifier(monitor_id):
                raise MonitorStatusRejection("monitor identifier must be valid")
            try:
                validate_exact_fields(declaration, MONITOR_FIELDS, source="monitor")
            except ValueError as rejection:
                raise MonitorStatusRejection(str(rejection))
            if declaration["kind"] not in MONITOR_KINDS:
                raise MonitorStatusRejection("unknown monitor kind")
            if not is_valid_identifier(declaration["owner"]):
                raise MonitorStatusRejection("monitor owner must be a valid identifier")
            self._monitors[monitor_id] = dict(declaration)
        self._owner = owner
        self._status = {}
        self._refused = 0

    def _refuse(self, reason):
        self._refused += 1
        raise MonitorStatusRejection(reason)

    def report_status(self, monitor_id, *, status, actor):
        if monitor_id not in self._monitors:
            self._refuse("monitor is not allocated")
        if actor != self._monitors[monitor_id]["owner"]:
            self._refuse("status reporting requires the reviewed monitor owner")
        if status not in STATUSES:
            self._refuse("status must be VALID, INVALID or UNAVAILABLE")
        self._status[monitor_id] = status
        return {"monitor_id": monitor_id, "kind": self._monitors[monitor_id]["kind"],
                "status": status, "hardware_protection": "PRESERVED_NOT_REPLACED",
                "authority_granted": False, "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}

    def assume_protection(self, monitor_id, *, actor):
        if monitor_id not in self._monitors:
            self._refuse("monitor is not allocated")
        self._refuse("software status reporting never replaces hardware protection")

    def report_summary(self):
        return {"schema": "zarc.external-monitor-status/1", "owner": self._owner,
                "monitors": len(self._monitors), "reported": len(self._status),
                "refused_count": self._refused, "authority_granted": False,
                "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}
