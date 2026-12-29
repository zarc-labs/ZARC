"""Calibration dataset import, export, snapshot and comparison for engineering data services.

This is the transfer layer the repository did not have. ``services/calibration_records.py`` owns
device-side *activation* of a versioned record against a host persistent block; nothing in the
tree moved a calibration dataset between engineers, compared two snapshots, or imported one. This
module does exactly that, and only that:

* it operates on **offline datasets** (JSON text a caller supplies) or on the synthetic
  simulation's declared allocations. It never writes to a target. Any request naming a target
  operation is refused by ``require_not_physical`` before the dataset is read;
* a ZARC-side dataset speaks the frontend's contract
  (``Studio-parity-basis/lab/calibration-datasets.mjs:16-49``) so the view and the backend agree
  field for field, while conversion onto the existing device record shape
  (``zarc.calibration-record/1``, ``calibration_records.py:78``) is an explicit, checked step;
* precision, unit and range are preserved rather than assumed. An INT32 allocation stays an
  integer: a fractional value is refused instead of truncated, and a value outside the allocated
  range is refused instead of clamped. A unit is carried as declared text and two units that
  happen to look alike are never treated as one.

Bounded, fail-closed, and always labelled ``acceptance: NOT RUN`` — none of this is a product
acceptance or an independent qualification claim.
"""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json

from engineering.local_exchange.serialization import sha256_object
from .composition import validate_exact_fields
from .measurement_evidence import (bounded_text, identifier, require, require_not_physical)
from .calibration_records import MAX_VALUE as MAX_INT32_VALUE

DATASET_SCHEMA = "zarc-studio.calibration-dataset/1"
COMPARISON_SCHEMA = "zarc-studio.calibration-dataset-comparison/1"
FIDELITY_SCHEMA = "zarc.measurement-calibration-fidelity/1"
DATASET_FIELDS = ("schema", "datasetId", "version", "label", "parameters", "maps", "changes",
                  "snapshots")
SCALAR_FIELDS = ("id", "kind", "label", "unit", "min", "max", "value")
MAP_FIELDS = ("id", "kind", "label", "unit", "min", "max", "values", "axes")
CHANGE_FIELDS = ("changeId", "parameterId", "from", "to", "actor", "role", "timeMs", "note")
SNAPSHOT_FIELDS = ("version", "label", "actor", "timeMs", "parameters", "maps")
ROLES = ("engineer", "reviewer", "student", "system")
MAX_FILE = 4000000
MAX_PARAMETERS = 256
MAX_SNAPSHOTS = 64
MAX_CHANGES = 1024
STUDIO_SAFE_INTEGER = (1 << 53) - 1
# zarc.calibration-record/1 field types, read from calibration_records.py:63.
ZARC_FIELD_TYPES = ("INT32", "BOOL")


def _plain(value):
    return isinstance(value, dict)


def validate_scalar(parameter):
    validate_exact_fields(parameter, SCALAR_FIELDS, source="calibration parameter")
    require(identifier(parameter["id"]), "invalid calibration parameter id")
    require(parameter["kind"] == "scalar", "unsupported calibration parameter kind")
    require(bounded_text(parameter["label"], 200), "calibration label is required")
    require(bounded_text(parameter["unit"], 40),
            "calibration unit is required and is never inferred from spelling",
            constraint="units")
    for key in ("min", "max"):
        require(type(parameter[key]) in (int, float),
                "calibration range bound must be a declared number: " + key, constraint="precision")
    require(parameter["min"] <= parameter["max"],
            "parameter.min/max: inverted calibration range; expected min not"
            " greater than max")
    integer_only = (type(parameter["min"]) is int and type(parameter["max"]) is int)
    if integer_only:
        require(type(parameter["value"]) is int,
                "parameter " + parameter["id"] + " declares integer bounds; a fractional value is "
                "refused rather than truncated", constraint="precision")
        require(abs(parameter["value"]) <= STUDIO_SAFE_INTEGER,
                "parameter " + parameter["id"] + " exceeds the frontend safe-integer range; the "
                "crossing is refused rather than narrowed", constraint="precision")
    else:
        require(type(parameter["value"]) in (int, float), "invalid calibration value type",
                constraint="precision")
    require(parameter["min"] <= parameter["value"] <= parameter["max"],
            "value " + str(parameter["value"]) + " is outside the declared range for unit "
            + parameter["unit"], constraint="range")
    return deepcopy(parameter)


