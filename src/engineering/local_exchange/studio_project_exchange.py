# SPDX-License-Identifier: Apache-2.0
"""Z-WP10 — versioned Studio project and configuration exchange for the virtual lab.

Three things this replaces, measured at this revision:

1. **Project exchange had no version negotiation.** `studio_project.py:25` pins one literal
   ``SCHEMA = "zarc.local-studio-project/1"`` and `project()` at `:50-66` refuses anything whose
   ``schema`` is not byte-equal to it. Meanwhile `interfaces/schemas/local-engineering/registry.json`
   already carries the estate's versioning convention — ``{current, supported_major, file}`` per
   record type — and the project type is simply absent from it. So a Studio holding the previous or
   next project shape gets the same "Invalid project fields"/"Unsupported project schema" answer as a
   corrupt file, and there is no reversible path from either.
2. **Configuration had no authored/deployed/synthetic separation.** The mandate requires those three
   to stay visibly distinct; nothing in the exchange layer labelled which class a document belonged
   to, so a synthetic lifecycle example could be read back as observed deployed state.
3. **Build and result records were not identity-bound.** `studio_project.py:71-80` `plan()` seals a
   record but the seal covers the plan only; there is no binding from a build record to the project
   revision, the provider profile and the artifact inventory it produced, so a result could not be
   cited without its inputs.

This module implements the exchange inside the scope the estate actually supports: **virtual and
synthetic only**. It never claims a physical deployment or a production configuration update —
`DEPLOYMENT_POSTURE` says so in the records themselves, and every record carries
``deployed: False`` / ``production_update: False`` rather than omitting the field, because an absent
field is what a reader quietly defaults to true.

Version rules, kept separate from failure rules
-----------------------------------------------
Four different conditions produce four different answers, and none of them is "failed operation":

* ``unsupported_major`` — the version axis is legible but outside `supported_major`. Nothing is
  migrated, nothing is loaded; the response names the admitted set.
* ``unknown_version`` — the version string is not well-formed at all. Distinct from the above:
  "01.0.0" is not an unsupported version, it is an unreadable one.
* ``incompatible_configuration`` — the version is admitted but a required capability the document
  asserts is not implemented here. Refused rather than partially honoured.
* ``malformed`` — structurally invalid against the envelope.

Explicit refusal for unknown or incompatible configuration is a requirement, not a nicety: the
default failure mode of an exchange layer is to ignore the field it does not understand and produce
a plausible-looking record.

Reversibility
-------------
`migrate_project` returns a forward document, a reverse document and a digest triple. The reverse is
not best-effort: `apply_migration` verifies that re-migrating backwards reproduces the original
``document_sha256`` byte for byte, and refuses a migration whose inverse would not round-trip. A
migration that cannot state its own inverse is not offered.

Nothing here executes, deploys, or observes hardware. `acceptance` stays ``NOT RUN``.
"""
from __future__ import annotations

import hashlib
import json
import re

from .serialization import canonical_bytes

MODULE_IDENTITY = "zarc.studio-project-exchange/1"

#: The estate's versioning convention, mirrored from
#: `interfaces/schemas/local-engineering/registry.json`: one current version, a list of admitted
#: major versions, and no implicit acceptance of anything else.
REGISTRY = {
    "project": {"current": "2.0.0", "supported_major": [1, 2]},
    "configuration": {"current": "2.0.0", "supported_major": [1, 2]},
    "build-record": {"current": "1.0.0", "supported_major": [1]},
    "result-record": {"current": "1.0.0", "supported_major": [1]},
    "artifact-descriptor": {"current": "1.0.0", "supported_major": [1]},
    "change-impact": {"current": "1.0.0", "supported_major": [1]},
}

#: Record types this revision can read a document of. The claim is derived from the single
#: dispatch table in `VALIDATORS` (defined beside `validate_configuration`), so a type that is
#: declared in `REGISTRY` but has no validator here reports `implemented_here: False` instead of a
#: constant true. `IMPLEMENTED_TYPES` is bound there, before any caller can reach `resolve`.

SHA1_HEX = re.compile(r"\A[0-9a-f]{40}\Z")
SHA256_HEX = re.compile(r"\A[0-9a-f]{64}\Z")
VERSION = re.compile(r"\A(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\Z")
#: The schema string `validate_project` copies from the document it read into the record it emits.
SCHEMA_NAME = re.compile(r"\Azarc\.[a-z][a-z0-9-]*/(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\Z")
IDENT = re.compile(r"\A[A-Z]{2,12}-[A-Z0-9][A-Z0-9-]{0,58}\Z")

#: The three provenance classes the mandate requires to stay visibly separate. A document declares
#: exactly one; `assert_single_class` refuses a mixture, and no code path converts between them.
PROVENANCE_CLASSES = ("authored", "observed-deployed", "synthetic-lifecycle-example")
PROVENANCE_CLASS_MEANING = {
    "authored": "written by an engineer as intended configuration; not evidence of any deployment",
    "observed-deployed": "read back from a system that is actually running; never produced here",
    "synthetic-lifecycle-example": "a generated example used to exercise lifecycle transitions",
}

#: Stated in every record. Physical deployment and production configuration update are outside this
#: mandate (SHARED.md scope boundary) and are recorded as excluded rather than left unstated.
DEPLOYMENT_POSTURE = {
    "execution_domain": "virtual-only",
    "deployed": False,
    "production_update": False,
    "physical_actuation": "NOT_IN_SCOPE",
    "posture": ("virtual and synthetic evidence only; no physical deployment, no production "
                "configuration update, no real vehicle capability is implied"),
}

