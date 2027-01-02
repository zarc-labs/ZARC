# SPDX-License-Identifier: Apache-2.0
"""Reusable scenario creation, parameter snapshots and run comparison for the virtual lab.

Z-WP07 item 10. Three capabilities, one rule: a scenario may be *created*, its parameterization may
be *snapshotted and diffed*, and two *result records* may be compared — but nothing in this module
can turn any of those into an execution claim. The distinction is carried in data, not prose:

* :func:`create_scenario` builds a draft from a committed parent. It validates the id against the
  dialect the pinned ``scenario-schema.json`` declares, the category against that schema's enum, and
  each requirement citation against the controlled requirement registers (`docs/requirements/`),
  because the schema itself only requires an array of strings — the citation rule is register-derived,
  not schema-derived, and is stated as such here. It refuses a status that asserts a run. The result
  is flagged ``draft`` and its status is capped at ``DEFINED``; no file is written, so nothing here
  can silently add a scenario to the tree.
* :func:`parameter_snapshot` digests the *entire* input surface of a scenario run: the scenario
  bytes, the schema bytes, the model scope, the capability register, the OS profiles, the topology,
  the lifecycle step, the provider variant set, the contract pin and the toolchain pin block. Two
  snapshots that differ cannot be called "the same scenario, different outcome".
* :func:`compare_runs` diffs two result records. A record may not claim ``executed`` unless it
  carries a retention binding, and the committed evidence register at this revision reports
  ``in_tree_artifact_bindings: 0`` (measured), so an in-tree claim is refused until an artifact is
  actually published. The comparison's own claim class is therefore ``platform_description`` for
  every pair available to this revision, and the verdict stays ``NOT RUN``.

Pure standard library. No file is written, no process is spawned, no provider is imported beyond the
read-only constants this module checks against, and no value is derived from an implementation under
test — expected shapes below are transcribed from the pinned schema and the committed records.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

from engineering.simulation.virtual_lab_surface import (
    CLAIM_CLASSES,
    MAX_FILE_BYTES,
    SURFACES,
    HardwareClaimRefusal,
    SurfaceRefusal,
    digest,
    refuse_hardware_claim,
)

CREATION_SCHEMA = "zarc.virtual-lab-scenario-draft/1"
SNAPSHOT_SCHEMA = "zarc.virtual-lab-scenario-snapshot/1"
COMPARISON_SCHEMA = "zarc.virtual-lab-run-comparison/1"

#: Statuses a draft may carry. ``DEFINED`` is the only one :func:`create_scenario` can emit: a
#: scenario authored by this module has, by construction, never been run.
DRAFT_STATUSES = ("DEFINED",)

#: Schema-transcribed vocabulary. Values are copied from ``scenario-schema.json`` rather than read
#: through it, so a widening of the enum is a change this module has to notice.
CATEGORIES = ("FUNCTIONAL", "INTEGRATION", "RECOVERY", "RESOURCE", "ENDURANCE")
REQUIRED_SCENARIO_FIELDS = ("id", "name", "category", "description", "requirements")

#: A result record must say how its evidence survives. ``in_tree`` is accepted only when the
#: artifact is tracked and its digest matches, which the evidence register says is not the case for
#: any simulation artifact at this revision.
#:
#: ``external`` and ``external_ci_run`` name the same thing in two places in this estate: the
#: committed register spells its bindings ``retention: "external"`` (measured, both rows at this
#: revision) while this module's vocabulary said ``external_ci_run``. Both are accepted and
#: normalised to the register's spelling before comparison, so a record can cite a real binding
#: without either file being rewritten. Accepting the register's spelling admits no executed claim:
#: that branch still requires ``reproducible_in_tree`` plus artifact digests, which no binding has.
RETENTION_KINDS = ("none", "external", "external_ci_run", "in_tree")
RETENTION_CANONICAL = {"external_ci_run": "external"}


def normalise_retention(value):
    return RETENTION_CANONICAL.get(value, value)

#: Fields that must match before two runs are called comparable. Anything not listed here is a
#: parameter difference, and a parameter difference makes the comparison descriptive only.
COMPARABILITY_FIELDS = ("scenario_digest", "schema_digest", "topology_digest", "clock_step_ms",
                        "provider", "provider_variant", "toolchain_digest")

TOOLCHAIN_PIN_KEYS = ("renode", "zephyr", "zephyr_sdk", "board", "buildroot", "silkit")
PIN_LINE = re.compile(r"\b(v?\d+\.\d+(?:\.\d+)?|[0-9a-f]{40})\b")
SCENARIO_ID = re.compile(r"^SCN-[A-Z]+-\d{3}$")
RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{3,127}$")

#: The controlled requirement registers a citation must resolve in, and the column each carries.
#: Same authority `simulation/virtual-lab/scenarios/p01_scenario_runner.py::controlled_ids` uses, so
#: the lab does not maintain a second dialect of "what is a requirement id".
REQUIREMENT_REGISTERS = (("docs/requirements/requirements.csv", "ID"),
                         ("docs/requirements/clauses.csv", "Clause_ID"))


def requirement_authority(root):
    """The committed requirement ids a scenario may cite, with the digest of each register.

    Measured at this revision: `requirements.csv` carries 382 ids, `clauses.csv` 46, and all 31
    distinct citations across the 21 committed scenario files resolve here. An empty register is a
    refusal, not a permissive pass, so a truncated CSV cannot turn citation checking into a no-op.
    """
    ids, digests = set(), {}
    for relative, column in REQUIREMENT_REGISTERS:
        path = Path(root) / relative
        check(path.is_file() and not path.is_symlink(),
              "controlled requirement register required: " + relative)
        raw = path.read_bytes()
        check(0 < len(raw) <= MAX_FILE_BYTES, "bounded requirement register required: " + relative)
        digests[relative] = digest(raw)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                value = (row.get(column) or "").strip()
                if value:
                    ids.add(value)
    check(ids, "the controlled requirement registers hold no ids")
    return ids, digests


class SnapshotRefusal(SurfaceRefusal):
    """A fixed, safe reason for refusing to create, snapshot or compare.

    Subclasses :class:`~engineering.simulation.virtual_lab_surface.SurfaceRefusal` so a caller that
    only knows the surface vocabulary still catches it, while a test can name the precise refusal.
    """


def check(condition, reason):
    if not condition:
        raise SnapshotRefusal(reason)


def canonical(document):
    """Stable byte form for a document: sorted keys, no incidental whitespace, no NaN."""
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def _load(root, relative):
    path = Path(root) / relative
    check(path.is_file() and not path.is_symlink(), "committed record required: " + relative)
    raw = path.read_bytes()
    check(0 < len(raw) <= MAX_FILE_BYTES, "bounded record required: " + relative)
    return json.loads(raw.decode("utf-8")), digest(raw)


def load_scenario(root, scenario_id):
    """Return ``(document, document_digest, file_name)`` for one committed scenario."""
    directory = Path(root) / SURFACES["scenario_directory"]
    hits = []
    for path in sorted(directory.glob("*.json")):
        if path.name == "scenario-schema.json":
            continue
        document = json.loads(path.read_bytes().decode("utf-8"))
        if document.get("id") == scenario_id:
            hits.append((document, digest(path.read_bytes()), path.name))
    check(len(hits) == 1,
            "scenario id must resolve to exactly one committed file: " + str(scenario_id))
    return hits[0]


def _committed_ids(root):
    directory = Path(root) / SURFACES["scenario_directory"]
    ids = set()
    for path in directory.glob("*.json"):
        if path.name == "scenario-schema.json":
            continue
        value = json.loads(path.read_bytes().decode("utf-8")).get("id")
        if value:
            ids.add(str(value))
    return ids


def _validate_steps(steps):
    check(isinstance(steps, list) and steps, "a scenario needs at least one step")
    for index, step in enumerate(steps):
        check(isinstance(step, dict), "step must be an object at index " + str(index))
        check(step.get("action"), "step has no action at index " + str(index))
        check(step.get("expected"),
                "step has no expectation at index " + str(index)
                + "; an unobservable step cannot be compared later")
        observation = step.get("observation")
        if observation is not None:
            check(isinstance(observation, dict) and observation.get("kind")
                    and observation.get("artifact"),
                    "step observation must name a kind and an artifact: index " + str(index))


def create_scenario(root, base_scenario_id, *, scenario_id, name, category, requirements,
                    description, steps, ecus=(), networks=(), preconditions=()):
    """Derive a draft scenario from a committed parent, refusing anything that fakes an outcome.

    The parent supplies the parameter surface (preconditions, pass criteria shape, network and ECU
    vocabulary) so a new scenario inherits the lab's conventions instead of inventing a dialect. The
    draft always carries ``status = "DEFINED"`` and ``evidence`` empty: this function cannot produce
    a scenario that claims to have run, whatever its caller intended.
    """
    check(SCENARIO_ID.fullmatch(str(scenario_id)) is not None,
            "draft id is outside the schema dialect: " + str(scenario_id))
    check(scenario_id not in _committed_ids(root),
            "draft id collides with a committed scenario: " + scenario_id)
    check(category in CATEGORIES, "draft category is outside the schema enum: " + str(category))
    check(type(name) is str and 3 <= len(name) <= 120, "draft name is unusable")
    check(type(description) is str and 10 <= len(description) <= 900,
            "draft description is unusable")
    check(isinstance(requirements, (list, tuple)) and requirements,
            "a scenario must cite at least one requirement")
    authority, authority_digests = requirement_authority(root)
    for requirement in requirements:
        check(str(requirement) in authority,
              "requirement citation does not resolve in the controlled requirement registers: "
              + str(requirement))
    _validate_steps(steps)
    parent, parent_digest, parent_file = load_scenario(root, base_scenario_id)
    check(parent.get("category") in CATEGORIES, "parent category drifted: " + parent_file)
    draft = {
        "schema": CREATION_SCHEMA,
        "id": scenario_id, "name": name, "category": category, "description": description,
        "requirements": [str(r) for r in requirements],
        "ecus": [str(e) for e in ecus] or list(parent.get("ecus", [])),
        "networks": [str(n) for n in networks] or list(parent.get("networks", [])),
        "preconditions": [str(p) for p in preconditions] or list(parent.get("preconditions", [])),
        "steps": deepcopy(list(steps)),
        "status": "DEFINED",
        "pass_criteria": deepcopy(parent.get("pass_criteria")),
        "evidence": {"execution_log": [], "observations": [], "artifacts": []},
        "provenance": {"derived_from": parent_file, "derivation": "AUTHORED_DRAFT_NOT_RUN",
                       "parent_digest": parent_digest,
                       "requirement_registers": dict(authority_digests),
                       "schema_reference": SURFACES["scenario_schema"]},
        "draft": True,
        "run_state": "NOT RUN",
        "claim_class": "platform_description",
        "acceptance": "NOT RUN",
    }
    check(draft["ecus"], "neither the draft nor its parent names an ECU under test")
    check(draft["networks"], "neither the draft nor its parent names a network under test")
    refuse_hardware_claim(draft)
    return draft


def toolchain_pins(root):
    """The toolchain identities the virtual-bench workflow itself declares, and what it does not.

    Measured state at this revision, restated here so no reader mistakes this for a unified pin:
    ``.github/workflows/verify-renode.yml`` owns the Renode release and the board name, while the
    Zephyr revision, the SDK, Buildroot and SIL Kit are declared in *other* workflow files, so four
    of the six keys below come back as ``NOT FOUND IN verify-renode.yml``. That is the real
    unification gap for Z-WP07: the same Renode release string is duplicated across seven workflow
    files rather than read from one machine-readable pin record. This function reports what it can
    see from the declared owner; it does not pretend a single source exists.
    """
    workflow = Path(root) / ".github" / "workflows" / "verify-renode.yml"
    check(workflow.is_file(), "the virtual bench workflow that owns the toolchain pins is absent")
    text = workflow.read_text(encoding="utf-8")
    found = {}
    for key, pattern in (
            ("renode", r"renode-([0-9][0-9.]*)\.linux-portable\.tar\.gz"),
            ("zephyr", r"zephyrproject-rtos/zephyr[^\n]*?(?:--revision|-b)\s+([0-9a-f]{40}|v\d+\.\d+\.\d+)"),
            ("zephyr_sdk", r"zephyr-sdk-([0-9][0-9.]*)"),
            ("board", r"(nucleo_[a-z0-9_]+)"),
            ("buildroot", r"([0-9a-f]{40})[^\n]{0,80}[Bb]uildroot"),
            ("silkit", r"silkit[^\n]*?v?([0-9]+\.[0-9]+\.[0-9]+)")):
        match = re.search(pattern, text)
        found[key] = match.group(1) if match else "NOT FOUND IN verify-renode.yml"
    copies = sorted(p.relative_to(Path(root)).as_posix()
                    for p in (Path(root) / ".github" / "workflows").glob("*.yml")
                    if "renode-1.17.1.linux-portable.tar.gz" in p.read_text(encoding="utf-8"))
    evidence, _ = _load(root, SURFACES["evidence_claims"])
    retention = evidence.get("retention_summary", {})
    return {
        "pins": found,
        "pin_owner": ".github/workflows/verify-renode.yml",
        # Derived from the duplicate census, not asserted: a single machine-readable pin record would
        # leave at most one workflow carrying the release string.
        "single_machine_readable_pin_record": len(copies) <= 1,
        "renode_pin_duplicates_in_workflows": copies,
        "in_tree_artifact_bindings": retention.get("in_tree_artifact_bindings"),
        "external_ci_run_bindings": retention.get("external_ci_run_bindings"),
        "unresolved_blockers": list(evidence.get("unresolved_blockers", [])),
        "claim_class": "platform_description",
    }


def parameter_snapshot(root, scenario_id, *, provider_name="functional-lab", variant="baseline"):
    """Digest every input that could change a run's meaning, so comparisons are meaningful.

    The snapshot is deliberately over-inclusive: a model-scope edit, an OS-profile edit or a change
    to the orchestrator's logical step all show up here even though the scenario bytes are frozen.
    A "same scenario, different result" claim that ignores those inputs is not defensible.

    The provider and its variant are part of the digested parameter surface rather than labels
    printed beside it. They were constants here, which made ``COMPARABILITY_FIELDS`` claim to compare
    a provider it could not see: two runs on different providers produced identical snapshots.
    """
    document, document_digest, file_name = load_scenario(root, scenario_id)
    _, schema_digest = _load(root, SURFACES["scenario_schema"])
    _, models_digest = _load(root, SURFACES["model_catalog"])
    _, capabilities_digest = _load(root, SURFACES["capability_records"])
    _, os_digest = _load(root, SURFACES["os_profiles"])
    _, topology_digest = _load(root, SURFACES["topology"])
    _, contract_digest = _load(root, SURFACES["genesis_contract"])
    orchestrator = Path(root) / "simulation" / "virtual-lab" / "orchestration" \
        / "lab_orchestration.py"
    check(orchestrator.is_file(), "the lifecycle owner is missing: lab_orchestration.py")
    orchestration_raw = orchestrator.read_bytes()
    step = re.search(rb"^STEP_MS\s*=\s*(\d+)", orchestration_raw, re.MULTILINE)
    check(step is not None, "the orchestrator lost its fixed logical step")
    pins = toolchain_pins(root)
    from engineering.simulation import provider
    check(type(provider_name) is str and RUN_ID.fullmatch(provider_name) is not None,
          "a snapshot must name a well-formed provider: " + str(provider_name))
    check(variant in provider.VARIANTS,
          "a snapshot must name a provider variant the lab actually declares: " + str(variant))
    input_digests = {
        "scenario": document_digest,
        "scenario_schema": schema_digest,
        "model_scope": models_digest,
        "capability_register": capabilities_digest,
        "os_profiles": os_digest,
        "topology": topology_digest,
        "genesis_contract": contract_digest,
        "lifecycle_owner": digest(orchestration_raw),
    }
    parameters = {
        "scenario": document,
        "input_digests": input_digests,
        "clock_step_ms": int(step.group(1)),
        "provider": provider_name,
        "provider_variant": variant,
        "provider_variants": dict(provider.VARIANTS),
        "toolchain": pins["pins"],
    }
    return {
        "schema": SNAPSHOT_SCHEMA,
        "scenario_id": scenario_id,
        "scenario_file": file_name,
        "digests": input_digests,
        "clock_step_ms": parameters["clock_step_ms"],
        "provider": provider_name,
        "provider_variant": variant,
        "provider_variants": sorted(provider.VARIANTS),
        "toolchain": deepcopy(pins["pins"]),
        "toolchain_digest": digest(canonical(pins["pins"]).encode("utf-8")),
        "parameter_digest": digest(canonical(parameters).encode("utf-8")),
        "step_count": len(document.get("steps", [])),
        "requirement_count": len(document.get("requirements", [])),
        "status": document.get("status"),
        "run_state": "NOT RUN",
        "claim_class": "platform_description",
        "unsupported": [{"item": "executed parameter values",
                         "reason": "no run was executed while this snapshot was authored",
                         "claim_class": "unavailable"}],
        "acceptance": "NOT RUN",
    }


def compare_snapshots(before, after):
    """Field-level diff of two parameter snapshots, keyed by the snapshot's own digests."""
    check(before.get("schema") == SNAPSHOT_SCHEMA and after.get("schema") == SNAPSHOT_SCHEMA,
            "both operands must be parameter snapshots")
    check(before.get("scenario_id") == after.get("scenario_id"),
            "snapshots of different scenarios are not comparable; use compare_runs")
    check(isinstance(before.get("digests"), dict) and isinstance(after.get("digests"), dict),
            "a parameter snapshot must carry its digest map; a partial object is not comparable")
    differences = {}
    for name in sorted(set(before["digests"]) | set(after["digests"])):
        value, other = before["digests"].get(name), after["digests"].get(name)
        if (name not in before["digests"] or name not in after["digests"]
                or other != value):
            differences["digests." + name] = {"before": value, "after": other}
    for field in ("clock_step_ms", "provider", "provider_variant", "toolchain_digest",
                  "parameter_digest", "step_count", "requirement_count"):
        if before.get(field) != after.get(field):
            differences[field] = {"before": before.get(field), "after": after.get(field)}
    before_toolchain = before.get("toolchain") or {}
    after_toolchain = after.get("toolchain") or {}
    for field in sorted(set(before_toolchain) | set(after_toolchain)):
        if before_toolchain.get(field) != after_toolchain.get(field):
            differences["toolchain." + field] = {"before": before_toolchain.get(field),
                                                "after": after_toolchain.get(field)}
    return {"identical": not differences, "differences": differences,
            "comparable": not differences,
            "note": ("identical parameterization" if not differences else
                     "parameterization changed; a behavioural difference cannot be attributed to "
                     "the code under test alone")}


