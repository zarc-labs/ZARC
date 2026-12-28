# SPDX-License-Identifier: Apache-2.0
"""One readable map of the ZARC virtual lab, with claim classes that cannot be blended.

Six surfaces already carry virtual-lab meaning and none of them answered "what is this claim?":
``simulation/virtual-lab/models`` (model scope), ``simulation/virtual-lab/inventory`` (capabilities
and ECU instances), ``simulation/virtual-lab/scenarios`` (scenario definitions against
``scenario-schema.json``), ``simulation/virtual-lab/orchestration`` (the run lifecycle and its
fixed logical step), ``simulation/os-profiles`` (guest configurations) and
``src/engineering/simulation`` (providers, replay, cross-provider comparison). This module is a
*reader* over those committed records. It adds no second catalogue, no new model, no scenario and no
lifecycle: it derives a single report and refuses to let the report's language outrun its sources.

The law this module enforces is the four-class split:

``platform_description``
    what a declaration, README or schema states about a platform or model;
``modeled``
    what a ZARC software-only model reproduces deterministically on the host;
``executed``
    what a run produced, which this revision has none of, because no build, emulator or test was
    executed while authoring it;
``unavailable``
    what no source can currently say, recorded as a gap with its reason rather than omitted.

:func:`refuse_hardware_claim` is the guard the mandate requires: it scans an outgoing record and
raises if any string asserts hardware, physical-ECU, HIL, production-vehicle or real-actuation
equivalence from an emulator path. :func:`provider_inventory` keeps the ZARC-owned, external
open-source and proprietary provider families separately identified, and no family can raise a claim
class above ``modeled``.

Every function takes the repository root explicitly. Nothing here computes a checkout depth,
imports a provider implementation, starts a process, opens a socket, or writes a file.
"""
from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

SURFACE_SCHEMA = "zarc.virtual-lab-surface/1"

#: Canonical four-class vocabulary. `tests/test_virtual_lab_surface.py` asserts the Genesis-side
#: duplicate in `genesis_topology_identity.CLAIM_CLASSES` stays equal to this tuple, so the two
#: halves of this lane cannot drift into two dialects of the same law.
CLAIM_CLASSES = ("platform_description", "modeled", "executed", "unavailable")

#: Committed sources this map reads, keyed by the surface they govern.
SURFACES = {
    "model_catalog": "simulation/virtual-lab/models/model-scope.json",
    "capability_records": "simulation/virtual-lab/inventory/capabilities.json",
    "ecu_instances": "simulation/virtual-lab/inventory/ecu-instances.json",
    "hardware_inventory": "simulation/virtual-lab/inventory/hardware.json",
    "scenario_directory": "simulation/virtual-lab/scenarios",
    "scenario_schema": "simulation/virtual-lab/scenarios/scenario-schema.json",
    "topology": "simulation/virtual-lab/topology/networks.json",
    "peripheral_models": "simulation/peripheral-models/inventory.json",
    "processor_profiles": "simulation/processor-profiles/profiles.json",
    "os_profiles": "simulation/os-profiles/profiles.json",
    "lab_gating": "simulation/lab-suite-gating.json",
    "evidence_claims": "simulation/evidence-claims.json",
    "genesis_contract": "src/engineering/integration/oaif/contract/edition6/genesis-zonal.json",
}

#: What this module actually does with each named surface. Eight are read and turned into
#: claim-classed rows; the rest are declared so a reader knows the map exists and knows it says
#: nothing about them. The distinction is recorded in data because a flat list of thirteen paths reads
#: as coverage the module does not have.
#:
#: ``hardware_inventory`` is deliberately unmapped: the mandate puts real actuation and physical
#: deployment out of scope, so this module neither reads nor reports it, and no record it produces may
#: be taken as a statement about physical equipment.
SURFACE_STATE = {
    "model_catalog": "read",
    "capability_records": "read",
    "scenario_directory": "read",
    "scenario_schema": "read",
    "topology": "read",
    "os_profiles": "read",
    "evidence_claims": "read",
    "genesis_contract": "read",
    "ecu_instances": "declared-only; not read by this module",
    "peripheral_models": "declared-only; not read by this module",
    "processor_profiles": "declared-only; not read by this module",
    "lab_gating": ("declared-only; enforced by tests/simulation/test_lab_suite_gating.py, which "
                   "owns that record"),
    "hardware_inventory": ("OUT OF SCOPE; physical equipment and actuation are outside this mandate "
                           "and are not described by any record produced here"),
}