#: Refusal causes. Four distinct answers for four distinct conditions; see the module docstring.
REFUSAL_CAUSES = ("unsupported_major", "unknown_version", "incompatible_configuration",
                  "malformed", "unknown_record_type", "irreversible_migration")

MAX_DOCUMENT_BYTES = 2_000_000
MAX_LABEL = 120


class ExchangeRefusal(ValueError):
    """A refusal that names its own cause, so a caller never has to guess which of four it got."""

    def __init__(self, cause, message, **details):
        super().__init__(message)
        self.cause = cause
        self.message = message
        self.details = details


def _require(ok, message, cause="malformed", **details):
    if not ok:
        raise ExchangeRefusal(cause, message, **details)


def _text(value, field, maximum=MAX_LABEL):
    _require(type(value) is str and 1 <= len(value) <= maximum and value == value.strip(),
             field + " must be bounded non-empty text without padding")
    return value


def document_sha256(value) -> str:
    """Canonical, key-sorted digest — the same discipline `studio_project.seal` uses."""
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def parse_version(text, field="schema"):
    """Split a version into (major, minor, patch). An unreadable version is never an unsupported one."""
    _require(type(text) is str, field + " must state a version string", "unknown_version")
    match = VERSION.match(text)
    if match is None:
        raise ExchangeRefusal("unknown_version",
                             field + " states " + repr(text)[:60]
                             + " which is not major.minor.patch",
                             stated=text)
    return tuple(int(part) for part in match.groups())


def schema_identifier(text):
    """Split `zarc.thing/1.2.3` into (record_type, version). Refuses a shape it cannot read."""
    _require(type(text) is str and text.startswith("zarc.") and text.count("/") == 1,
             "schema must look like zarc.<record_type>/<version>", "unknown_version", stated=text)
    name, _, version = text[len("zarc."):].partition("/")
    _require(bool(re.match(r"\A[a-z][a-z0-9-]*\Z", name)),
             "schema names an unreadable record type", "unknown_version", stated=text)
    return name, version


def resolve(record_type, version_text):
    """Decide whether a record type at a version can be handled, without touching the document.

    Returns a decision record rather than raising, so a caller can distinguish "we have never heard
    of this type" from "this type exists but this version is outside the admitted majors".
    """
    if record_type not in REGISTRY:
        return {"record_type": record_type, "version": version_text, "admitted": False,
                "cause": "unknown_record_type",
                "reason": "the exchange registry declares no record type "
                          + repr(record_type)[:60],
                "implemented_here": False}
    bounds = REGISTRY[record_type]
    # The contract above is a returned decision, never an exception, so an unreadable version is
    # reported here rather than propagated from `parse_version`: "never seen this major" and "that is
    # not a version" stay two different answers and a caller can read both without a try/except.
    try:
        major, _minor, _patch = parse_version(version_text)
    except ExchangeRefusal as refusal:
        return {"record_type": record_type, "version": version_text, "admitted": False,
                "cause": refusal.cause, "reason": refusal.message,
                "stated": refusal.details.get("stated"),
                "implemented_here": record_type in IMPLEMENTED_TYPES}
    if major not in bounds["supported_major"]:
        return {"record_type": record_type, "version": version_text, "admitted": False,
                "cause": "unsupported_major",
                "reason": "major " + str(major) + " is outside the admitted set "
                          + str(list(bounds["supported_major"])),
                "implemented_here": record_type in IMPLEMENTED_TYPES}
    return {"record_type": record_type, "version": version_text, "admitted": True, "cause": None,
            "reason": "major " + str(major) + " is admitted",
            "current": bounds["current"], "implemented_here": record_type in IMPLEMENTED_TYPES}


def _envelope(value, record_type, required):
    """Shared structural reading of an exchange envelope. Refuses before it reads semantics."""
    _require(type(value) is dict, record_type + " envelope must be a JSON object")
    raw = json.dumps(value, sort_keys=True)
    _require(len(raw.encode("utf-8")) <= MAX_DOCUMENT_BYTES,
             record_type + " envelope exceeds " + str(MAX_DOCUMENT_BYTES) + " bytes")
    missing = sorted(field for field in required if field not in value)
    _require(not missing, record_type + " is missing " + ", ".join(missing))
    unknown = sorted(set(value) - set(required) - {"extensions"} - MIGRATION_FIELDS.get(record_type, set()))
    _require(not unknown, record_type + " carries undeclared fields " + ", ".join(unknown),
             "incompatible_configuration", fields=unknown)
    name, version = schema_identifier(value["schema"])
    _require(name == record_type, record_type + " envelope declares schema " + value["schema"],
             "unknown_record_type")
    decision = resolve(name, version)
    _require(decision["admitted"], record_type + " " + decision["reason"], decision["cause"],
             version=version)
    _require(value["exchange_profile"] == MODULE_IDENTITY,
             record_type + " names an exchange profile this module does not implement",
             "incompatible_configuration", profile=value["exchange_profile"])
    _require(value["provenance_class"] in PROVENANCE_CLASSES,
             record_type + " declares no recognised provenance class; the authored, "
             "observed-deployed and synthetic-example axes must stay labelled",
             "incompatible_configuration")
    return version, decision


#: Fields a document may carry only because it is mid-migration. Named explicitly rather than
#: waived wholesale, so an undeclared field is still a refusal everywhere else.
MIGRATION_FIELDS = {"configuration": {"_v1_nulls"}}