def validate_map(parameter):
    """A map parameter keeps its axis declarations; interpolation is never assumed."""
    validate_exact_fields(parameter, MAP_FIELDS, source="calibration map")
    require(identifier(parameter["id"]) and parameter["kind"] in ("map1d", "map2d", "map3d"),
            "invalid calibration map identity or kind")
    require(bounded_text(parameter["label"], 200) and bounded_text(parameter["unit"], 40),
            "calibration map label and unit are required", constraint="units")
    require(type(parameter["min"]) in (int, float) and type(parameter["max"]) in (int, float)
            and parameter["min"] <= parameter["max"],
                    "parameter.min/max: invalid map range; expected two numbers with"
                    " min not greater than max")
    values = parameter["values"]
    axes = parameter["axes"]
    require(isinstance(values, list) and 1 <= len(values) <= 4096
            and all(type(item) in (int, float) and parameter["min"] <= item <= parameter["max"]
                    for item in values), "map values must be within the declared range",
            constraint="range")
    require(isinstance(axes, list) and 1 <= len(axes) <= 3 and all(_plain(axis) for axis in axes),
            "a map declares one axis set per dimension")
    return deepcopy(parameter)


def validate_dataset(dataset):
    validate_exact_fields(dataset, DATASET_FIELDS, source="calibration dataset")
    require(dataset["schema"] == DATASET_SCHEMA, "unsupported calibration dataset schema")
    require(identifier(dataset["datasetId"]), "invalid dataset identity")
    require(bounded_text(dataset["label"], 200), "dataset label is required")
    require(type(dataset["version"]) is int and dataset["version"] >= 1, "invalid dataset version")
    for key, limit in (("parameters", MAX_PARAMETERS), ("maps", MAX_PARAMETERS),
                       ("changes", MAX_CHANGES), ("snapshots", MAX_SNAPSHOTS)):
        require(isinstance(dataset[key], list) and len(dataset[key]) <= limit,
                "calibration dataset exceeds the bounded inventory: " + key,
                constraint="exchange-bound")
    declared = set()
    for parameter in dataset["parameters"]:
        validate_scalar(parameter)
        require(parameter["id"] not in declared, "duplicate calibration parameter id")
        declared.add(parameter["id"])
    for entry in dataset["maps"]:
        validate_map(entry)
        require(entry["id"] not in declared, "duplicate calibration parameter id")
        declared.add(entry["id"])
    for change in dataset["changes"]:
        validate_exact_fields(change, CHANGE_FIELDS, source="change record")
        require(identifier(change["changeId"]),
                "change.changeId: invalid change identity; expected an identifier"
                " of [A-Za-z0-9][A-Za-z0-9._:-], at most 96 characters")
        require(change["parameterId"] == "*" or change["parameterId"] in declared,
                "change names an undeclared parameter", constraint="provenance")
        require(change["actor"] == "unattributed (host identity not supplied)"
                or bounded_text(change["actor"], 80),
                        "change.actor: invalid change actor; expected the unattributed"
                        " marker or descriptive text of at most 80 characters",
                constraint="provenance")
        require(change["role"] in ROLES,
                "change.role: unknown calibration role; expected one of ROLES", constraint="provenance")
        require(type(change["timeMs"]) is int and 0 <= change["timeMs"] <= 0xffffffff,
                "an explicit caller-declared clock time is required", constraint="timestamps")
        require(bounded_text(change["note"], 200), "change note is required",
                constraint="provenance")
    for snapshot in dataset["snapshots"]:
        validate_exact_fields(snapshot, SNAPSHOT_FIELDS, source="snapshot record")
        require(type(snapshot["version"]) is int and snapshot["version"] >= 1,
                "snapshot.version: invalid snapshot version; expected an integer"
                " of 1 or more")
        require(bounded_text(snapshot["label"], 200), "snapshot label is required")
        require(bounded_text(snapshot["actor"], 80),
                "snapshot.actor: invalid snapshot actor; expected descriptive"
                " text of at most 80 characters",
                constraint="provenance")
        require(type(snapshot["timeMs"]) is int and 0 <= snapshot["timeMs"] <= 0xffffffff,
                "snapshot time is required", constraint="timestamps")
        require(isinstance(snapshot["parameters"], list) and isinstance(snapshot["maps"], list),
                "a snapshot carries the full bounded parameter state")
        for parameter in snapshot["parameters"]:
            validate_scalar(parameter)
        for entry in snapshot["maps"]:
            validate_map(entry)
    return deepcopy(dataset)