#: The stable run lifecycle, read out of the orchestrator that owns it. Restated as text so a report
#: can print it; `run_lifecycle` compares it against the owner's own literals, so a drift fails.
LIFECYCLE_STAGES = (
    "configuration_validated", "binaries_staged", "hardware_provisioned",
    "communications_established", "scenarios_executed", "evidence_collected", "verdict_recorded",
)

#: Session verbs owned by `engineering.simulation.replay_session.SimulationSession`.
LIFECYCLE_VERBS = ("configure", "start", "stop", "step", "reset", "observe")

#: The three clock dialects the estate actually uses. `logical-step` is the orchestrator's own
#: fixed grid; `virtual-monotonic` is what the pinned Genesis contract extension declares;
#: `independent-provider-clocks` is what the live Genesis provider states it has. There is no
#: fourth, and no cross-provider common clock is claimed anywhere in this record.
CLOCK_KINDS = ("logical-step", "virtual-monotonic", "independent-provider-clocks")

#: Replay sources, by the artifact that carries them. Naming one is not a claim that a run was
#: captured from it.
REPLAY_SOURCES = {
    "recorded-vehicle-session": "src/engineering/simulation/replay_session.py",
    "provider-session": "src/engineering/simulation/provider_session.py",
    "genesis-native-capture": "src/engineering/simulation/genesis_capture.py",
    "genesis-journey-fixture": "tests/fixtures/genesis/recorded-six-node-journey.json",
    "p01-replay-comparator": "simulation/virtual-lab/verification/p01_replay.py",
    "studio-transport-recording": "src/engineering/simulation/studio_transport_recording.py",
}

#: Providers ZARC can drive software-only, in this repository, from this source tree.
SOFTWARE_ONLY_PROVIDERS = ("functional-lab", "recorded", "renode", "qemu", "native", "silkit",
                           "lockstep")

#: Provider families that are NOT ZARC-owned. `external-open-source` means the tool is someone
#: else's build whose source is readable but which is not vendored here; `proprietary-external`
#: additionally means ZARC cannot read its source, so its observations may be recorded but never
#: re-derived, and its identity must be pinned per run rather than asserted.
#:
#: The proprietary names are transcribed from the benchmark titles in
#: `docs/governance/master-task-register.csv` (rows `ZL-ST-TASK-BEN-001` … `BEN-020`, phase
#: "PHASE 3 — GLOBAL COMPETITIVE BENCHMARKING"). Measured state of those rows at this revision:
#: `BEN-001` (Vector CANoe) is `BLOCKED` with task state `IN_PROGRESS`, and every other benchmark row
#: is `TO DO` / `NOT_STARTED`. No proprietary tool is installed, driven or benchmarked by any workflow
#: in this repository, which is exactly why each proprietary row caps at `platform_description`.
EXTERNAL_PROVIDER_KINDS = {
    "silkit": "external-open-source",
    "renode": "external-open-source",
    "qemu": "external-open-source",
    "zephyr": "external-open-source",
    "Vector CANoe": "proprietary-external",
    "Vector CANalyzer": "proprietary-external",
    "Vector CANape": "proprietary-external",
    "Vector vTESTstudio": "proprietary-external",
    "dSPACE ControlDesk": "proprietary-external",
    "dSPACE AutomationDesk": "proprietary-external",
    "dSPACE VEOS": "proprietary-external",
    "ETAS INCA": "proprietary-external",
    "ETAS ISOLAR": "proprietary-external",
    "Lauterbach TRACE32": "proprietary-external",
    "SEGGER Ozone": "proprietary-external",
}

#: Where each family's membership comes from, so a reader never mistakes a policy list for a
#: measurement of this tree.
PROVIDER_FAMILY_BASIS = {
    "zarc-owned": "measured in tree: imported and driven from this source tree",
    "external-open-source": "measured in tree: pinned download or provider record in a workflow",
    "proprietary-external": ("transcribed from the governance task register's benchmark titles; "
                            "absent from every workflow in this repository"),
}

PROVIDER_REGISTER_CITATION = ("docs/governance/master-task-register.csv "
                               "ZL-ST-TASK-BEN-001..BEN-020 (PHASE 3 competitive benchmarking)")