PROJECT_FIELDS = ("schema", "exchange_profile", "provenance_class", "project_id", "name",
                  "source_commit", "provider_profile", "capabilities", "configuration_refs",
                  "created_utc", "authoring")
CONFIGURATION_FIELDS = ("schema", "exchange_profile", "provenance_class", "configuration_id",
                        "project_id", "parameters", "declared_units", "source_commit",
                        "created_utc")


def validate_project(value):
    """Read a versioned project document, refusing anything this revision cannot fully honour."""
    version, _decision = _envelope(value, "project", PROJECT_FIELDS)
    major = int(version.split(".")[0])
    project_id = _text(value["project_id"], "project_id")
    _require(bool(IDENT.match(project_id)),
             "project_id must look like PROJ-AN_IDENTIFIER", "malformed", value=project_id[:60])
    _text(value["name"], "name")
    _require(type(value["source_commit"]) is str and bool(SHA1_HEX.match(value["source_commit"])),
             "project must carry a full 40-hex source commit", "malformed")
    created = _text(value["created_utc"], "created_utc", 40)
    _require(re.match(r"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z\Z", created) is not None,
             "created_utc must be a UTC second-resolution timestamp", "malformed")
    authoring = value["authoring"]
    _require(type(authoring) is dict and set(authoring) == {"actor", "tool", "tool_version"},
             "authoring must state actor, tool and tool_version", "malformed")
    for field in ("actor", "tool"):
        _text(authoring[field], "authoring." + field, 80)
    _text(authoring["tool_version"], "authoring.tool_version", 40)
    profile = _text(value["provider_profile"], "provider_profile", 60)

    from . import studio_operations as operations
    _require(profile in operations.PROFILES,
             "project names a provider profile this bridge does not implement: " + profile[:60],
             "incompatible_configuration", profile=profile,
             admitted=sorted(operations.PROFILES))
    # v1 stated capabilities as bare strings; v2 requires each one to carry the reason it is
    # asserted, which is what makes the migration below non-reversible-looking when it is not.
    capabilities = value["capabilities"]
    _require(type(capabilities) is list and len(capabilities) <= 32,
             "capabilities must be a bounded list", "malformed")
    # v2 entries are objects and a v1 entry is a string, so the repeat check runs over a hashable
    # canonical projection of each entry. Comparing the entries directly is not possible: a dict is
    # not a set element, and a type error here would replace the refusal the batch caller needs.
    capability_keys = [json.dumps(entry, sort_keys=True, default=repr) for entry in capabilities]
    _require(len(set(capability_keys)) == len(capabilities), "capabilities repeat an entry",
             "malformed")
    for capability in capabilities:
        if major == 1:
            _require(type(capability) is str and capability in operations.CAPABILITIES,
                     "project asserts a capability the bridge never advertises: "
                     + repr(capability)[:60], "incompatible_configuration")
        else:
            _require(type(capability) is dict and set(capability) == {"capability", "asserted_by"},
                     "capabilities entries must state capability and asserted_by", "malformed")
            _require(capability["capability"] in operations.CAPABILITIES,
                     "project asserts a capability the bridge never advertises: "
                     + repr(capability["capability"])[:60], "incompatible_configuration")
            _text(capability["asserted_by"], "capabilities.asserted_by", 80)
    refs = value["configuration_refs"]
    _require(type(refs) is list and len(refs) <= 64, "configuration_refs must be a bounded list",
             "malformed")
    for ref in refs:
        _require(type(ref) is str and bool(IDENT.match(ref)),
                 "configuration_refs entries must look like CFG-AN_IDENTIFIER", "malformed",
                 value=repr(ref)[:60])
    # A project may never assert an interactive capability as if it were available: the bridge
    # refuses those unconditionally, and an exchange document that quietly contradicts the
    # provider's own refusal is the exact way a placeholder success enters the estate.
    names = [entry["capability"] if type(entry) is dict else entry for entry in capabilities]
    clash = sorted(set(names) & set(operations.INTERACTIVE))
    _require(not clash, "project asserts interactive control the provider refuses: "
             + ", ".join(clash), "incompatible_configuration", asserted=clash,
             provider_refusal=operations.INTERACTIVE_REFUSAL)
    return {"schema": value["schema"], "project_id": project_id, "major": major,
            "version": version, "capabilities": names, "provider_profile": profile,
            "provenance_class": value["provenance_class"],
            "document_sha256": document_sha256(value), **DEPLOYMENT_POSTURE,
            "acceptance": "NOT RUN", "executed": False}