def _validate_run_record(root, record, label):
    check(isinstance(record, dict), label + " must be an object")
    check(RUN_ID.fullmatch(str(record.get("run_id"))) is not None,
            label + " run_id is outside the register dialect")
    check(SCENARIO_ID.fullmatch(str(record.get("scenario_id"))) is not None,
            label + " must name a committed scenario id")
    retention = record.get("retention")
    check(retention in RETENTION_KINDS, label + " must state how its evidence is retained")
    claims = str(record.get("claim_class", ""))
    check(claims in CLAIM_CLASSES, label + " must declare one of the four claim classes")
    snapshot = record.get("parameters")
    check(isinstance(snapshot, dict) and digest_key_ok(snapshot),
            label + " must carry a parameter snapshot produced by this module")
    check(snapshot.get("scenario_id") == record.get("scenario_id"),
            label + " carries a parameter snapshot for a different scenario")
    check(snapshot.get("provider") == record.get("provider")
            and snapshot.get("provider_variant") == record.get("provider_variant"),
            label + " names a provider or variant its own parameter snapshot does not carry")
    observations = record.get("observations")
    check(isinstance(observations, list), label + " observations must be a list")
    if claims == "executed":
        check(retention != "none",
                label + " claims an executed run with no retention binding")
        _, _, _ = load_scenario(root, record["scenario_id"])
        evidence, _ = _load(root, SURFACES["evidence_claims"])
        row = next((b for b in evidence.get("bindings", [])
                    if isinstance(b, dict) and b.get("id") == record.get("binding")), None)
        check(row is not None,
                label + " cites a binding that is not in the evidence register: "
                + str(record.get("binding")))
        check(normalise_retention(row.get("retention")) == normalise_retention(retention)
                and row.get("revision") == record.get("revision"),
                label + " binding does not match the register's retention or revision")
        check(row.get("reproducible_in_tree") is True and row.get("artifact_digests"),
                label + " binding has no in-tree artifact digests; measured state at this revision "
                "is zero reproducible bindings, so an executed claim cannot be anchored yet")
    return record