#: Phrase shapes that would turn a virtual result into a hardware claim. Matched case-insensitively
#: against every string in an outgoing record. This is a refusal vocabulary: adding a provider or a
#: model must never require loosening it.
HARDWARE_CLAIM_PATTERNS = (
    r"hardware[- ]in[- ]the[- ]loop\s+(confirmed|proven|demonstrated|verified|established|passed|qualified)",
    r"\bHIL\s+(confirmed|proven|demonstrated|verified|established|passed|qualified)",
    r"(runs?|execut\w+|boot\w+|measur\w+)\s+on\s+(real|physical|actual)\s+(hardware|ecu|vehicle|board)",
    r"\b(real|physical)\s+(vehicle|ecu|car|truck)\s+(behaviour|behavior|capability|performance)\b",
    r"(proves?|proven|demonstrates?|demonstrated|confirms?|confirmed|establishes?|established|verifies?|verified|qualifies?|qualified)\s+(physical|hardware)\s+(equivalence|parity|timing|actuation|timing)",
    r"\bproduction[- ]ready\b", r"\broad[- ]worth\w*\b",
    r"(is|are)\s+(hardware|physically)\s+(equivalent|identical|interchangeable)",
    r"actuat\w+\s+(the\s+)?(real|physical|production)\s+",
)

MAX_FILE_BYTES = 8 * 1024 * 1024
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/ -]{0,95}$")
SCENARIO_ID = re.compile(r"SCN-[A-Z]+-\d{3}")
SCENARIO_CATEGORIES = ("FUNCTIONAL", "INTEGRATION", "RECOVERY", "RESOURCE", "ENDURANCE")

#: The statuses `scenario-schema.json` permits without a run attestation. The schema's own enum is
#: ``DEFINED | IMPLEMENTED | PASS | FAIL | BLOCKED``; ``PASS`` and ``FAIL`` are run verdicts and are
#: refused below, so only these three may appear in a record produced here.
SCENARIO_STATUSES = ("DEFINED", "IMPLEMENTED", "BLOCKED")

#: Status strings that assert a run happened. Measured against every committed scenario file: the
#: 21 files carry ``DEFINED`` (19) or ``IMPLEMENTED`` (2) and every one of them has an empty
#: ``evidence`` block, so none of these may appear.
SCENARIO_RUN_STATUSES = ("PASS", "FAIL", "EXECUTED", "PASSED", "VERIFIED", "QUALIFIED",
                         "COMPLETE", "COMPLETED", "DEMONSTRATED")


class SurfaceRefusal(ValueError):
    """A fixed, safe reason for refusing to publish or upgrade a virtual-lab claim."""


class HardwareClaimRefusal(SurfaceRefusal):
    """An outgoing record asserted hardware, physical or HIL equivalence from an emulator path."""


def require(condition, reason):
    if not condition:
        raise SurfaceRefusal(reason)


def digest(raw):
    require(type(raw) is bytes, "bytes required")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _read_json(root, relative, *, optional=False):
    path = Path(root) / relative
    if optional and not path.is_file():
        return None, None
    require(path.is_file() and not path.is_symlink(), "committed record required: " + relative)
    raw = path.read_bytes()
    require(0 < len(raw) <= MAX_FILE_BYTES, "bounded record required: " + relative)
    return json.loads(raw.decode("utf-8")), raw


#: The one prefix under which this map is allowed to treat a named surface as pinned upstream bytes.
CORPUS_ROOT_PREFIX = "src/engineering/integration/oaif/contract/"


def _corpus_relpath(surface_key):
    """The corpus-relative form of a named surface, refusing one that is not corpus material.

    Derived from :data:`SURFACES` rather than restated here, so the map cannot say it reads one file
    and actually take the bytes of another.
    """
    named = SURFACES[surface_key]
    require(named.startswith(CORPUS_ROOT_PREFIX),
            f"{named}: named as corpus material but not under {CORPUS_ROOT_PREFIX}")
    return named[len(CORPUS_ROOT_PREFIX):]


