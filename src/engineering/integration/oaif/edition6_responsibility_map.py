# SPDX-License-Identifier: Apache-2.0
"""Z-WP04: which runtime component is responsible for each Edition 6 concept.

The mandate asks for a responsibility matrix, and a matrix written in prose rots silently: a cited
``path:line`` that no longer resolves still reads perfectly. This module therefore states the map as
data and pairs it with the checks that keep it honest.

Three properties make it usable as a gate rather than a comment:

* **The section list is read from the pinned schema, not from this table.**
  :func:`schema_sections` returns ``contract/edition6/bundle.schema.json#/properties``. A section that
  upstream adds and ZARC has not assigned shows up in :func:`unassigned_sections` and fails an
  authored case. The map cannot be complete by forgetting a row.
* **Every citation is verified against the source it names.** :func:`verify_citations` opens each
  file and checks the named symbol is declared there as a top-level ``class`` or ``def``. The line the
  published map prints is not stored in the table at all: :func:`resolve_anchor` recomputes it from the
  file on every read, so there is no line number for the map to get wrong. A fabricated or stale anchor
  is a refusal, not a plausible sentence.
* **Absence is a value, not a blank.** A concept with no implementation is recorded as
  ``NONE_EXISTS`` with an explicit capability disposition. That is a correct outcome and is stated as
  one, which is what makes ``no placeholder success`` checkable instead of aspirational.

Scope discipline: this maps responsibilities, it does not implement a universal adapter or a second
data model. Where a boundary already exists it is named and reused -- the generic admitted-bundle
section reader at ``edition6_timing_boundary.py:271`` is the extension point for sections that have
no consumer yet, precisely so nobody builds a parallel one.

Host-side versus target-side is recorded per row because the mandate's prose conflates them. The
target-side census in :func:`runtime_file_count` is counted from the tree at read time rather than
restated from a prose measurement, for the same reason the line numbers are: a written-in figure is
correct on the day it is typed and reads perfectly forever afterwards. The Python service surface
lives under ``src/engineering/``. Both axes appear below so a reader can tell a host projection from a
target-side guarantee, and a row that has no target-side counterpart says so instead of implying one.
"""
from __future__ import annotations

import json
import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[4]
#: The same schema in the form `authority.json` pins it and `authority.artifact_bytes` accepts.
SCHEMA_ARTIFACT = "edition6/bundle.schema.json"
SCHEMA_PATH = (REPO / "src" / "engineering" / "integration" / "oaif" / "contract"
               / "edition6" / "bundle.schema.json")

#: A row cites a real definition site. ``path`` is repository-relative; ``line`` is 1-based.
ANCHOR = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./-]*\.py$")

#: The only dispositions a responsibility row may carry when nothing implements it. An open-ended
#: string here would let "TODO" read as a plan.
DISPOSITIONS = (
    "IMPLEMENTED_IN_ZARC",            # a named anchor exists and is verified
    "NONE_EXISTS_DECLARED_UNCERTIFIED",  # upstream declares it, ZARC has no consumer: not a pass
    "NONE_EXISTS_OUT_OF_MANDATE_SCOPE",  # real-world / physical / production concerns, referred out
    "NONE_EXISTS_OWNED_BY_OTHER_LANE",   # another lane's file set, recorded not edited
)

#: Which axis a row's *output* belongs to. Z-WP04 §4 requires configuration to stay distinguishable
#: from observed execution in every record, so the map states it per row rather than leaving each
#: module to remember.
AXES = ("configuration", "observation", "both-kept-separate", "neither")

#: The Edition 6 admission rules, transcribed from OAIF ``154a75858:edition6/README.md`` (read by
#: pinned revision, not restated from ZARC behaviour) so each row can name the law it serves.
RULES = {
    1: "mapping", 2: "discovery", 3: "streams", 4: "timing", 5: "placement",
    6: "lifecycle", 7: "privacy and assurance", 8: "perception", 9: "registry",
}


