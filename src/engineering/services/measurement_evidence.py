"""Evidence-classed observation identity and provenance for measurement data services.

Z-WP11 data-services layer. The classes below are the only admitted way to say where an
observation came from; the separation is enforced by these functions, not by documentation.
A recorded fixture cannot satisfy a live-evidence slot, a synthetic result cannot be exported
as measured behaviour, and an absent observation stays ``unavailable`` instead of defaulting.

Field sets whose ``schema`` begins with ``zarc-studio.`` are the frontend's own contract, read
from ZARC-Studio main ``b60e3241dac3231c570d2de249052ef7a1b79b6f`` (``core/contracts.mjs:1120``,
``:1132``, ``lab/measurement.mjs:29`` provenance validator, ``diagnostics/session.mjs:19``), and
are carried in the frontend's camelCase verbatim so the two sides can be compared field for
field. ZARC-owned records use snake_case. ``src/engineering/services/diagnostic_identity.py:8``
is the existing seven-axis diagnostic identity; it is reused, not re-derived.
"""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import re

from engineering.local_exchange.serialization import sha256_object
from .composition import validate_exact_fields
from .deployment import valid_digest

# The four admitted evidence classes. Rank is authority, not recency.
EVIDENCE_CLASSES = ("unavailable", "synthetic", "recorded", "live")
EVIDENCE_RANK = {"unavailable": 0, "synthetic": 1, "recorded": 2, "live": 3}
# Studio's information classes (diagnostics/session.mjs:19) are finer than ours on the
# synthetic axis: SYNTHETIC and SIMULATED both fold onto "synthetic". The finer label is
# carried explicitly in ``basis`` and is never inferred from the class.
STUDIO_INFORMATION_CLASSES = ("SYNTHETIC", "SIMULATED", "RECORDED", "MEASURED")
EVIDENCE_TO_INFORMATION = {"unavailable": None, "synthetic": ("SYNTHETIC", "SIMULATED"),
                           "recorded": "RECORDED", "live": "MEASURED"}
BASIS_BY_INFORMATION = {"SYNTHETIC": "synthetic", "SIMULATED": "synthetic",
                        "RECORDED": "recorded", "MEASURED": "live"}
INFORMATION_TO_EVIDENCE = {"SYNTHETIC": "synthetic", "SIMULATED": "synthetic",
                           "RECORDED": "recorded", "MEASURED": "live"}

# Frontend contract axes (core/contracts.mjs:1120 EXECUTION_MODES, :1133 identity shape).
EXECUTION_IDENTITY_FIELDS = ("version", "workspaceId", "projectId", "sessionGeneration",
                             "sessionId", "providerId", "mode")
EXECUTION_MODES = ("synthetic", "recorded", "native-host", "emulated")
PROVENANCE_FIELDS = ("providerVersion", "sourceRevision", "artifactSha256", "origin")

MAX_TEXT = 256
SEMVER = re.compile(r"\d+\.\d+\.\d+")
GIT_REVISION = re.compile(r"[0-9a-f]{40}")
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}")
CAMEL_NAMESPACE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,95}")
# A mode may not be spoken of as evidence unless the class behind it is stated.
# A mode states what kind of session produced the data; ``unavailable`` is admissible anywhere,
# because an absent observation is a fact about the data, not about the session.
MODE_TO_EVIDENCE = {"synthetic": ("synthetic", "unavailable"),
                    "recorded": ("recorded", "live", "unavailable"),
                    "native-host": ("recorded", "live", "unavailable"),
                    "emulated": ("synthetic", "recorded", "unavailable")}