def _read_pinned_json(surface_key):
    """A digest-pinned Edition 6 document, read through the package's one authority.

    This is the only corpus read in this module and it deliberately does *not* go through
    :func:`_read_json`. `oaif/contract/edition6/*` bytes are hash-pinned by
    `src/engineering/integration/oaif/authority.json`, and opening them off `root` would resolve a
    second copy of the pin while skipping the re-hash that makes a silent edit a refusal.
    `engineering.tooling.verification.oaif6_vendor` audits exactly that shape (single-reader rule,
    Z-WP02.4). The authority answers with the same bytes the path named, verified against the record,
    so every `digest()` and every refusal below still describes the committed corpus.

    The import is deferred: this map is read by callers that never touch the integration package, and
    the module's own law is that it computes no checkout depth and imports no provider implementation.
    """
    from engineering.integration.oaif import authority  # noqa: PLC0415 (single reader of pinned bytes)

    relative = _corpus_relpath(surface_key)
    raw = authority.artifact_bytes(relative)
    require(0 < len(raw) <= MAX_FILE_BYTES, "bounded record required: " + relative)
    return json.loads(raw.decode("utf-8")), raw


def model_catalog(root):
    """Admitted virtual ECU/HPC and peripheral model metadata, with each limit stated.

    Reads the model-scope register that already exists. Its `integration` field takes exactly three
    measured values (`integrated`, `unintegrated`, `documentation-only`); anything short of
    `integrated` is a `platform_description` row, because a model that no production module imports
    is a candidate, not a capability.
    """
    document, raw = _read_json(root, SURFACES["model_catalog"])
    require(document.get("schema"), "model scope carries no schema")
    require(document.get("acceptance", "NOT RUN") == "NOT RUN",
            "the model scope register no longer states its own acceptance as NOT RUN")
    rows = []
    for entry in document.get("entries", []):
        path = entry.get("path")
        require(type(path) is str and ID.match(path), "model entry has no usable path")
        integration = entry.get("integration")
        require(integration in ("integrated", "unintegrated", "documentation-only"),
                "model integration state is outside the register's vocabulary: " + path)
        rows.append({
            "model": path,
            "integration": integration,
            "documentation_references": sorted(entry.get("documentation_references", [])),
            "production_importers": sorted(entry.get("production_importers", [])),
            "test_importers": sorted(entry.get("test_importers", [])),
            "workflow_references": sorted(entry.get("workflow_references", [])),
            "in_tree_dependents": sorted(entry.get("in_tree_dependents", [])),
            "limit": entry.get("note"),
            "claim_class": "modeled" if integration == "integrated" else "platform_description",
            "executed": "unavailable",
        })
    require(rows, "the model scope register holds no entries")
    return {
        "schema": "zarc.virtual-lab-model-catalog/1",
        "model_scope": document.get("model_scope"),
        "protocol_conformant": document.get("protocol_conformant"),
        "can_model": document.get("can_model"),
        "ecu_inventory": document.get("ecu_inventory"),
        "acceptance": document.get("acceptance", "NOT RUN"),
        "record_digest": digest(raw),
        "entries": rows,
        "can_divergences": deepcopy(document.get("can_divergences", [])),
        "disambiguation": document.get("disambiguation"),
        "unsupported": [{"item": row["model"], "reason": row["limit"], "claim_class": "unavailable"}
                        for row in rows if not row["production_importers"]],
    }


def os_profile_catalog(root):
    """Guest/OS profile records, each with the upstream pin it was authored against.

    `IMPLEMENTED NOT RUN` is the honest state of every profile in that file at this revision, and
    this function reports it rather than rounding it up: the state string is copied through and the
    claim class stays `platform_description`, because no guest was booted here.
    """
    document, raw = _read_json(root, SURFACES["os_profiles"])
    rows = []
    for profile in document.get("profiles", []):
        identity = profile.get("id")
        require(type(identity) is str and ID.match(identity), "os profile has no usable id")
        state = str(profile.get("state", "NOT RUN"))
        require(any(word in state.upper() for word in ("NOT RUN", "BLOCKED", "UNAVAILABLE")),
                "an os profile claims a run this revision never observed: " + identity)
        rows.append({
            "id": identity, "cpu": profile.get("cpu"), "os": profile.get("os"),
            "role": profile.get("role"), "machine": profile.get("machine"),
            "runner": profile.get("runner"), "state": state,
            "source_pin": profile.get("source"),
            "claim_class": "platform_description", "executed": "unavailable",
        })
    return {"schema": document.get("schema"), "scope": document.get("scope"),
            "record_digest": digest(raw), "profiles": rows,
            "not_established": ["guest boot", "native UART marker match", "timing", "endurance"]}