def validate_configuration(value, known_projects=None):
    """Read a versioned configuration document and refuse an unknown parameter, not just a bad one."""
    version, _decision = _envelope(value, "configuration", CONFIGURATION_FIELDS)
    major = int(version.split(".")[0])
    configuration_id = _text(value["configuration_id"], "configuration_id")
    _require(bool(IDENT.match(configuration_id)),
             "configuration_id must look like CFG-AN_IDENTIFIER", "malformed",
             value=configuration_id[:60])
    project_id = _text(value["project_id"], "project_id")
    _require(bool(IDENT.match(project_id)), "project_id must look like PROJ-AN_IDENTIFIER",
             "malformed")
    if known_projects is not None:
        _require(project_id in known_projects,
                 "configuration refers to a project this exchange does not know: " + project_id[:60],
                 "incompatible_configuration", project_id=project_id)
    _require(type(value["source_commit"]) is str and bool(SHA1_HEX.match(value["source_commit"])),
             "configuration must carry a full 40-hex source commit", "malformed")
    parameters = value["parameters"]
    _require(type(parameters) is dict and 1 <= len(parameters) <= 256,
             "parameters must be a bounded non-empty object", "malformed")
    units = value["declared_units"]
    _require(type(units) is dict, "declared_units must map each parameter to its unit", "malformed")
    # The version axis and the unit axis are both explicit here because Studio's own clocks mix
    # nanoseconds, microseconds and milliseconds; a bare number crossing that boundary is a defect
    # nobody can find afterwards.
    for name in sorted(parameters):
        _text(name, "parameter name", 80)
        _require(name in units, "parameter " + name[:60] + " states no unit",
                 "incompatible_configuration", parameter=name)
        unit = units[name]
        _require(type(unit) is str and unit.strip() and unit in ALLOWED_UNITS,
                 "parameter " + name[:60] + " declares an unrecognised unit " + repr(unit)[:40],
                 "incompatible_configuration", parameter=name, allowed=sorted(ALLOWED_UNITS))
        _require(_scalar(parameters[name]),
                 "parameter " + name[:60] + " must be a scalar; nested configuration is not "
                 "exchanged by this profile", "incompatible_configuration", parameter=name)
        if major == 2:
            _require(parameters[name] is not None,
                     "v2 configuration may not state a null parameter", "malformed",
                     parameter=name)
    return {"schema": value["schema"], "configuration_id": configuration_id, "major": major,
            "version": version, "project_id": project_id, "parameter_count": len(parameters),
            "provenance_class": value["provenance_class"],
            "document_sha256": document_sha256(value), **DEPLOYMENT_POSTURE,
            "acceptance": "NOT RUN", "applied": False, "deployed": False}


#: The unit vocabulary this exchange admits. Deliberately small: a unit that is not listed is a
#: refusal, not a string that gets carried through unvalidated.
ALLOWED_UNITS = frozenset({
    "ns", "us", "ms", "s",                    # the four clock scales the estate actually uses
    "Hz", "kB", "KB", "MB", "bytes", "count",
    "m/s", "km/h", "rad", "rad/s", "deg", "deg/s", "m", "kg",
    "V", "A", "W", "ohm", "degC", "percent", "ratio",
})


def _scalar(value):
    return value is None or type(value) in (bool, int, float, str)


# --- migration ------------------------------------------------------------------------------
#: Every migration this revision can state an inverse for. A pair absent from here is refused rather
#: than applied one way, which is what makes the exchange reversible inside its supported scope.
MIGRATIONS = {
    ("project", 1, 2): {
        "migration_id": "MIG-PROJECT-1-2",
        "description": ("capabilities entries become objects stating how each was asserted, so a "
                        "reader can tell a provider advertisement from an engineer's assumption"),
        "forward": lambda document: {**document, "schema": "zarc.project/2.0.0",
                                     "capabilities": [{"capability": capability,
                                                       "asserted_by": "migrated-from-v1"}
                                                      for capability in document["capabilities"]]},
        # The inverse is total only while every entry still says `migrated-from-v1`. A v2 document
        # whose capability was asserted by a named owner has information v1 cannot hold, so the
        # reverse is refused rather than silently dropping attribution.
        "reverse": lambda document: _reverse_attribution(document, "migrated-from-v1"),
    },
    ("configuration", 1, 2): {
        "migration_id": "MIG-CONFIGURATION-1-2",
        "description": ("null parameters are no longer admissible, so a v1 null is recorded as an "
                        "explicit abstention in `_v1_nulls` and dropped from `parameters` rather "
                        "than left as a value the v2 reader has to guess the meaning of"),
        "forward": lambda document: {
            **document, "schema": "zarc.configuration/2.0.0",
            "parameters": {name: value for name, value in document["parameters"].items()
                           if value is not None},
            "_v1_nulls": sorted(name for name, value in document["parameters"].items()
                                if value is None)},
        "reverse": lambda document: _reverse_nulls(document),
    },
}


def _reverse_attribution(document, marker):
    for entry in document["capabilities"]:
        _require(type(entry) is dict and entry.get("asserted_by") == marker,
                 "the v1->v2 project migration is not reversible because a capability was asserted "
                 "by " + repr(entry.get("asserted_by") if type(entry) is dict else entry)[:60]
                 + ", information the v1 shape cannot hold",
                 "irreversible_migration")
    return {**document, "schema": "zarc.project/1.0.0",
            "capabilities": [entry["capability"] for entry in document["capabilities"]]}


def _reverse_nulls(document):
    restored = dict(document["parameters"])
    for name in document.get("_v1_nulls", []):
        # The forward step *removed* each named parameter, so a name that is still present means the
        # v2 document gives that parameter a value: the inverse would have to choose between the
        # v1 null and the v2 value and refuses instead of guessing.
        _require(name not in restored,
                 "the v1->v2 configuration migration names a null parameter " + name[:60]
                 + " that the v2 document also values, so no inverse can restore the v1 shape",
                 "irreversible_migration")
        restored[name] = None
    result = {**document, "schema": "zarc.configuration/1.0.0", "parameters": restored}
    result.pop("_v1_nulls", None)
    return result


# The v1 field sets are represented by `MIGRATION_FIELDS` above; nothing else is admissible.