# Physical target operation is outside this mandate (SHARED.md, scope boundary). Anything that
# would write to, actuate or qualify a real target is refused here by name, at the one place
# every data service passes through, rather than being left to each caller's good intentions.
OUT_OF_SCOPE_OPERATIONS = {
    "target_actuation": "physical target actuation is outside this mandate",
    "ecu_write": "writing a physical ECU is outside this mandate",
    "calibration_download": "transferring calibration to physical target hardware is outside this mandate",
    "clear_dtc_on_target": "clearing fault memory on a physical target is outside this mandate",
    "hardware_qualification": "independent hardware qualification is outside this mandate",
    # Carries the canonical boundary clause like its siblings, because this dict is the one
    # scope-boundary vocabulary every data service refuses through; the specific evidence law is
    # kept with it, so nothing that the old text told the caller is lost. Governance states the
    # boundary in these words for exactly this case: the interop ledger's claim refusal reads
    # "Operating a real vehicle network is outside this mandate"
    # (oaif6-interop-capability-ledger-2026-12-28.json:1645) and its tier ceiling law reads "No row
    # may claim target behavior at any tier ... real targets are outside this mandate" (:62), and
    # the studio operation matrix files this under ``not_in_scope_recorded`` while describing the
    # boundary as "outside this mandate, per SHARED.md scope boundary" (:373, :381).
    "real_vehicle_claim": "a real vehicle capability cannot be claimed from virtual evidence, which "
                          "is outside this mandate",
}


class MeasurementRejection(ValueError):
    """Refusal that names the constraint it protects."""

    def __init__(self, reason, *, constraint):
        super().__init__(reason)
        self.constraint = constraint


def reject(reason, *, constraint):
    raise MeasurementRejection(reason, constraint=constraint)


def bounded_text(value, maximum=MAX_TEXT):
    return (isinstance(value, str) and 0 < len(value) <= maximum
            and value.isascii() and all(32 <= ord(char) < 127 for char in value))


def identifier(value):
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


def require(condition, reason, *, constraint="observation-identity"):
    if not condition:
        reject(reason, constraint=constraint)


def validate_execution_identity(identity):
    """The frontend's seven execution axes, exactly (core/contracts.mjs:1133)."""
    validate_exact_fields(identity, EXECUTION_IDENTITY_FIELDS, source="execution identity")
    require(identity["version"] == 1, "unsupported execution identity version")
    for key in ("workspaceId", "projectId", "sessionId", "providerId"):
        require(identifier(identity[key]), "invalid execution identity field: " + key)
    require(type(identity["sessionGeneration"]) is int and identity["sessionGeneration"] >= 0,
            "invalid session generation")
    require(identity["mode"] in EXECUTION_MODES, "unknown execution mode")
    return deepcopy(identity)


def validate_provenance(provenance):
    """Provider provenance, exactly the frontend's four fields (lab/measurement.mjs:29-33)."""
    validate_exact_fields(provenance, PROVENANCE_FIELDS, source="provenance")
    require(isinstance(provenance["providerVersion"], str)
            and SEMVER.fullmatch(provenance["providerVersion"]) is not None,
            "provider version is not a pinned semver", constraint="provenance")
    revision = provenance["sourceRevision"]
    require(revision is None or (isinstance(revision, str)
                                 and GIT_REVISION.fullmatch(revision) is not None),
            "source revision is neither null nor a git object id", constraint="provenance")
    artifact = provenance["artifactSha256"]
    require(artifact is None or valid_digest(artifact), "artifact fingerprint is neither null "
            "nor a lowercase SHA-256", constraint="provenance")
    require(bounded_text(provenance["origin"]), "provenance origin text is required",
            constraint="provenance")
    return deepcopy(provenance)


def evidence_class_for(identity, evidence_class, basis=None):
    """Bind a class to an execution mode and, for synthetic evidence, an explicit basis."""
    require(evidence_class in EVIDENCE_CLASSES,
            "unknown evidence class: " + repr(evidence_class), constraint="evidence-class")
    axes = validate_execution_identity(identity)
    require(evidence_class in MODE_TO_EVIDENCE[axes["mode"]],
            "evidence class " + evidence_class + " is not admissible for execution mode "
            + axes["mode"], constraint="evidence-class")
    if evidence_class == "synthetic":
        require(basis in ("SYNTHETIC", "SIMULATED"),
                "synthetic evidence must declare its basis as SYNTHETIC or SIMULATED; it is "
                "never inferred", constraint="evidence-class")
    elif basis is not None:
        require(INFORMATION_TO_EVIDENCE.get(basis) == evidence_class,
                "declared basis " + str(basis) + " contradicts evidence class " + evidence_class,
                constraint="evidence-class")
    return axes, basis


