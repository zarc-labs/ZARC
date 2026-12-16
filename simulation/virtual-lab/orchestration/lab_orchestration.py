"""Deterministic multi-ECU virtual lab orchestration state machine.

Software-only candidate (B07). This module coordinates the virtual-lab target
pipeline (validate, stage, provision, communicate, execute, evidence, verdict)
over a declared set of virtual ECUs without launching any emulator. Provider
labels name where a run WOULD execute (renode, qemu, native, silkit); without
an injected execution hook every run state stays NOT RUN and no completion
verdict is emitted. Virtual execution recorded here is behavioural emulation on
the host, never evidence of physical hardware behaviour.

Logical time is a fixed-step counter owned by this module (ZARC-ENG-013
partial: this orchestrator advances its own logical step grid only). Time
synchronisation across heterogeneous co-simulation participants (for example
Renode-to-SIL Kit coordinated grants) belongs to the lockstep providers owned
by track B04 and is recorded there as an integration item, not implemented here.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Callable, Optional

SCHEMA = "zarc.vhl-lab-orchestration/1"

# Ordered pipeline stages. A stage may only be entered once its predecessor
# completed; the orchestrator refuses out-of-order transitions.
STAGES = (
    "configuration_validated",
    "binaries_staged",
    "hardware_provisioned",
    "communications_established",
    "scenarios_executed",
    "evidence_collected",
    "verdict_recorded",
)

# Virtual provider labels this orchestrator may bind. The label is a routing
# name only; it is not an admission of the provider against any board or target
# (see ZARC-TEC-010, which stays open for actual admission).
ADMITTED_PROVIDER_LABELS = ("renode", "qemu", "native", "silkit")

LIFECYCLE_PHASES = ("startup", "normal", "shutdown")

# Fixed logical step grid. No wall-clock time is ever recorded in a report.
STEP_MS = 10

EMULATION_DISTINCTION = (
    "Virtual execution recorded by this orchestrator is host-side behavioural "
    "emulation. It is not evidence of physical hardware behaviour, timing or "
    "electrical characteristics, and it grants no physical acceptance."
)


class OrchestrationError(RuntimeError):
    """Raised on a refused transition, duplicate identity or missing stage."""


@dataclass(frozen=True)
class EcuDeclaration:
    """One declared virtual ECU. Identity, role, provider label and image."""

    ecu_id: str
    role: str
    provider: str
    processor: str
    image_path: str

    def validate(self) -> list:
        findings = []
        if not self.ecu_id:
            findings.append("empty ecu_id")
        if self.provider not in ADMITTED_PROVIDER_LABELS:
            findings.append(f"{self.ecu_id}: unknown provider label {self.provider!r}")
        if not self.image_path:
            findings.append(f"{self.ecu_id}: empty image_path")
        return findings


@dataclass(frozen=True)
class ScenarioStep:
    """Provider-neutral logical stimulus. The same step list runs unchanged
    against any provider binding, so swapping a provider does not rewrite the
    scenario logic (ZARC-ENG-011 demonstration seam)."""

    step_id: str
    targets: tuple
    stimulus: dict = field(default_factory=dict)


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


class VirtualLabOrchestration:
    """Coordinate virtual ECUs through the target pipeline, software-only."""

    def __init__(
        self,
        ecus,
        steps,
        execution_hooks=None,
        fault_hook: Optional[Callable] = None,
    ):
        """execution_hooks maps a provider label to a callable
        (ecu, step) -> dict evidence or None. fault_hook maps a lifecycle
        phase name to None-or-list-of-case-ids; injection itself stays with
        the caller so this module never imports the model tree."""
        declared = list(ecus)
        if not declared or any(not isinstance(ecu, EcuDeclaration) for ecu in declared):
            raise OrchestrationError("non-empty ECU declaration inventory required")
        if any(not isinstance(ecu.ecu_id, str) or not ecu.ecu_id for ecu in declared):
            raise OrchestrationError("invalid ECU identity")
        self.ecus = {ecu.ecu_id: ecu for ecu in declared}
        if len(self.ecus) != len(declared):
            raise OrchestrationError("duplicate ECU identity")
        self.steps = deepcopy(list(steps))
        self.execution_hooks = dict(execution_hooks or {})
        self._ecu_hooks = {}
        self.fault_hook = fault_hook
        self.stage_index = -1
        self.logical_ms = 0
        self.staged = {}
        self.provision = {}
        self.communications = {}
        self.evidence = {ecu_id: [] for ecu_id in self.ecus}
        self.fault_log = {}
        self.verdict_record = None
        self._run_history = []

    # -- pipeline -----------------------------------------------------------

    def _require_next(self, stage: str):
        if self.stage_index + 1 >= len(STAGES):
            raise OrchestrationError("pipeline already complete")
        expected = STAGES[self.stage_index + 1]
        if stage != expected:
            raise OrchestrationError(
                f"refused transition to {stage!r}; next stage is {expected!r}")
        # Stage callers commit only after their operation completes.

    def validate_configuration(self):
        """Stage 1: refuse duplicate identities, unknown providers, empty
        images and unknown step targets before anything is provisioned."""
        findings = []
        for ecu in self.ecus.values():
            findings.extend(ecu.validate())
        if not self.steps or any(not isinstance(step, ScenarioStep) for step in self.steps):
            raise OrchestrationError("non-empty scenario step inventory required")
        if any(not isinstance(step.step_id, str) or not step.step_id for step in self.steps):
            raise OrchestrationError("invalid scenario step identity")
        step_ids = [step.step_id for step in self.steps]
        if len(step_ids) != len(set(step_ids)):
            findings.append("duplicate step_id in scenario")
        covered = set()
        for step in self.steps:
            if (not isinstance(step.targets, tuple) or not step.targets
                    or any(not isinstance(target, str) for target in step.targets)
                    or len(set(step.targets)) != len(step.targets)):
                findings.append(f"step {step.step_id}: invalid or duplicate targets")
                continue
            for target in step.targets:
                if target not in self.ecus:
                    findings.append(f"step {step.step_id}: unknown target {target!r}")
                else:
                    covered.add(target)
        if covered != set(self.ecus):
            findings.append("every declared ECU must have at least one targeted step")
        if findings:
            raise OrchestrationError("configuration invalid: " + "; ".join(findings))
        self._require_next("configuration_validated")
        self.stage_index += 1
        return list(self.ecus)

    def stage_binaries(self, resolver):
        """Stage 2: hash declared images through a caller-supplied resolver
        (ecu_id -> bytes). Hashing records identity only; it never claims the
        image was executed."""
        self._require_next("binaries_staged")
        staged = {}
        for ecu_id, ecu in self.ecus.items():
            payload = resolver(ecu_id)
            if not isinstance(payload, bytes):
                raise OrchestrationError(f"{ecu_id}: no staged image bytes for {ecu.image_path}")
            if not payload:
                raise OrchestrationError(f"{ecu_id}: empty staged image refused")
            staged[ecu_id] = {
                "image_path": ecu.image_path,
                "sha256": _sha256(payload),
                "size_bytes": len(payload),
                "execution_claimed": False,
            }
        self.staged = staged
        self.stage_index += 1
        return deepcopy(self.staged)

    def provision_hardware(self, provisioner: Optional[Callable] = None):
        """Stage 3: bind each ECU to its provider label. Without an injected
        provisioner the ECU stays PROVISION_NOT_RUN; the label alone is not a
        provisioned virtual machine."""
        self._require_next("hardware_provisioned")
        provision = {}
        for ecu_id, ecu in self.ecus.items():
            if provisioner is None:
                provision[ecu_id] = "PROVISION_NOT_RUN"
            else:
                provision[ecu_id] = (
                    "PROVISIONED" if provisioner(ecu) is True else "PROVISION_REFUSED")
        self.provision = provision
        self.stage_index += 1
        return dict(self.provision)

    def establish_communications(self, link_check: Optional[Callable] = None):
        """Stage 4: virtual communication readiness. Without an injected link
        check every ECU stays COMM_NOT_RUN."""
        self._require_next("communications_established")
        communications = {}
        for ecu_id in self.ecus:
            if link_check is None or self.provision.get(ecu_id) != "PROVISIONED":
                communications[ecu_id] = "COMM_NOT_RUN"
            else:
                communications[ecu_id] = (
                    "COMM_READY" if link_check(ecu_id) is True else "COMM_REFUSED")
        self.communications = communications
        self.stage_index += 1
        return dict(self.communications)

    def _notify_faults(self, phase: str):
        if self.fault_hook is None:
            return
        cases = self.fault_hook(phase)
        if cases is not None:
            self.fault_log[phase] = list(cases)

    def execute_steps(self):
        """Stage 5: walk the provider-neutral step grid on logical time only.
        A step whose provider hook is missing or returns nothing records
        NOT_RUN evidence for that ECU; it is never silently skipped."""
        self._require_next("scenarios_executed")
        self._notify_faults("startup")
        for step in self.steps:
            for target in step.targets:
                ecu = self.ecus[target]
                hook = self._ecu_hooks.get(target, self.execution_hooks.get(ecu.provider))
                if (hook is None or self.provision.get(target) != "PROVISIONED"
                        or self.communications.get(target) != "COMM_READY"):
                    self.evidence[target].append({
                        "step_id": step.step_id,
                        "logical_ms": self.logical_ms,
                        "status": "NOT_RUN",
                        "reason": "execution hook or verified prerequisite unavailable",
                    })
                    continue
                observation = hook(ecu, deepcopy(step))
                if not isinstance(observation, dict) or not observation:
                    self.evidence[target].append({
                        "step_id": step.step_id,
                        "logical_ms": self.logical_ms,
                        "status": "NOT_RUN",
                        "reason": "hook returned no evidence",
                    })
                    continue
                self.evidence[target].append({
                    "step_id": step.step_id,
                    "logical_ms": self.logical_ms,
                    "status": "EXECUTED",
                    "provider": ecu.provider,
                    "observation": deepcopy(observation),
                })
            self.logical_ms += STEP_MS
            self._notify_faults("normal")
        self._notify_faults("shutdown")
        self.stage_index += 1
        return self.logical_ms

    def collect_evidence(self):
        """Stage 6: freeze the evidence record. No verdict is derived here."""
        self._require_next("evidence_collected")
        executed = sum(
            1 for entries in self.evidence.values()
            for entry in entries if entry["status"] == "EXECUTED")
        not_run = sum(
            1 for entries in self.evidence.values()
            for entry in entries if entry["status"] == "NOT_RUN")
        self.stage_index += 1
        return {"executed": executed, "not_run": not_run,
                "fault_log": deepcopy(self.fault_log)}

    def record_verdict(self):
        """Stage 7: emit a verdict only when every declared ECU executed every
        targeted step with recorded evidence. The verdict is a software-model
        outcome and can never be a physical acceptance."""
        self._require_next("verdict_recorded")
        incomplete = []
        for ecu_id, ecu in self.ecus.items():
            targeted = [s for s in self.steps if ecu_id in s.targets]
            executed = [e for e in self.evidence[ecu_id]
                        if e["status"] == "EXECUTED"
                        and e["step_id"] in {s.step_id for s in targeted}]
            if (not targeted or len(executed) != len(targeted)
                    or self.provision.get(ecu_id) != "PROVISIONED"
                    or self.communications.get(ecu_id) != "COMM_READY"):
                incomplete.append(ecu_id)
        if incomplete:
            verdict = "BLOCKED"
            reason = ("ECUs without complete recorded evidence: "
                      + ", ".join(sorted(incomplete)))
        else:
            verdict = "MODEL_EXECUTION_COMPLETE_SOFTWARE_ONLY"
            reason = ("All declared ECUs executed all targeted steps under "
                      "host-side emulation; physical behaviour unverified.")
        self.verdict_record = {"verdict": verdict, "verdict_reason": reason}
        self.stage_index += 1
        report = self.report()
        self._run_history.append(report)
        return verdict

    # -- provider replacement -------------------------------------------------

    def swap_provider(self, ecu_id: str, new_provider: str, evidence=None):
        """Rebind one ECU to another virtual provider label and re-execute the
        same unchanged scenario steps through the new hook. This is the
        replacement seam for ZARC-ENG-011: scenario logic is provider-neutral.
        Rebinding resets the pipeline to configuration so the full ordering is
        re-enforced."""
        if ecu_id not in self.ecus:
            raise OrchestrationError(f"unknown ecu {ecu_id!r}")
        if new_provider not in ADMITTED_PROVIDER_LABELS:
            raise OrchestrationError(f"unknown provider label {new_provider!r}")
        old = self.ecus[ecu_id]
        self.ecus[ecu_id] = EcuDeclaration(
            ecu_id, old.role, new_provider, old.processor, old.image_path)
        self.stage_index = -1
        self.logical_ms = 0
        self.staged = {}
        self.provision = {}
        self.communications = {}
        self.evidence = {key: [] for key in self.ecus}
        self.fault_log = {}
        self.verdict_record = None
        self._ecu_hooks.pop(ecu_id, None)
        if evidence is not None:
            self._ecu_hooks[ecu_id] = evidence
        return self.ecus[ecu_id]

    # -- reporting --------------------------------------------------------------

    def report(self) -> dict:
        report = {
            "schema": SCHEMA,
            "stage": STAGES[self.stage_index] if self.stage_index >= 0 else "unstarted",
            "logical_ms": self.logical_ms,
            "ecus": {
                ecu_id: {
                    "role": ecu.role,
                    "provider": ecu.provider,
                    "processor": ecu.processor,
                    "staged": self.staged.get(ecu_id),
                    "provision": self.provision.get(ecu_id, "NOT_STAGED"),
                    "communications": self.communications.get(ecu_id, "NOT_ESTABLISHED"),
                    "evidence": list(self.evidence[ecu_id]),
                }
                for ecu_id, ecu in self.ecus.items()
            },
            "fault_log": dict(self.fault_log),
            "emulation_distinction": EMULATION_DISTINCTION,
            "limitations": [
                "Provider labels are routing names, not admissions (ZARC-TEC-010 open).",
                "Cross-participant time synchronisation is not implemented here "
                "(lockstep integration item, track B04).",
                "No physical, electrical or HIL claim of any kind.",
            ],
        }
        if self.verdict_record is not None:
            report["verdict"] = self.verdict_record["verdict"]
            report["verdict_reason"] = self.verdict_record["verdict_reason"]
        return deepcopy(report)