def plan_migration(record_type, major, target_major):
    """State what a migration would do, including whether it can state its inverse."""
    key = (record_type, major, target_major)
    spec = MIGRATIONS.get(key)
    return {"record_type": record_type, "from_major": major, "to_major": target_major,
            "available": spec is not None,
            "migration_id": spec["migration_id"] if spec else None,
            "reversible": spec is not None,
            "reason": (spec["description"] if spec else
                       "no migration is declared from " + record_type + " major " + str(major)
                       + " to " + str(target_major) + "; a document this revision cannot invert is "
                       "refused rather than converted")}


def migrate_project(document, target_major):
    """Convert a project or configuration document, and prove the inverse reproduces the original.

    Returns the forward document, the reverse document and the three digests. The caller can apply
    the forward and later hand back the reverse with the guarantee that the original bytes come back;
    `apply_migration` is what checks it.
    """
    name, version = schema_identifier(document["schema"])
    major = parse_version(version)[0]
    target = int(target_major)
    spec = MIGRATIONS.get((name, major, target))
    _require(spec is not None,
             "refusing an irreversible migration of " + name + " from major " + str(major)
             + " to " + str(target), "irreversible_migration")
    original = document_sha256(document)
    forward = spec["forward"](document)
    # Prove the forward document is actually valid at the target version before offering it, then
    # prove the inverse lands back on the original digest. A migration that only works one way is
    # not a migration.
    _validate_at(name, forward)
    reverse = spec["reverse"](forward)
    restored = document_sha256(reverse)
    _require(restored == original,
             "the declared inverse for " + spec["migration_id"] + " does not reproduce the "
             "original document (got " + restored[:16] + ", expected " + original[:16] + ")",
             "irreversible_migration")
    return {"migration_id": spec["migration_id"], "record_type": name,
            "from_version": version, "to_version": forward["schema"],
            "forward": forward, "reverse": reverse,
            "original_sha256": original, "migrated_sha256": document_sha256(forward),
            "restored_sha256": restored, "reversible": True,
            "reason": spec["description"]}


#: The record types this revision can validate, and the only source of the `implemented_here`
#: claim `resolve` makes. Four of the six types in `REGISTRY` are declared for the exchange but
#: have no reader here; saying so is the point of the key, and a second hand-typed list would be
#: a second place to be wrong. `tests/local_exchange/test_studio_project_exchange.py` pins that
#: this table, `IMPLEMENTED_TYPES` and `_validate_at` cannot drift apart.
VALIDATORS = {"project": validate_project, "configuration": validate_configuration}
IMPLEMENTED_TYPES = tuple(sorted(VALIDATORS))


def _validate_at(record_type, document):
    validator = VALIDATORS.get(record_type)
    if validator is None:
        raise ExchangeRefusal("unknown_record_type",
                              "no validator is declared for " + repr(record_type)[:60])
    validator(document)


def apply_migration(migration, direction):
    """Carry out one half of a planned migration and verify the identity it promised."""
    _require(direction in ("forward", "reverse"), "direction must be forward or reverse")
    _require(type(migration) is dict
             and set(migration) >= {"forward", "reverse", "original_sha256", "restored_sha256"},
             "migration record is incomplete")
    produced = migration[direction]
    name = schema_identifier(produced["schema"])[0]
    _validate_at(name, produced)
    if direction == "reverse":
        _require(document_sha256(produced) == migration["original_sha256"],
                 "the inverse no longer reproduces the original document", "irreversible_migration")
    return {"applied": direction, "record_type": name,
            "document_sha256": document_sha256(produced),
            "provenance_class": produced["provenance_class"],
            **DEPLOYMENT_POSTURE, "acceptance": "NOT RUN", "applied_to_system": False}


# --- identity-bound virtual-lab records -------------------------------------------------------
#: The build fields a downstream record cites. A dict missing any of them is not a build record, and
#: saying so is a refusal — not the KeyError that reading the missing field would raise.
#: The fields a build record must state before anything may cite it. `artifact_identity` is one of
#: them because `build_record` always emits it: a citation that silently defaulted it to `None`
#: would drop the artifact-inventory binding this module exists to carry.
BUILD_CITATION_FIELDS = ("build_sha256", "project_id", "project_sha256", "source_commit",
                         "provider_profile", "provenance_class", "artifact_identity")


def _require_build_record(build, caller):
    _require(type(build) is dict, caller + " requires a build record")
    unbound = sorted(field for field in BUILD_CITATION_FIELDS if field not in build)
    _require(not unbound, caller + " requires a build record; it states no "
             + ", ".join(unbound), "malformed", missing=unbound)


#: The fields `validate_project` emits. A dict carrying all of them, in their emitted shapes, is an
#: already-validated record; anything else is a document and is validated.
PROJECT_RECORD_FIELDS = ("schema", "project_id", "major", "version", "capabilities",
                         "provider_profile", "provenance_class", "document_sha256")


def _is_project_record(value):
    """True only for what `validate_project` emits, not for any dict holding its digest key.

    The branch below used to read "this is already a validated record" from the presence of one
    key, so a caller could hand `build_record` a dict naming any project id, provider profile and
    provenance class it liked and receive a digest-bound build record citing them, with no
    validator ever run. Each field the validator produces is now checked in the shape it is
    produced in, and anything else goes back through `validate_project` and refuses.
    """
    if type(value) is not dict or set(PROJECT_RECORD_FIELDS) - set(value):
        return False
    for field, pattern in (("document_sha256", SHA256_HEX), ("project_id", IDENT),
                           ("version", VERSION), ("schema", SCHEMA_NAME)):
        if type(value[field]) is not str or not pattern.match(value[field]):
            return False
    from . import studio_operations as operations
    return (value["provenance_class"] in PROVENANCE_CLASSES
            and value["provider_profile"] in operations.PROFILES
            and type(value["major"]) is int and type(value["capabilities"]) is list)