def _row(concept, responsibility, target, anchor=None, symbol=None, axis="neither",
         rule=None, disposition="NONE_EXISTS_DECLARED_UNCERTIFIED", note=""):
    return {"concept": concept, "responsibility": responsibility, "target": target,
            "path": anchor, "symbol": symbol, "line": None, "axis": axis, "rule": rule,
            "disposition": disposition, "note": note}


#: The map. ``target`` names where the responsibility *should* live; ``path``/``symbol`` name where it
#: does. A row with ``path=None`` is an explicit absence, never a silent one.
RESPONSIBILITIES: tuple[dict, ...] = (
    _row("format", "Identify the bundle the whole run is pinned to, byte for byte.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/canonical.py", symbol="canonical",
         axis="configuration", rule=1, disposition="IMPLEMENTED_IN_ZARC",
         note="rfc8785 profile oaif-canonical-json/1; a software-version string, not this axis."),
    _row("contract", "Admit a candidate bundle and validate every member value against its "
                     "declaration, with no second copy of the type law.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/edition6_candidate.py",
         symbol="CandidateEnvironment", axis="configuration", rule=1,
         disposition="IMPLEMENTED_IN_ZARC",
         note="member() and validate_member_value() are the only admitted path; new modules wire to "
              "them rather than re-deriving a schema."),
    _row("timing", "Apply the declared-clock timing law to admitted rows and keep every operand "
                   "visible beside its total.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/edition6_timing_boundary.py",
         symbol="apply_timing_law", axis="both-kept-separate", rule=4,
         disposition="IMPLEMENTED_IN_ZARC",
         note="Expected arithmetic comes from README rule 4 and OAIF-verification e3abfa19:"
              "check.py:85-86, both read by pinned revision. Cross-clock alignment is refused outside "
              "one declared domain; OA-31 remains externalEvidence unassessed."),
    _row("delivery", "Project a typed reading with exact unit, quality and sequence, refusing a lossy "
                     "float route.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/edition6_data_projection.py", symbol="project",
         axis="observation", rule=1, disposition="IMPLEMENTED_IN_ZARC",
         note="source_stamp() carries source/epoch/sequence/timestamp/clock but historically no run "
              "or provenance axis; the peer and capture routes now carry both."),
    _row("session", "Hold one live exchange with an exact contract pin and a monotonic request "
                    "counter, and carry provenance across the layer boundary.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/edition6_peer_session.py", symbol="PeerSession",
         axis="both-kept-separate", rule=2, disposition="IMPLEMENTED_IN_ZARC",
         note="An undeclared provenance inventory is reported as NOT_DECLARED, never omitted."),
    _row("service", "Advertise what a provider actually supports and refuse a member it did not "
                    "declare.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/capabilities.py", symbol="advertise",
         axis="configuration", rule=2, disposition="IMPLEMENTED_IN_ZARC",
         note="lifecycle.py:137 service_registry is the inventory side of the same boundary."),
    _row("stream", "Bound retention and replay, and report a gap instead of silently skipping it.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/edition6_health_stream.py", symbol="HealthStream",
         axis="observation", rule=3, disposition="IMPLEMENTED_IN_ZARC",
         note="Capacity and lifetime drops are counted; durability is stated false rather than "
              "implied. A sample buffered with no open session cannot become live on resume."),
    _row("mapping", "Preserve unit and meaning exactly across a signal mapping and refuse a lossy "
                    "intersection.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/contracts.py", symbol="supported_members",
         axis="configuration", rule=1, disposition="IMPLEMENTED_IN_ZARC",
         note="Unit and meaning are read off the admitted bundle at the point of use; no module "
              "restates them as a constant."),
    _row("model", "State named types, members and ranges once, as the definition the other rows read.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/model.py", symbol="Member",
         axis="configuration", rule=1, disposition="IMPLEMENTED_IN_ZARC"),
    _row("profiles", "Report profile conformance as a scoped claim with its own limits, never as a "
                     "qualification.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/authority.py", symbol="profiles",
         axis="configuration", rule=1, disposition="IMPLEMENTED_IN_ZARC",
         note="authority.py is owned by the authority lane; cited read-only, not edited here."),
    _row("extensions", "Require a declared extension to be understood before it is relied on.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/model.py", symbol="RequiredExtension",
         axis="configuration", rule=None, disposition="IMPLEMENTED_IN_ZARC"),
    _row("registry", "Pin a namespace prefix and the exact contract digest for a published name.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/negotiation.py", symbol="registry_pins",
         axis="configuration", rule=9, disposition="IMPLEMENTED_IN_ZARC",
         note="Publisher authority remains external upstream; nothing here authenticates a publisher."),
    _row("update", "Classify a contract change so a consumer knows which side sections moved.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/evolution.py", symbol="classify",
         axis="configuration", rule=6, disposition="IMPLEMENTED_IN_ZARC"),
    _row("inventory", "Enumerate the installed set a lifecycle evaluation compares against.",
         "host / engineering.integration.oaif",
         anchor="src/engineering/integration/oaif/lifecycle.py", symbol="service_registry",
         axis="configuration", rule=6, disposition="IMPLEMENTED_IN_ZARC",
         note="One inventory per node is upstream's rule; the node identity itself is not resolved "
              "in this package."),

    # --- Explicit absences. These rows are the point of the matrix. ---
    _row("package", "Give an installable source package a unique ID and evaluate an update against "
                    "the node inventory it lands on.",
         "host / engineering.integration.oaif",
         axis="configuration", rule=6, disposition="NONE_EXISTS_DECLARED_UNCERTIFIED",
         note="lifecycle.py covers clock anchors and sequence transitions, which are not package "
              "lifecycle; there is no Edition 6 consumer of the package[] rows. Upstream adds that "
              "migration and rollback digests merely identify external artifacts and their "
              "effectiveness is untested, so an absent row here is the honest state, not a gap to "
              "paper over with a stub."),
    _row("node", "Resolve a unique node identity and aggregate its placements.",
         "target-side runtime, or the provider lane's host scheduler",
         axis="configuration", rule=5,
         disposition="NONE_EXISTS_OWNED_BY_OTHER_LANE",
         note="No Edition 6 admitted-bundle node resolver exists in integration/oaif. The Genesis "
              "six-node topology is the genesis lane's (Z-WP07); provider identity is the provider "
              "lane's (Z-WP05). Recorded as a cross-lane dependency, not built twice here."),
    _row("deployment", "Reject unknown nodes, mismatched contract pins and overcommitment.",
         "host / provider orchestration",
         axis="configuration", rule=5, disposition="NONE_EXISTS_OWNED_BY_OTHER_LANE",
         note="Admission rule 5 has no consumer in integration/oaif. grep for a placement evaluator "
              "over an admitted bundle returns nothing; unrelated platform code uses the same word "
              "for its own domain and is not this section."),
    _row("machine", "Bind a placement to a machine-class resource.",
         "host / provider orchestration", axis="configuration", rule=5,
         disposition="NONE_EXISTS_OWNED_BY_OTHER_LANE",
         note="In the pinned schema machine[] is a per-member state declaration (member, initial, "
              "states, transitions), and contract/edition6/links.json and typed.json each vendor one "
              "such row; no Edition 6 reader in integration/oaif takes the section -- BOUNDED_SECTIONS "
              "in edition6_timing_boundary.py is (\"timing\", \"delivery\"), so _rows() is never "
              "called with \"machine\". Binding a placement to a machine-class resource is the "
              "provider lane's (Z-WP05) orchestration job, recorded here as a cross-lane absence."),
    _row("link", "State a link's loss and ordering properties as declared quantities.",
         "host / engineering.simulation link providers",
         axis="both-kept-separate", rule=3, disposition="NONE_EXISTS_DECLARED_UNCERTIFIED",
         note="links.json is vendored and digest-pinned, but no Edition 6 consumer reads its rows. "
              "The reusable extension point is _rows() at edition6_timing_boundary.py:271 -- adding a "
              "second section reader would be the parallel data model the mandate forbids."),
    _row("assurance", "Reference hazards, safe states and evidence without turning a schema pass into "
                      "a review decision.",
         "host / governance lane",
         axis="configuration", rule=7, disposition="NONE_EXISTS_OWNED_BY_OTHER_LANE",
         note="Upstream states acceptance establishes neither legal compliance nor a review "
              "decision. release_gates.py exists in this package but binds gate comparison, not the "
              "assurance section rows."),
    _row("privacy", "Require declared consent for an export.",
         "host / governance lane", axis="configuration", rule=7,
         disposition="NONE_EXISTS_OUT_OF_MANDATE_SCOPE",
         note="Production privacy and cybersecurity implementation are outside this mandate: this "
              "lane performs none of it and records no external engagement, so the referral is a "
              "scope boundary and not a hand-off anybody agreed to. A virtual-only demo declares no "
              "personal export, so the consent rule has nothing to gate here."),
    _row("power", "Report a power budget and a measured draw as separate quantities.",
         "target-side runtime / measurement lane",
         axis="both-kept-separate", rule=None, disposition="NONE_EXISTS_DECLARED_UNCERTIFIED",
         note="No Edition 6 power consumer exists. time_units.measurement_pair is the shape any "
              "future one must use, so a budget can never be printed as a result."),
    _row("twin", "Carry a digital-twin binding for an observed entity.",
         "host / interop lane", axis="observation", rule=None,
         disposition="NONE_EXISTS_DECLARED_UNCERTIFIED",
         note="Z-WP09's expected outcome for this catalogue entry is UNSUPPORTED, stated as correct."),
    _row("perception", "Refuse normal admission below a declared confidence threshold.",
         "target-side runtime (C core inference gate)",
         axis="observation", rule=8, disposition="NONE_EXISTS_OWNED_BY_OTHER_LANE",
         note="Target-side surface: src/runtime/core/include/zarc/ai_gate.h and "
              "advisory_inference.h carry the C implementation. No Python Edition 6 consumer reads "
              "the perception rows; conflating the two would read a host stub as a native guarantee."),
)