def digest_key_ok(snapshot):
    return (snapshot.get("parameter_digest", "").startswith("sha256:")
            and snapshot.get("digests", {}).get("scenario", "").startswith("sha256:"))


class ObservationMismatch(ValueError):
    """Named so a test can assert that keyed observations are the only diffable form."""


def _observation_map(observations):
    """Key observations by their own ``name`` when they carry one, else by position.

    Index-keyed diffing hides which measurement moved, so a record whose observations are objects
    without names is refused rather than silently compared positionally.
    """
    if not observations:
        return {}
    if all(isinstance(row, dict) and row.get("name") for row in observations):
        keyed = {str(row["name"]): row.get("value") for row in observations}
        check(len(keyed) == len(observations), "observation names must be unique within a run")
        return keyed
    if all(not isinstance(row, dict) for row in observations):
        return {str(index): value for index, value in enumerate(observations)}
    raise ObservationMismatch(
        "observations are either scalars or named objects; an unnamed object cannot be diffed "
        "across runs")


def run_record_template(root, scenario_id, *, run_id, provider_name="functional-lab",
                        variant="baseline", retention="none"):
    """A structurally valid, deliberately unexecuted result record.

    The campaign fills ``observations`` from what the bench printed and raises ``claim_class`` only
    once the evidence register can anchor it. Everything it cannot yet say stays a fail-closed token
    instead of an empty string, so a half-filled record reads as unfinished rather than as a result.
    """
    snapshot = parameter_snapshot(root, scenario_id, provider_name=provider_name, variant=variant)
    return {
        "run_id": run_id, "scenario_id": scenario_id, "provider": provider_name,
        "provider_variant": variant, "clock_step_ms": snapshot["clock_step_ms"],
        "parameters": snapshot, "observations": [], "retention": retention, "binding": None,
        "revision": None, "operations_state": "NOT RUN", "terminal_result": "NOT RUN",
        "provider_health": "NOT RUN", "display_state": "NOT RUN",
        "claim_class": "platform_description", "run_state": "NOT RUN", "acceptance": "NOT RUN",
    }