def build_record(project, provider_profile, source_commit, toolchain, *, artifacts=None):
    """Bind a virtual-lab build record to the project identity and revision it was produced from.

    The binding is the point: `build_sha256` covers the project digest, the profile, the commit and
    the toolchain census together, so a result citing this build cannot be reinterpreted against a
    different project without the citation breaking.
    """
    # A caller passes either the authored project document or the record `validate_project` emitted.
    # A document is validated here so no build can cite an unvalidated project identity; an emitted
    # record is used as it stands, because feeding a record back through `validate_project` reads it
    # as a document and refuses it for the document fields a record deliberately does not repeat.
    # "An emitted record" is `_is_project_record`, not "a dict with a digest-shaped key".
    if not _is_project_record(project):
        project = validate_project(project)
    _require(type(project) is dict and "document_sha256" in project
             and "provenance_class" in project and "provider_profile" in project,
             "build requires a validated project or the record validate_project emitted",
             "malformed")
    validated = project
    _require(type(toolchain) is dict and 1 <= len(toolchain) <= 64,
             "toolchain must name the tools and versions the build used", "malformed")
    for name in sorted(toolchain):
        _text(name, "toolchain tool name", 60)
        _text(toolchain[name], "toolchain." + name[:40], 80)
    _require(validated["provider_profile"] == provider_profile,
             "build profile " + repr(provider_profile)[:60] + " is not the profile the project "
             "was authored for", "incompatible_configuration",
             project_profile=validated["provider_profile"])
    inventory = artifacts or {}
    _require(type(inventory) is dict and len(inventory) <= 4096,
             "artifacts must be a bounded path-to-sha256 object", "malformed")
    for path in sorted(inventory):
        _require(type(path) is str and path and not path.startswith("/")
                 and ".." not in str(path).split("/"),
                 "artifact path must be relative without traversal", "malformed",
                 value=repr(path)[:80])
        _require(type(inventory[path]) is str and bool(SHA256_HEX.match(inventory[path])),
                 "artifact " + str(path)[:80] + " has no sha256-hex64 digest", "malformed")
    body = {"schema": "zarc.build-record/1.0.0", "exchange_profile": MODULE_IDENTITY,
            "project_id": validated["project_id"], "project_sha256": validated["document_sha256"],
            "provider_profile": provider_profile, "source_commit": source_commit,
            "toolchain": dict(toolchain), "artifact_count": len(inventory),
            "artifacts_sha256": dict(sorted(inventory.items())),
            "provenance_class": validated["provenance_class"], **DEPLOYMENT_POSTURE,
            "acceptance": "NOT RUN", "compiled": False}
    return {**body, "build_sha256": document_sha256(body),
            "artifact_identity": document_sha256(sorted(inventory.items()))}


def result_record(build, outcome, observations=None, *, failure_reason=None):
    """Bind a virtual-lab result to its build, keeping the four axes separate.

    `outcome` is the terminal result only. It is never derived from provider availability and never
    used to set a display state; the caller passes health and display in their own fields.
    """
    from . import studio_operations as operations
    _require_build_record(build, "a result")
    _require("axis_health" not in build or build["axis_health"] in operations.AXIS_HEALTH,
             "a build may state axis_health only inside " + ", ".join(operations.AXIS_HEALTH),
             "malformed", stated=repr(build.get("axis_health"))[:60])
    _require(outcome in operations.AXIS_TERMINAL,
             "outcome must be one of " + ", ".join(operations.AXIS_TERMINAL), "malformed",
             stated=repr(outcome)[:60])
    _require(build["provenance_class"] in PROVENANCE_CLASSES,
             "result inherits an unlabelled provenance class", "incompatible_configuration")
    if outcome == "COMPLETED":
        _require(failure_reason is None,
                 "a completed result cannot carry a failure reason", "malformed")
    else:
        _require(outcome == "NOT_STARTED" or failure_reason is not None,
                 "a " + outcome + " result must state why", "malformed")
    body = {"schema": "zarc.result-record/1.0.0", "exchange_profile": MODULE_IDENTITY,
            "build_sha256": build["build_sha256"], "project_id": build["project_id"],
            "project_sha256": build["project_sha256"],
            "source_commit": build["source_commit"],
            "provider_profile": build["provider_profile"],
            "axis_terminal": outcome, "axis_operation": "accepted",
            # A build record states no health axis, and `unknown` is the vocabulary's not-stated
            # value (`studio_operations.AXIS_HEALTH[3]`, which that module emits the same way), so
            # the default reports an absence rather than inventing a reading. A build that does
            # carry one is copied verbatim, and one carrying a value outside the vocabulary is
            # refused instead of being defaulted over -- `.get` could not tell those apart.
            "axis_health": build.get("axis_health") or "unknown",
            "axis_display": operations.project_display(outcome),
            "failure_reason": failure_reason,
            "observations": observations if observations is not None else {},
            "provenance_class": build["provenance_class"], **DEPLOYMENT_POSTURE,
            "acceptance": "NOT RUN", "executed": False,
            # Required by `_require_build_record` and emitted by `build_record`, so this is the
            # digest the caller actually bound; a `.get()` here let a citation silently drop the
            # artifact-inventory half of the binding.
            "artifact_identity": build["artifact_identity"]}
    return {**body, "result_sha256": document_sha256(body)}