#: Provider kinds that reach these paths, with the disposition Z-WP04 §4 demands for each. An
#: unsupported kind must be refused by name rather than falling through to a default that behaves
#: like support.
PROVIDER_DISPOSITIONS: tuple[dict, ...] = (
    {"provider": "virtual-in-process", "axis": "observation",
     "disposition": "SUPPORTED_SYNTHETIC_ONLY",
     "limits": "Values are authored, not observed. hardware_inference is NOT_PERMITTED."},
    {"provider": "recorded-capture", "axis": "observation",
     "disposition": "SUPPORTED_RECORDED_ONLY",
     "limits": "A retained capture is `recorded`; a live claim on this route is refused by name."
                " Bytes already closed cannot become an observation of a running target:"
                " hardware_inference is NOT_PERMITTED."},
    {"provider": "local-socket-peer", "axis": "both-kept-separate",
     "disposition": "SUPPORTED_TYPED_LOCAL_ONLY",
     "limits": "Typed local observation, never stream replay; producer authenticity NOT_ESTABLISHED."},
    {"provider": "external-hardware", "axis": "observation",
     "disposition": "UNSUPPORTED_OUT_OF_MANDATE_SCOPE",
     "limits": "Real-world actuation and physical deployment are outside this mandate; referred to "
               "qualified specialists. No token in this repository may report a synthetic value as "
               "observed hardware."},
    {"provider": "unrecognised", "axis": "neither", "disposition": "REFUSED_NO_DEFAULT",
     "limits": "An unknown provider kind has no entry here and must be refused rather than "
               "inheriting the nearest supported behaviour."},
)