def compare_runs(root, before, after):
    """Compare two virtual-lab result records without letting either invent an outcome.

    Differences are sorted into *parameter* differences (the runs are not comparable as a behavioural
    delta) and *observation* differences (what actually differs between the two records). The result
    carries ``verdict: NOT RUN`` and the hardware guard runs over the whole record on the way out, so
    a comparison cannot be the place where a virtual result quietly becomes a physical claim.
    """
    first = _validate_run_record(root, before, "before")
    second = _validate_run_record(root, after, "after")
    snapshot_diff = compare_snapshots(first["parameters"], second["parameters"])
    observation_diff = {}
    left = _observation_map(first["observations"])
    right = _observation_map(second["observations"])
    for key in sorted(set(left) | set(right)):
        before_present, after_present = key in left, key in right
        if (before_present != after_present
                or canonical(left[key]) != canonical(right[key])):
            difference = {"before": left.get(key, "<absent>"),
                          "after": right.get(key, "<absent>")}
            if before_present != after_present:
                # The printable absence marker can also be a real measured string.
                difference.update(before_present=before_present, after_present=after_present)
            observation_diff[key] = difference
    for field in ("provider", "provider_variant", "clock_step_ms", "scenario_id"):
        if first.get(field) != second.get(field):
            observation_diff["field:" + field] = {"before": first.get(field),
                                                 "after": second.get(field)}
    record = {
        "schema": COMPARISON_SCHEMA,
        "runs": {"before": first["run_id"], "after": second["run_id"]},
        "scenario_id": first["scenario_id"],
        "parameter_differences": snapshot_diff["differences"],
        "parameters_identical": snapshot_diff["identical"],
        "observation_differences": observation_diff,
        "comparable_as_behavioural_delta": snapshot_diff["identical"],
        "incomparable_reason": (None if snapshot_diff["identical"] else
                                "parameterization differs; see parameter_differences"),
        "claim_classes": {"before": first.get("claim_class", "platform_description"),
                          "after": second.get("claim_class", "platform_description")},
        "verdict": "NOT RUN",
        "run_state": "NOT RUN",
        "acceptance": "NOT RUN",
        "product_acceptance": "NOT RUN",
        "axes": {"operations": first.get("operations_state", "NOT RUN"),
                 "terminal_result": "NOT RUN",
                 "provider_health": first.get("provider_health", "NOT RUN"),
                 "frontend_display_state": first.get("display_state", "NOT RUN")},
        "scope": ("virtual software-only comparison; no hardware, physical-ECU, HIL or "
                  "production-vehicle equivalence is asserted or implied"),
        "unsupported": [{"item": "executed evidence",
                         "reason": "the committed evidence register reports zero in-tree artifact "
                                   "bindings at this revision",
                         "claim_class": "unavailable"}],
        "authorization": {"independent_review": "NOT_RUN", "release_authorization": "NOT_GRANTED"},
    }
    check(record["claim_classes"]["before"] != "executed"
            and record["claim_classes"]["after"] != "executed",
            "a comparison may not be the vehicle for an unbound executed claim")
    refuse_hardware_claim(record)
    return record