def artifact_descriptor(path, digest, build, *, source, units="bytes"):
    """A portable artifact descriptor carrying the source metadata a citation needs.

    Studio identifies artifacts by a path relative to an isolated source root plus a sha256
    (`runtime/bridge.mjs:112-128`). The descriptor keeps that identity and adds where the bytes came
    from, so an artifact can be moved between checkouts without losing its provenance — and states
    explicitly that it is retained evidence, not a deployed thing.
    """
    _require(type(path) is str and path and not path.startswith("/")
             and ".." not in path.split("/"),
             "artifact path must be relative without traversal", "malformed")
    _require(type(digest) is str and bool(SHA256_HEX.match(digest)),
             "artifact digest must be sha256-hex64", "malformed")
    _require_build_record(build, "an artifact descriptor")
    _require(units in ALLOWED_UNITS, "artifact units " + repr(units)[:40] + " is not in the "
             "admitted vocabulary", "incompatible_configuration", allowed=sorted(ALLOWED_UNITS))
    source = _text(source, "source", 200)
    body = {"schema": "zarc.artifact-descriptor/1.0.0", "exchange_profile": MODULE_IDENTITY,
            "path": path, "sha256": digest, "units": units,
            "build_sha256": build["build_sha256"], "project_id": build["project_id"],
            "source_commit": build["source_commit"], "source": source,
            "source_kind": "retained-virtual-lab-evidence",
            "provenance_class": build["provenance_class"], **DEPLOYMENT_POSTURE,
            "acceptance": "NOT RUN"}
    return {**body, "descriptor_id": document_sha256(body)}


def change_impact_report(workspace, case=None):
    """Change-impact reporting, delegating to the existing assessor and adding the version stamp.

    Reused rather than reimplemented: `change_impact.assess_impact` already reconciles declared
    against observed changes and walks requirement/design/verification/evidence dependencies. This
    wrapper only gives the report a stable identity for the exchange.
    """
    from .change_impact import assess_impact
    report = assess_impact(workspace, case)
    body = {"schema": "zarc.change-impact/1.0.0", "exchange_profile": MODULE_IDENTITY,
            "impact": report, "provenance_class": "authored",
            "declaration_matches": report.get("declaration_matches"), **DEPLOYMENT_POSTURE,
            "acceptance": "NOT RUN", "changes_applied": False}
    return {**body, "report_sha256": document_sha256(body)}


#: Fields every record this module emits carries and no authored exchange *document* does. A batch
#: is a set of emitted records, so `assert_single_class` admits nothing that has not been through a
#: validator: a raw document can state a provenance class it was never checked against.
RECORD_FIELDS = ("acceptance", "deployed", "production_update")


def assert_single_class(documents):
    """Refuse a mixture of provenance classes in one exchange batch.

    The mandate requires authored configuration, observed deployed state and synthetic lifecycle
    examples to stay visibly separate. A batch that mixes them lets a reader average a synthetic
    example into real state, which is exactly the failure this prevents.
    """
    _require(type(documents) is list and documents, "expected a non-empty batch")
    classes = {}
    for index, document in enumerate(documents):
        _require(type(document) is dict and "provenance_class" in document,
                 "batch entry " + str(index) + " declares no provenance class",
                 "incompatible_configuration")
        unemitted = sorted(field for field in RECORD_FIELDS if field not in document)
        _require(not unemitted,
                 "batch entry " + str(index) + " is not a record this module emitted; it states no "
                 "deployment posture or acceptance (" + ", ".join(unemitted) + ")",
                 "incompatible_configuration", missing=unemitted)
        _require(document["provenance_class"] in PROVENANCE_CLASSES,
                 "batch entry " + str(index) + " names an unknown provenance class",
                 "incompatible_configuration")
        classes.setdefault(document["provenance_class"], []).append(index)
    _require(len(classes) == 1,
             "a batch mixes provenance classes: "
             + "; ".join(key + " at " + str(value) for key, value in sorted(classes.items())),
             "incompatible_configuration", classes={k: len(v) for k, v in classes.items()})
    return {"provenance_class": next(iter(classes)), "count": len(documents),
            "meaning": PROVENANCE_CLASS_MEANING[next(iter(classes))],
            "mixed": False}


def exchange_descriptor():
    """What this revision can exchange, as data a gate or a peer can read before sending anything."""
    return {"schema": "zarc.studio-exchange-descriptor/1", "profile": MODULE_IDENTITY,
            "record_types": {name: dict(REGISTRY[name]) for name in sorted(REGISTRY)},
            "implemented_types": list(IMPLEMENTED_TYPES),
            "provenance_classes": {key: PROVENANCE_CLASS_MEANING[key]
                                   for key in PROVENANCE_CLASSES},
            "migrations": [{"migration_id": spec["migration_id"], "record_type": record_type,
                            "from_major": source, "to_major": target, "reversible": True}
                           for (record_type, source, target), spec in sorted(MIGRATIONS.items())],
            "refusal_causes": list(REFUSAL_CAUSES),
            "allowed_units": sorted(ALLOWED_UNITS),
            "deployment_posture": dict(DEPLOYMENT_POSTURE),
            "acceptance": "NOT RUN"}