def schema_sections() -> tuple[str, ...]:
    """Every bundle section the pinned schema declares, read from the vendored bytes.

    The bytes are taken from the package's one authority reader rather than by opening
    :data:`SCHEMA_PATH`. The schema is digest-pinned upstream material: a reader that opens it directly
    skips the re-hash, so a hand-edited vendored schema would silently change which Edition 6 concepts
    this map calls unassigned, and `oaif6_vendor.reader_findings` (the Z-WP02.4 single-reader rule)
    refuses a second resolver of the pinned corpus. The two spellings of the location are then required
    to name the same file, so the path this module reports and the artifact the authority reads cannot
    drift apart -- which is the failure mode an earlier revision of this file had, where the computed
    root resolved to `src/src/...` and named a file that never existed.
    """
    from engineering.integration.oaif import authority  # noqa: PLC0415 (single reader of pinned bytes)

    if SCHEMA_PATH != authority.CONTRACT / SCHEMA_ARTIFACT:
        raise ValueError(f"{SCHEMA_PATH}: the path this map states is not the corpus artifact "
                         f"{authority.CONTRACT / SCHEMA_ARTIFACT} the authority reads")
    schema = json.loads(authority.artifact_bytes(SCHEMA_ARTIFACT).decode("utf-8"))
    return tuple(sorted(schema["properties"]))