def snapshot_document(snapshot):
    """The printable snapshot, with no derived value recomputed from an implementation."""
    check(snapshot.get("schema") == SNAPSHOT_SCHEMA, "a parameter snapshot is required")
    text = canonical(snapshot)
    return {"snapshot_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "bytes": len(text.encode("utf-8")),
            "claim_class": snapshot["claim_class"], "run_state": snapshot["run_state"]}


def merge_draft(root, draft):
    """Validate a draft against the committed schema vocabulary and return it, unpersisted.

    Nothing is written. The caller's job is to move the bytes into
    ``simulation/virtual-lab/scenarios/`` through a reviewed change; this function's job is to make
    sure that if they do, the file is already schema-shaped, requirement-citing, evidence-empty and
    free of hardware language.
    """
    check(draft.get("schema") == CREATION_SCHEMA, "a scenario draft is required")
    check(draft.get("draft") is True, "only a draft carries this treatment")
    check(draft["id"] not in _committed_ids(root),
            "the draft id now collides with a committed scenario: " + draft["id"])
    for field in REQUIRED_SCENARIO_FIELDS:
        check(draft.get(field), "draft is missing a schema-required field: " + field)
    check(isinstance(draft["requirements"], list), "draft requirements must be a list")
    authority, _ = requirement_authority(root)
    for requirement in draft["requirements"]:
        check(str(requirement) in authority,
              "draft requirement citation does not resolve in the controlled requirement "
              "registers: " + str(requirement))
    check(draft.get("status") in DRAFT_STATUSES,
            "a draft cannot leave this module carrying a run status")
    evidence = draft.get("evidence") or {}
    check(not any(evidence.get(k) for k in ("execution_log", "observations", "artifacts")),
            "a draft cannot carry evidence; the hosted campaign produces that, not this module")
    _validate_steps(draft["steps"])
    refuse_hardware_claim(draft)
    return {"valid": True, "id": draft["id"], "bytes": len(canonical(draft).encode("utf-8")),
            "digest": digest(canonical(draft).encode("utf-8")),
            "status": draft["status"], "run_state": draft["run_state"],
            "written_to_disk": False,
            "target_path": SURFACES["scenario_directory"] + "/" + draft["id"].lower() + ".json"}


def refusal_kinds():
    """The two refusal classes this module can raise, for a caller that wants to catch both.

    Declined in its original form: a class body whose only member was a tuple existed so a test could
    name it, which is inert scaffolding. A function that returns the pair is reachable from the
    surface vocabulary and cannot be mistaken for a capability.
    """
    return (SurfaceRefusal, HardwareClaimRefusal)