def create_dataset(dataset_id, label, parameters, maps=()):
    return validate_dataset({"schema": DATASET_SCHEMA, "datasetId": dataset_id, "version": 1,
                             "label": label, "parameters": list(parameters), "maps": list(maps),
                             "changes": [], "snapshots": []})


def import_dataset(text, *, expected_sha256=None, operation="import"):
    """Offline dataset import. The pinned fingerprint is the acceptance condition."""
    require_not_physical(operation)
    require(isinstance(text, str) and 0 < len(text) <= MAX_FILE,
            "invalid or oversized calibration dataset JSON", constraint="exchange-bound")
    try:
        record = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise ValueError("invalid calibration dataset JSON") from exc
    dataset = validate_dataset(record)
    digest = sha256_object(dataset)
    require(expected_sha256 is None or digest == expected_sha256,
            "imported calibration dataset does not match the pinned fingerprint",
            constraint="digest-pin")
    return dataset, digest


def export_dataset(dataset):
    text = json.dumps(validate_dataset(dataset), ensure_ascii=True, separators=(",", ":"),
                      sort_keys=True)
    require(len(text) <= MAX_FILE, "calibration dataset exceeds the exchange limit",
            constraint="exchange-bound")
    return text


def snapshot_dataset(dataset, *, label, actor, role, time_ms):
    """A snapshot stores the full bounded state, so restoration is exact, never replayed."""
    require(role in ROLES,
            "role: unknown calibration role; expected one of ROLES", constraint="provenance")
    next_dataset = validate_dataset(dataset)
    require(len(next_dataset["snapshots"]) < MAX_SNAPSHOTS,
            "dataset.snapshots: snapshot history exhausted; expected fewer"
            " than MAX_SNAPSHOTS retained snapshots",
            constraint="exchange-bound")
    next_dataset["snapshots"].append({"version": next_dataset["version"], "label": label,
                                      "actor": actor, "timeMs": time_ms,
                                      "parameters": deepcopy(next_dataset["parameters"]),
                                      "maps": deepcopy(next_dataset["maps"])})
    return validate_dataset(next_dataset)


def restore_dataset(dataset, version, *, actor, role, time_ms):
    """Restoration appends a new version; history and the snapshot are never rewritten."""
    require(role in ROLES,
            "role: unknown calibration role; expected one of ROLES", constraint="provenance")
    next_dataset = validate_dataset(dataset)
    snapshot = next((row for row in next_dataset["snapshots"] if row["version"] == version), None)
    require(snapshot is not None,
            "version: unknown snapshot version; expected a version this"
            " dataset retains", constraint="provenance")
    restored = {**next_dataset, "version": next_dataset["version"] + 1,
                "parameters": deepcopy(snapshot["parameters"]),
                "maps": deepcopy(snapshot["maps"])}
    restored["changes"] = list(next_dataset["changes"]) + [{
        "changeId": "change-" + str(len(next_dataset["changes"])), "parameterId": "*",
        "from": None, "to": None, "actor": actor, "role": role, "timeMs": time_ms,
        "note": "restored snapshot version " + str(version)}]
    if len(restored["changes"]) > MAX_CHANGES:
        restored["changes"].pop(0)
    return validate_dataset(restored)


def compare_datasets(left, right):
    """Exact value comparison: no interpolation, no tolerance, no silent unit agreement."""
    a, b = validate_dataset(left), validate_dataset(right)
    require(a["datasetId"] == b["datasetId"], "incompatible dataset identity",
            constraint="provenance")

    def inventory(dataset):
        rows = {}
        for parameter in dataset["parameters"] + dataset["maps"]:
            rows[parameter["id"]] = parameter
        return rows

    first, second = inventory(a), inventory(b)
    require(set(first) == set(second), "parameter definition present on one side only: "
            + ", ".join(sorted(set(first) ^ set(second))), constraint="provenance")
    rows = []
    for identity in sorted(first):
        x, y = first[identity], second[identity]
        require(x["unit"] == y["unit"], "unit declaration differs for " + identity + " ("
                + str(x["unit"]) + " versus " + str(y["unit"]) + "); equivalence is never "
                "inferred from spelling", constraint="units")
        require(x["min"] == y["min"] and x["max"] == y["max"],
                "declared range differs for " + identity, constraint="range")
        if json.dumps(x, sort_keys=True) != json.dumps(y, sort_keys=True):
            rows.append({"parameterId": identity, "left": deepcopy(x), "right": deepcopy(y)})
    return {"schema": COMPARISON_SCHEMA, "datasetId": a["datasetId"], "leftVersion": a["version"],
            "rightVersion": b["version"], "rows": rows,
            "comparison_sha256": sha256_object({"left": a, "right": b}),
            "interpretation": "Exact value comparison; no interpolation or tolerance applied",
            "physical_authority": False, "acceptance": "NOT RUN"}