def import_reqif_strings(raw, *, expected_sha256):
    """Digest-pinned, read-only ReqIF string attribute and object inventory.

    Only plain string values with explicit definitions and no relations or
    specification hierarchy are admitted. No requirement approval is imported.
    """
    import xml.etree.ElementTree as ET
    if (type(raw) is not bytes or not 1 <= len(raw) <= MAX_DOCUMENT_BYTES
            or hashlib.sha256(raw).hexdigest() != expected_sha256):
        raise ValueError('ReqIF source identity or size mismatch')
    ns = '{http://www.omg.org/spec/ReqIF/20110401/reqif.xsd}'
    try:
        text = raw.decode('utf-8-sig')
        if re.search(r'<!\s*(DOCTYPE|ENTITY)', text, re.IGNORECASE):
            raise ValueError('ReqIF external declarations refused')
        root = ET.fromstring(text)
    except (UnicodeError, ET.ParseError) as exc:
        raise ValueError('raw: invalid ReqIF XML; expected UTF-8 holding one well-formed '
                         'REQ-IF document') from exc
    if root.tag != ns + 'REQ-IF' or sum(1 for _ in root.iter()) > 8192:
        raise ValueError('unsupported ReqIF namespace or element budget')

    def one(parent, tag):
        found = parent.findall(ns + tag)
        if len(found) != 1:
            raise ValueError('ReqIF required single element: ' + tag)
        return found[0]

    def identity(value):
        if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}', value):
            raise ValueError('IDENTIFIER: invalid ReqIF identifier; expected [A-Za-z0-9_] '
                             'followed by up to 127 of [A-Za-z0-9_.:-]')
        return value

    def children(parent, allowed):
        if any(node.tag not in {ns + tag for tag in allowed} for node in parent):
            raise ValueError('element children: unsupported ReqIF feature; expected only the '
                             'element types this importer admits for the parent')

    def reference(parent, container, tag):
        node = one(parent, container)
        children(node, (tag,))
        ref = one(node, tag)
        if len(ref):
            raise ValueError('REF element: invalid ReqIF reference; expected an attribute-free and '
                             'child-free reference whose text is the target identifier')
        return identity(ref.text)

    children(root, ('THE-HEADER', 'CORE-CONTENT'))
    core = one(one(root, 'CORE-CONTENT'), 'REQ-IF-CONTENT')
    children(core, ('DATATYPES', 'SPEC-TYPES', 'SPEC-OBJECTS', 'SPEC-RELATIONS',
                    'SPECIFICATIONS', 'SPEC-RELATION-GROUPS'))
    for tag in ('SPEC-RELATIONS', 'SPECIFICATIONS', 'SPEC-RELATION-GROUPS'):
        for node in core.findall(ns + tag):
            if len(node):
                raise ValueError('ReqIF hierarchy or relations outside selected subset')
    seen = set()

    def register(node):
        ident = identity(node.get('IDENTIFIER'))
        if ident in seen:
            raise ValueError('IDENTIFIER: duplicate ReqIF identity; expected each identifier to '
                             'appear once in the document')
        seen.add(ident)
        return ident

    dtypes = {}
    datatypes = one(core, 'DATATYPES')
    children(datatypes, ('DATATYPE-DEFINITION-STRING',))
    for node in datatypes:
        ident = register(node)
        children(node, ())
        size = node.get('MAX-LENGTH', '')
        if not re.fullmatch(r'[0-9]{1,6}', size) or not 1 <= int(size) <= 65536:
            raise ValueError('unsupported ReqIF string limit')
        dtypes[ident] = int(size)
    types = {}
    inventory = one(core, 'SPEC-TYPES')
    children(inventory, ('SPEC-OBJECT-TYPE',))
    for node in inventory:
        ident = register(node)
        children(node, ('SPEC-ATTRIBUTES',))
        attrs = one(node, 'SPEC-ATTRIBUTES')
        children(attrs, ('ATTRIBUTE-DEFINITION-STRING',))
        definitions = {}
        for attr in attrs:
            aid = register(attr)
            children(attr, ('TYPE',))
            datatype = reference(attr, 'TYPE', 'DATATYPE-DEFINITION-STRING-REF')
            if datatype not in dtypes:
                raise ValueError('ATTRIBUTE-DEFINITION-STRING/TYPE/DATATYPE-DEFINITION-STRING-REF: '
                                 'unresolved ReqIF datatype; expected a datatype identifier that '
                                 'the DATATYPES section declares')
            definitions[aid] = dtypes[datatype]
        types[ident] = definitions

    items = {}
    objects = one(core, 'SPEC-OBJECTS')
    children(objects, ('SPEC-OBJECT',))
    for node in objects:
        ident = register(node)
        children(node, ('TYPE', 'VALUES'))
        typ = reference(node, 'TYPE', 'SPEC-OBJECT-TYPE-REF')
        if typ not in types:
            raise ValueError('unresolved ReqIF object type')
        values = one(node, 'VALUES')
        children(values, ('ATTRIBUTE-VALUE-STRING',))
        fields = {}
        for value in values:
            children(value, ('DEFINITION',))
            definition = reference(value, 'DEFINITION', 'ATTRIBUTE-DEFINITION-STRING-REF')
            data = value.get('THE-VALUE')
            if (definition not in types[typ] or definition in fields or type(data) is not str
                    or len(data) > types[typ][definition]):
                raise ValueError('invalid ReqIF attribute value or reference')
            fields[definition] = data
        items[ident] = {'id': ident, 'type': typ, 'long_name': node.get('LONG-NAME'),
                        'attributes': fields}
    return {'format': 'ReqIF selected string-object inventory', 'source_sha256': expected_sha256,
            'objects': [items[key] for key in sorted(items)], 'schema_conformance': 'NOT RUN',
            'approval': 'NOT IMPORTED', 'acceptance': 'NOT RUN'}