def capability_records(root):
    """Virtual target capability records and their gaps, copied through with the gap attached.

    A capability row whose status is not `ESTABLISHED` yields a `platform_description` claim plus an
    `unavailable_reason` carrying the file's own gap text. Nothing is upgraded on the way through.
    """
    document, raw = _read_json(root, SURFACES["capability_records"])
    rows = []
    for capability in document.get("capabilities", []):
        status = str(capability.get("status", ""))
        established = status.strip().upper() == "ESTABLISHED"
        rows.append({
            "id": capability.get("id"), "name": capability.get("name"), "status": status,
            "evidence": capability.get("evidence"), "gap": capability.get("gap"),
            "claim_class": "modeled" if established else "platform_description",
            "executed": "unavailable",
            "unavailable_reason": None if established else capability.get("gap"),
        })
    require(rows, "the capability register holds no rows")
    return {"schema": document.get("schema"), "status": document.get("status"),
            "acceptance": document.get("acceptance", "NOT RUN"), "record_digest": digest(raw),
            "capabilities": rows,
            "summary": {"established": sum(1 for row in rows if row["claim_class"] == "modeled"),
                        "described_only": sum(1 for row in rows
                                              if row["claim_class"] == "platform_description")}}


def scenario_catalog(root):
    """Deterministic scenario configuration, validated against the schema's own id dialect.

    The committed scenario files already carry `status` and an empty `evidence` block; those are
    preserved verbatim. A scenario whose status claims execution is refused outright, because the
    evidence block it would need is empty in every committed file.
    """
    directory = Path(root) / SURFACES["scenario_directory"]
    require(directory.is_dir(), "scenario directory required")
    rows = []
    for path in sorted(directory.glob("*.json")):
        if path.name == "scenario-schema.json":
            continue
        raw = path.read_bytes()
        require(len(raw) <= MAX_FILE_BYTES, "bounded scenario required: " + path.name)
        document = json.loads(raw.decode("utf-8"))
        identity = document.get("id")
        require(type(identity) is str and SCENARIO_ID.fullmatch(identity) is not None,
                "scenario id is outside the schema dialect: " + path.name)
        category = document.get("category")
        require(category in SCENARIO_CATEGORIES,
                "scenario category is outside the schema enum: " + identity)
        require(document.get("requirements"), "a scenario must cite at least one requirement")
        status = str(document.get("status", "DEFINED"))
        require(status.upper() in SCENARIO_STATUSES,
                "scenario status is outside the schema's non-run set: " + identity)
        require(status.upper() not in SCENARIO_RUN_STATUSES,
                "scenario status asserts a run the evidence block does not carry: " + identity)
        evidence = document.get("evidence") or {}
        empty = (not evidence.get("execution_log") and not evidence.get("observations")
                 and not evidence.get("artifacts"))
        require(empty or status.upper() != "DEFINED",
                "a DEFINED scenario cannot carry execution evidence: " + identity)
        rows.append({
            "file": path.name, "id": identity, "name": document.get("name"),
            "category": category, "requirements": list(document["requirements"]),
            "ecus": list(document.get("ecus", [])), "networks": list(document.get("networks", [])),
            "step_count": len(document.get("steps", [])),
            "observation_bound_steps": sum(1 for step in document.get("steps", [])
                                           if isinstance(step, dict) and step.get("observation")),
            "status": status, "pass_criteria": deepcopy(document.get("pass_criteria")),
            "record_digest": digest(raw),
            "claim_class": "platform_description",
            "executed": "unavailable" if empty else "evidence present; not assessed here",
        })
    require(rows, "the scenario directory holds no scenarios")
    return {"schema": "zarc.virtual-lab-scenario-catalog/1",
            "schema_reference": SURFACES["scenario_schema"], "scenarios": rows,
            "counts": {"total": len(rows),
                       "by_category": {category: sum(1 for row in rows
                                                     if row["category"] == category)
                                       for category in SCENARIO_CATEGORIES},
                       "with_bound_observations": sum(1 for row in rows
                                                      if row["observation_bound_steps"])},
            "acceptance": "NOT RUN"}