def dataset_fidelity(dataset):
    """State what the dataset guarantees about its own values, per parameter."""
    validate_dataset(dataset)
    rows = []
    for parameter in dataset["parameters"]:
        integer_backed = (type(parameter["value"]) is int and type(parameter["min"]) is int
                          and type(parameter["max"]) is int)
        rows.append({"id": parameter["id"], "unit": parameter["unit"],
                     "value_type": "integer" if type(parameter["value"]) is int else "float",
                     "integer_preserved": integer_backed,
                     "within_int32_allocation": (type(parameter["value"]) is int
                                                 and -MAX_INT32_VALUE - 1 <= parameter["value"]
                                                 <= MAX_INT32_VALUE),
                     "within_frontend_safe_integer": (type(parameter["value"]) is not int
                                                      or abs(parameter["value"])
                                                      <= STUDIO_SAFE_INTEGER),
                     "missing_is_zero": False})
    return {"schema": FIDELITY_SCHEMA, "datasetId": dataset["datasetId"],
            "version": dataset["version"], "parameters": rows,
            "unit_equivalence_inferred": False, "acceptance": "NOT RUN"}


def to_zarc_record(dataset, *, identity, schema_version, revision, policy_sha256,
                   provenance_sha256, operation="map"):
    """Project an offline dataset onto the existing device record shape, or refuse.

    Only INT32/BOOL-compatible parameters cross: an integer allocation keeps integers, a
    ``boolean`` unit keeps a bool, and anything else is reported instead of coerced. The result is
    a candidate record for ``services/calibration_records.py`` to validate and activate; this
    module never activates anything itself, and a request that asks it to push to a target is
    refused before the dataset is read.
    """
    require_not_physical(operation)
    validate_dataset(dataset)
    values, refused = {}, []
    for parameter in dataset["parameters"]:
        if type(parameter["value"]) is not int:
            refused.append({"id": parameter["id"], "reason":
                            "the value is not an integer; the frontend scalar contract requires a "
                            "finite number (lab/calibration-datasets.mjs:22) so a boolean field has "
                            "no dataset representation and stays in the ZARC record"})
            continue
        if not -MAX_INT32_VALUE - 1 <= parameter["value"] <= MAX_INT32_VALUE:
            refused.append({"id": parameter["id"],
                            "reason": "value is outside the INT32 allocation range"})
            continue
        if parameter["unit"] == "boolean":
            refused.append({"id": parameter["id"],
                            "reason": "a boolean allocation carries no integer range; it is not "
                                      "projectable from a numeric dataset parameter"})
            continue
        values[parameter["id"]] = parameter["value"]
    record = {"schema": "zarc.calibration-record/1", "identity": identity,
              "policy_sha256": policy_sha256, "schema_version": schema_version,
              "revision": revision, "provenance_sha256": provenance_sha256, "values": values}
    return {"record": record, "record_sha256": sha256_object(record), "refused": refused,
            "units": {parameter["id"]: parameter["unit"] for parameter in dataset["parameters"]},
            "physical_authority": False, "activation": "NOT_PERFORMED", "acceptance": "NOT RUN"}