def admit(slot_class, provided_class):
    """Structural rule: a slot is filled only by evidence of its own class.

    The mandate's minimum is that recorded must not satisfy live. Exact matching is stricter and
    chosen deliberately: it also stops live evidence from being laundered into a synthetic-only
    comparison, which would silently change what a regression case proves.
    """
    require(slot_class in EVIDENCE_CLASSES, "unknown evidence slot: " + repr(slot_class),
            constraint="evidence-class")
    require(provided_class in EVIDENCE_CLASSES, "unknown evidence class: " + repr(provided_class),
            constraint="evidence-class")
    if provided_class == slot_class:
        return provided_class
    gap = EVIDENCE_RANK[slot_class] - EVIDENCE_RANK[provided_class]
    why = ("would upgrade the evidence" if gap > 0 else "would downgrade the evidence")
    reject("evidence class " + provided_class + " cannot fill a " + slot_class
           + " slot: it " + why + "; recorded fixtures never satisfy live slots",
           constraint="evidence-class")


def strongest(classes):
    """Weakest-meaning rule for a bundle label, mirroring the frontend's own check.

    A bundle must be labelled with the strongest class actually present in its classed parts
    (Studio-parity-basis ``diagnostics/export.mjs:59-63``); a relabelled bundle is refused.
    """
    values = list(classes)
    require(bool(values), "no classed evidence to summarise", constraint="evidence-class")
    for value in values:
        require(value in EVIDENCE_CLASSES, "unknown evidence class: " + repr(value),
                constraint="evidence-class")
    return max(values, key=lambda value: EVIDENCE_RANK[value])


def require_not_physical(operation):
    """Refuse a physical target operation by name, saying why, before any data work happens."""
    require(isinstance(operation, str), "operation name required")
    if operation in OUT_OF_SCOPE_OPERATIONS:
        reject("operation " + operation + " refused: " + OUT_OF_SCOPE_OPERATIONS[operation],
               constraint="scope-boundary")
    return operation


def envelope(kind, evidence_class, identity, provenance, payload_sha256, *, basis=None,
             recorder=None, count=0, truncated=False):
    """A ZARC-owned wrapper: every value that crossed a layer carries its source and provenance.

    ``recorder`` names the authoritative recorder, which ZARC-ENG-016 requires to be separable
    from engineering exports and simulations.
    """
    axes, basis = evidence_class_for(identity, evidence_class, basis)
    require(valid_digest(payload_sha256), "payload fingerprint required", constraint="provenance")
    require(type(count) is int and count >= 0, "invalid retained count", constraint="provenance")
    require(isinstance(truncated, bool), "truncation must be explicit", constraint="provenance")
    require(recorder is None or identifier(recorder), "invalid recorder identity",
            constraint="provenance")
    if evidence_class == "unavailable":
        require(count == 0, "unavailable evidence retains nothing", constraint="evidence-class")
    return {"schema": "zarc.measurement-envelope/1", "kind": kind,
            "evidence_class": evidence_class, "basis": basis,
            "information_class": {"synthetic": basis, "recorded": "RECORDED", "live": "MEASURED",
                                  "unavailable": None}[evidence_class],
            "identity": axes, "provenance": validate_provenance(provenance),
            "recorder": recorder, "payload_sha256": payload_sha256, "retained": count,
            "truncated": truncated, "physical_authority": False, "acceptance": "NOT RUN"}


def envelope_sha256(record):
    return sha256_object(record)