def run_lifecycle(root):
    """Return the lifecycle record, refusing if the owning modules disagree with the map.

    The tuples above are restatements, so they only survive while the orchestrator's own stage
    literals and the session's own verbs still agree. That keeps the map honest without making
    either owner import it.
    """
    from engineering.simulation import replay_session
    verbs = [name for name in LIFECYCLE_VERBS
             if hasattr(replay_session.RecordedVehicleSession, name)]
    require(tuple(verbs) == LIFECYCLE_VERBS,
            "the session verb set drifted from the map: " + ", ".join(verbs))
    orchestrator = Path(root) / "simulation" / "virtual-lab" / "orchestration" \
        / "lab_orchestration.py"
    require(orchestrator.is_file(), "the lifecycle owner is missing: lab_orchestration.py")
    text = orchestrator.read_text(encoding="utf-8")
    for stage in LIFECYCLE_STAGES:
        require('"%s"' % stage in text,
                "a mapped lifecycle stage is not in the orchestrator that owns it: " + stage)
    step = re.search(r"^STEP_MS\s*=\s*(\d+)", text, re.MULTILINE)
    require(step is not None, "the orchestrator lost its fixed logical step")
    return {
        "schema": "zarc.virtual-lab-lifecycle/1",
        "stages": list(LIFECYCLE_STAGES),
        "verbs": list(LIFECYCLE_VERBS),
        "owner": "simulation/virtual-lab/orchestration/lab_orchestration.py",
        "fixed_logical_step_ms": int(step.group(1)),
        "no_stage_is_skipped": True,
        "run_state_without_an_injected_hook": "NOT RUN",
        "claim_class": "platform_description",
        "executed": "unavailable",
    }


def simulation_clock(root):
    """The explicit clock statement, per source. There is no common clock, and this says so.

    Reading the step size and the provider capability record from their owners means the map cannot
    claim a synchronised time base the code does not implement.
    """
    lifecycle = run_lifecycle(root)
    from engineering.simulation.genesis_live_provider import capabilities
    live = capabilities()
    require(live.get("clock") == "INDEPENDENT_PROVIDER_CLOCKS",
            "the live Genesis provider no longer states its own clock dialect")
    require(live.get("step") is False,
            "the live Genesis provider advertises stepping it does not implement")
    document, _ = _read_pinned_json("genesis_contract")
    extension = {row["id"]: row for row in document.get("extensions", [])
                 if isinstance(row, dict) and "id" in row}
    declared = extension.get("oaif.clock/1", {}).get("value")
    require(declared == "virtual-monotonic", "the contract's clock extension value drifted")
    timing = document.get("timing")
    require(isinstance(timing, list) and timing, "the contract carries no timing rows")
    uncertainty = sorted({row.get("uncertainty_ns") for row in timing if isinstance(row, dict)})
    require(len(uncertainty) == 1 and uncertainty[0] is not None,
            "the contract's timing rows no longer share one declared uncertainty")
    return {
        "schema": "zarc.virtual-lab-clock/1",
        "kinds": list(CLOCK_KINDS),
        "logical_step": {"owner": lifecycle["owner"],
                         "step_ms": lifecycle["fixed_logical_step_ms"],
                         "claim_class": "modeled"},
        "virtual_monotonic": {"owner": SURFACES["genesis_contract"],
                              "required": bool(extension.get("oaif.clock/1", {}).get("required")),
                              "uncertainty_ns": uncertainty[0],
                              "timed_members": sorted(row.get("member") for row in timing
                                                      if isinstance(row, dict)),
                              "claim_class": "platform_description"},
        "independent_provider_clocks": {"owner": "engineering.simulation.genesis_live_provider",
                                        "claim_class": "platform_description",
                                        "limit": "Renode pause does not pause QEMU"},
        "common_clock_across_providers": False,
        "refusal": ("NO COMMON VIRTUAL CLOCK: a grant quantised on one provider's grid is not a "
                    "shared time base, and no record produced here may claim one"),
    }


def replay_source_inventory(root):
    """Where a run can be re-read from, and what each source is allowed to support."""
    rows = []
    for name, locator in sorted(REPLAY_SOURCES.items()):
        present = (Path(root) / locator).is_file()
        rows.append({"source": name, "locator": locator, "locator_present": present,
                     "re_derives_values": False,
                     "claim_class": ("modeled" if name in ("recorded-vehicle-session",
                                                           "provider-session")
                                     else "platform_description"),
                     "can_satisfy_live_slot": False})
    missing = [row["source"] for row in rows if not row["locator_present"]]
    require(not missing, "a mapped replay source is absent from the tree: " + ", ".join(missing))
    return {"schema": "zarc.virtual-lab-replay-sources/1", "sources": rows,
            "no_source_upgrades_recorded_to_live": True}