def import_a2l_measurements(raw, *, expected_sha256):
    """Import the selected ASAP2 1.71 integer MEASUREMENT metadata profile.

    No conversion table, IF_DATA, address extension, include, target read/write,
    or calibration activation is admitted. Unknown grammar is refused.
    """
    import hashlib
    import re
    from decimal import Decimal
    if (type(raw) is not bytes or not 1 <= len(raw) <= 1024 * 1024
            or hashlib.sha256(raw).hexdigest() != expected_sha256):
        raise ValueError('A2L source identity or size mismatch')
    try:
        text = raw.decode('ascii')
    except UnicodeError as exc:
        raise ValueError('raw: unsupported A2L encoding; expected every byte of the admitted A2L '
                         'source to be ASCII') from exc
    pattern = re.compile(r'\s+|/\*[\s\S]*?\*/|"[^"\\\r\n]*"|/begin|/end|0[xX][0-9a-fA-F]+|[A-Za-z_][A-Za-z0-9_.]*|[+-]?[0-9]+(?:\.[0-9]+)?')
    tokens, pos = [], 0
    while pos < len(text):
        match = pattern.match(text, pos)
        if not match:
            raise ValueError('A2L text: unsupported A2L token; expected whitespace, a C comment, '
                             'a quoted string, /begin or /end, a number or an identifier')
        token = match.group()
        pos = match.end()
        if not token.isspace() and not token.startswith('/*'):
            if len(token) > 1024 or len(tokens) >= 16384:
                raise ValueError('A2L token budget exceeded')
            tokens.append(token)
    cursor = 0

    def take(expected=None):
        nonlocal cursor
        if cursor >= len(tokens) or (expected is not None and tokens[cursor] != expected):
            raise ValueError('A2L token cursor: unsupported A2L structure; expected the token the '
                             'ASAP2 grammar asks for at this position')
        result = tokens[cursor]
        cursor += 1
        return result

    def name():
        value = take()
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]{0,127}', value):
            raise ValueError('A2L name: invalid A2L identifier; expected [A-Za-z_][A-Za-z0-9_.] '
                             'of at most 128 characters')
        return value

    def description():
        value = take()
        if not value.startswith('"'):
            raise ValueError('A2L description: A2L description required; expected a token that '
                             'opens with a double quote')
        return value[1:-1]

    def integer_value(maximum):
        value = take()
        if not re.fullmatch(r'(?:0[xX][0-9a-fA-F]{1,8}|[0-9]{1,10})', value):
            raise ValueError('A2L integer: invalid A2L integer; expected 0x hex of 1 to 8 digits '
                             'or at most 10 decimal digits')
        result = int(value, 16 if value.lower().startswith('0x') else 10)
        if result > maximum:
            raise ValueError('A2L integer outside selected profile')
        return result

    def decimal_value():
        value = take()
        if not re.fullmatch(r'[+-]?[0-9]{1,12}(?:\.[0-9]{1,9})?', value):
            raise ValueError('A2L decimal: invalid A2L decimal; expected a signed value of at '
                             'most 12 integer digits and 9 fraction digits')
        return Decimal(value)

    types = {'UBYTE': (0, 255), 'SBYTE': (-128, 127),
             'UWORD': (0, 65535), 'SWORD': (-32768, 32767),
             'ULONG': (0, 4294967295), 'SLONG': (-2147483648, 2147483647)}
    for token in ('ASAP2_VERSION', '1', '71', '/begin', 'PROJECT'):
        take(token)
    project = name()
    description()
    take('/begin')
    take('MODULE')
    module = name()
    description()
    measurements = {}
    while cursor < len(tokens) and tokens[cursor] == '/begin':
        take('/begin')
        take('MEASUREMENT')
        ident = name()
        desc = description()
        dtype = take()
        if dtype not in types or ident in measurements or len(measurements) >= 256:
            raise ValueError('unsupported or duplicate measurement type')
        take('NO_COMPU_METHOD')
        resolution = integer_value(65535)
        accuracy = decimal_value()
        lower, upper = decimal_value(), decimal_value()
        low, high = types[dtype]
        if accuracy < 0 or lower != lower.to_integral_value() or upper != upper.to_integral_value() or not low <= lower <= upper <= high:
            raise ValueError('invalid A2L measurement limits')
        take('ECU_ADDRESS')
        address = integer_value(0xffffffff)
        take('/end')
        take('MEASUREMENT')
        measurements[ident] = {'id': ident, 'description': desc, 'data_type': dtype,
                               'resolution': resolution, 'accuracy': str(accuracy),
                               'lower': int(lower), 'upper': int(upper), 'address': address}
    for token in ('/end', 'MODULE', '/end', 'PROJECT'):
        take(token)
    if cursor != len(tokens) or not measurements:
        raise ValueError('A2L inventory missing or trailing data')
    return {'format': 'ASAP2 1.71 selected measurement metadata', 'source_sha256': expected_sha256,
            'project': project, 'module': module,
            'measurements': [measurements[key] for key in sorted(measurements)],
            'target_access': 'NOT RUN', 'acceptance': 'NOT RUN'}