def unassigned_sections() -> tuple[str, ...]:
    """Sections upstream declares that this map says nothing about -- a refusal list, not a TODO."""
    mapped = {row["concept"] for row in RESPONSIBILITIES}
    return tuple(s for s in schema_sections() if s not in mapped)


def verify_citations(*, rows=RESPONSIBILITIES) -> list[dict]:
    """Check every citation resolves, so a stale anchor fails instead of reading well.

    Returns one finding per problem and an empty list when the map is sound. Deliberately returns
    rather than raising: the authored cases assert emptiness and get a named diff on failure.
    """
    findings: list[dict] = []
    for row in rows:
        concept, anchor = row["concept"], row["path"]
        if row["disposition"] != "IMPLEMENTED_IN_ZARC":
            if anchor is not None or row["symbol"] is not None:
                findings.append({"concept": concept,
                                 "problem": "a non-implemented row must not carry an anchor"})
            if row["disposition"] not in DISPOSITIONS:
                findings.append({"concept": concept, "problem": "unknown disposition"})
            if row["axis"] not in AXES:
                findings.append({"concept": concept, "problem": "unknown axis"})
            continue
        if anchor is None or row["symbol"] is None:
            findings.append({"concept": concept, "problem": "an implemented row needs path+symbol"})
            continue
        if not ANCHOR.match(anchor):
            findings.append({"concept": concept, "problem": f"path {anchor!r} is not a .py anchor"})
            continue
        target = REPO / anchor
        if not target.is_file():
            findings.append({"concept": concept, "problem": f"{anchor} does not exist"})
            continue
        lines = target.read_text(encoding="utf-8").splitlines()
        declared = [i for i, text in enumerate(lines, 1)
                    if re.match(r"^(?:class|def)\s+" + re.escape(row["symbol"]) + r"\b", text)]
        if not declared:
            findings.append({"concept": concept,
                             "problem": f"{anchor} declares no top-level {row['symbol']}"})
    return findings


def resolve_anchor(row: dict) -> int | None:
    """The 1-based line where a row's symbol is actually declared, or ``None``.

    Computed from the source on every call rather than stored in the table. A literal line number in the
    map would be the exact rot this module exists to prevent: the file edits, the number drifts, and the
    citation still reads perfectly.
    """
    anchor, symbol = row.get("path"), row.get("symbol")
    if not anchor or not symbol or not ANCHOR.match(anchor):
        return None
    target = REPO / anchor
    if not target.is_file():
        return None
    pattern = re.compile(r"^(?:class|def)\s+" + re.escape(symbol) + r"\b")
    for index, text in enumerate(target.read_text(encoding="utf-8").splitlines(), 1):
        if pattern.match(text):
            return index
    return None