def provider_inventory(root):
    """ZARC-owned, external open-source and proprietary providers, kept in separate rows.

    A proprietary tool may be *described* and its artefacts *recorded*; it may not raise a claim
    class, because ZARC cannot re-derive its result from source in this tree.
    """
    from engineering.simulation import provider
    declared = sorted(provider.VARIANTS)
    require(declared == ["baseline", "revised"], "the provider variant set drifted")
    rows = []
    for name in SOFTWARE_ONLY_PROVIDERS:
        kind = EXTERNAL_PROVIDER_KINDS.get(name.lower(), "zarc-owned")
        rows.append({"provider": name, "family": kind, "software_only": True,
                     "source_readable_in_this_tree": kind != "proprietary-external",
                     "max_claim_class": "modeled",
                     "can_produce_hardware_claim": False})
    for name, kind in sorted(EXTERNAL_PROVIDER_KINDS.items()):
        if name.lower() in SOFTWARE_ONLY_PROVIDERS:
            continue
        rows.append({"provider": name, "family": kind, "software_only": None,
                     "source_readable_in_this_tree": kind != "proprietary-external",
                     "max_claim_class": "platform_description",
                     "can_produce_hardware_claim": False,
                     "limit": ("downloaded as a pinned portable release, not built from source by "
                               "the software-only bench; identity must be pinned per run"
                               if kind == "external-open-source" else
                               "proprietary: results may be recorded, never re-derived here")})
    return {"schema": "zarc.virtual-lab-providers/1", "providers": rows,
            "family_basis": dict(PROVIDER_FAMILY_BASIS),
            "proprietary_register_citation": PROVIDER_REGISTER_CITATION,
            "zarc_owned": [row["provider"] for row in rows if row["family"] == "zarc-owned"],
            "external_open_source": sorted(name for name, kind in EXTERNAL_PROVIDER_KINDS.items()
                                           if kind == "external-open-source"),
            "proprietary_external": sorted(name for name, kind in EXTERNAL_PROVIDER_KINDS.items()
                                           if kind == "proprietary-external"),
            "variants": declared}


def refuse_hardware_claim(record, *, path="$"):
    """Walk an outgoing record and refuse any string claiming hardware, physical or HIL parity.

    Called by :func:`surface_record` on the way out and again by
    `scenario_snapshot.compare_runs`, so a producer cannot emit an unqualified claim by writing it
    into a free-text field. Keys are scanned as well as values: a claim smuggled in as a field name
    (`"runs on real hardware": true`) is the same claim. A refusal names the JSON path so the fix is
    locatable, not deniable.
    """
    if isinstance(record, str):
        for pattern in HARDWARE_CLAIM_PATTERNS:
            if re.search(pattern, record, re.IGNORECASE):
                raise HardwareClaimRefusal(
                    "UNQUALIFIED HARDWARE CLAIM REFUSED at " + path + ": " + record[:160]
                    + " -- an emulator path cannot produce a hardware, physical-ECU, HIL, "
                      "production-vehicle or real-actuation claim; name the model, the provider and "
                      "the claim class instead")
        return record
    if isinstance(record, dict):
        for key, value in record.items():
            refuse_hardware_claim(str(key), path=path + ".<key>")
            refuse_hardware_claim(value, path=path + "." + str(key))
        return record
    if isinstance(record, (list, tuple)):
        for index, value in enumerate(record):
            refuse_hardware_claim(value, path=path + "[" + str(index) + "]")
        return record
    return record


def evidence_register(root):
    """The controlled completion-claim register, copied through because it bounds every claim here.

    Audit finding ZARC-REV-000003 says no simulation artifact is retained in-tree, so a completion
    claim needs either an in-tree digest binding or an explicit external CI run plus revision. The
    measured counts are carried out verbatim; a comparison or campaign record that ignores them is
    refused upstream by `scenario_snapshot._validate_run_record`.
    """
    document, raw = _read_json(root, SURFACES["evidence_claims"])
    summary = document.get("retention_summary", {})
    bindings = document.get("bindings", [])
    reproducible = sum(1 for row in bindings if isinstance(row, dict)
                       and row.get("reproducible_in_tree") is True)
    digested = sum(1 for row in bindings if isinstance(row, dict) and row.get("artifact_digests"))
    require(summary.get("in_tree_artifact_bindings") == 0 and reproducible == 0 and digested == 0,
            "the evidence register now carries a reproducible in-tree binding; the surface map must "
            "stop reporting executed evidence as unavailable before it says otherwise")
    return {"schema": document.get("schema"), "status": document.get("status"),
            "qualifier_token": document.get("qualifier_token"),
            "record_digest": digest(raw),
            "in_tree_artifact_bindings": summary.get("in_tree_artifact_bindings"),
            "external_ci_run_bindings": summary.get("external_ci_run_bindings"),
            "binding_count": len(bindings),
            "reproducible_in_tree_bindings": reproducible,
            "bindings_with_artifact_digests": digested,
            "claim_count": len(document.get("claims", [])),
            "unresolved_blockers": list(document.get("unresolved_blockers", [])),
            "claim_class": "platform_description", "executed": "unavailable"}


def surface_record(root):
    """Build the unified map, then refuse it if it fails to be honest about what it means.

    The refusal path is deliberately reachable: a test injects a hardware sentence into a model
    limit and asserts this function raises rather than publishing.
    """
    record = {
        "schema": SURFACE_SCHEMA,
        "status": "VIRTUAL_SOFTWARE_ONLY",
        "scope": "virtual lab orchestration map; not a platform, hardware or HIL qualification",
        "claim_class_order": list(CLAIM_CLASSES),
        "surface_coverage": dict(SURFACE_STATE),
        "model_catalog": model_catalog(root),
        "os_profile_catalog": os_profile_catalog(root),
        "capability_records": capability_records(root),
        "scenario_catalog": scenario_catalog(root),
        "run_lifecycle": run_lifecycle(root),
        "simulation_clock": simulation_clock(root),
        "replay_sources": replay_source_inventory(root),
        "providers": provider_inventory(root),
        "evidence_register": evidence_register(root),
        "axes_kept_separate": ["operations", "terminal_result", "provider_health",
                               "frontend_display_state"],
        "hardware_claim": ("UNAVAILABLE: no hardware-in-the-loop, physical-ECU, production-vehicle "
                           "or real-actuation claim is producible from any surface listed here."),
        "unsupported": [
            {"item": "coordinated virtual time across Renode and QEMU",
             "reason": "the live provider states INDEPENDENT_PROVIDER_CLOCKS and step False",
             "claim_class": "unavailable"},
            {"item": "peripheral model protocol conformance",
             "reason": "model-scope declares behavioural-approximation, not protocol-conformant",
             "claim_class": "unavailable"},
            {"item": "OS guest boot evidence",
             "reason": "every os profile state is IMPLEMENTED NOT RUN at this revision",
             "claim_class": "unavailable"},
            {"item": "scenario execution evidence",
             "reason": "every committed scenario file carries an empty evidence block",
             "claim_class": "unavailable"},
        ],
        "acceptance": "NOT RUN",
        "product_acceptance": "NOT RUN",
        "authorization": {"independent_review": "NOT_RUN", "consumer_cutover": "NOT_AUTHORIZED"},
    }
    refuse_hardware_claim(record)
    return record


def claim_class_evidence(record, claim_class):
    """Extract every row carrying a class, so a report can print the four blocks apart.

    The two summary flags are *computed*, not declared. `blended_with_other_classes` is true when any
    node asserts a run on the `executed` axis while its own `claim_class` sits below `executed` — the
    one blend this estate can actually produce by accident — and `separation_enforced` is the negation
    of that observation. A caller that wants to report separation as unconditional has to make the
    record carry no blend, not edit this line.
    """
    require(claim_class in CLAIM_CLASSES, "unknown claim class: " + str(claim_class))
    found = []
    blends = []

    def walk(node, where):
        if isinstance(node, dict):
            if node.get("claim_class") == claim_class or node.get("executed") == claim_class:
                found.append({"path": where,
                              "row": {key: value for key, value in node.items()
                                      if not isinstance(value, (dict, list))}})
            if node.get("executed") == "executed" and node.get("claim_class") not in (None, "executed"):
                blends.append(where)
            for key, value in node.items():
                walk(value, where + "." + str(key))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, where + "[" + str(index) + "]")

    walk(record, "$")
    return {"claim_class": claim_class, "rows": found, "count": len(found),
            "blended_with_other_classes": bool(blends),
            "blend_paths": blends,
            "separation_enforced": not blends}