#: The target-side runtime tree the matrix names as the counterpart to the Python host surface.
TARGET_RUNTIME_DIR = "src/runtime/core"
TARGET_RUNTIME_PATH = REPO / TARGET_RUNTIME_DIR


def runtime_file_count(tree: pathlib.Path = TARGET_RUNTIME_PATH) -> int:
    """How many files the named tree holds, counted at read time.

    Defaults to the target-side runtime, and takes the tree as an argument so a caller (or the
    authored case) can point it somewhere else and watch the answer move.

    Deliberately a working-tree count, not a git-index count: this package ships in a wheel with no
    ``git`` and no ``.git``, and a figure that cannot be re-derived by every consumer is the same
    invention as a figure typed into prose. The earlier revision published the literal ``387`` taken
    from ``docs/governance/oaif6-candidate-surface-guide-2026-12-28.md:43``, which measured the tree at
    *that* revision; the tree this module reads has grown since and the number was never re-taken.

    A missing tree is a ``ValueError``, not a zero: reporting an empty census for a directory the map
    names as the target-side runtime would be the silent default this module exists to refuse.
    """
    if not tree.is_dir():
        raise ValueError(f"{tree}: the tree this census names does not exist")
    return sum(1 for path in tree.rglob("*") if path.is_file())


def matrix() -> dict:
    """The whole map, with its own soundness state, for a consumer that must not trust it blindly."""
    findings = verify_citations()
    unassigned = unassigned_sections()
    return {
        "schema": "zarc.oaif6-responsibility-matrix/1",
        "pinned_specification": "OAIF 154a75858 (edition 6.0.0 candidate)",
        "sections_declared_by_schema": list(schema_sections()),
        "sections_unassigned": list(unassigned),
        "rows": [dict(row, line=resolve_anchor(row)) for row in RESPONSIBILITIES],
        "provider_dispositions": [dict(row) for row in PROVIDER_DISPOSITIONS],
        "counts": {
            "rows": len(RESPONSIBILITIES),
            "implemented": sum(1 for r in RESPONSIBILITIES
                               if r["disposition"] == "IMPLEMENTED_IN_ZARC"),
            "none_exists": sum(1 for r in RESPONSIBILITIES
                               if r["disposition"].startswith("NONE_EXISTS")),
        },
        # A map with unresolved citations is not a map. Stated in the payload so a consumer cannot
        # read the rows as vetted when they are not.
        "citation_findings": findings,
        "verified": not findings and not unassigned,
        "runtime_split": {
            "target_side": {"path": TARGET_RUNTIME_DIR + "/", "files_at_read_time": runtime_file_count(),
                            "count_basis": "working-tree files under the named path at read time,"
                                           " not the git index",
                            "kind": "C/Zephyr embedded runtime core, not a Python package"},
            "host_side": {"path": "src/engineering/",
                          "kind": "Python realization and service surface"},
        },
        "limitations": [
            "Row dispositions record responsibility, not conformance. Nothing here is a normative "
            "admission: normative_admission NOT_APPROVED.",
            "None of these rows was executed on real hardware; virtual and synthetic only.",
            "Citations are verified against the working tree at read time and are re-checked by an "
            "authored case, not by this module asserting success.",
        ],
        "acceptance": "NOT RUN",
    }


__all__ = ["REPO", "SCHEMA_PATH", "SCHEMA_ARTIFACT", "DISPOSITIONS", "AXES", "RULES",
           "TARGET_RUNTIME_DIR", "RESPONSIBILITIES",
           "PROVIDER_DISPOSITIONS", "schema_sections", "unassigned_sections",
           "verify_citations", "resolve_anchor", "runtime_file_count", "matrix"]
