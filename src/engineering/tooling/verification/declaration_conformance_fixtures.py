"""Offline structural fixture runner for the published declaration schema.

This candidate checks JSON Schema structure, not declaration truth,
component compatibility, independent qualification or product acceptance.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path

# `jsonschema` is a CI verification-environment package, not a declared install
# requirement of `zarc-engineering` (pyproject.toml declares no runtime
# dependencies; see the same posture recorded in engineering/oaif2/validate.py).
# Imported inside `run_suite` so that loading this module from an installed wheel
# does not raise ModuleNotFoundError; the runner still needs the library to work.

SCHEMA_ID = "zarc.conformance/1.0.0"
SUITE_ID = "zarc.declaration-structure-fixtures/1"
LIMIT = 1024 * 1024
CATEGORIES = {"positive", "negative", "boundary"}
PROFILES = {
    "zarc.conformance/1.0.0": {
        "schema_id": "zarc.conformance/1.0.0",
        "suite_id": "zarc.declaration-structure-fixtures/1",
        "report_schema": "zarc.declaration-structure-fixture-report/1",
    },
    "zarc.exchange-package/1.0.0": {
        "schema_id": "zarc.exchange-package/1.0.0",
        "suite_id": "zarc.exchange-package-fixtures/1",
        "report_schema": "zarc.exchange-package-fixture-report/1",
    },
}


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("nonfinite JSON constant: " + value)


def _read_pinned(path, pin):
    if (type(pin) is not str or len(pin) != 64
            or any(ch not in "0123456789abcdef" for ch in pin)):
        raise ValueError("invalid input digest")
    with Path(path).open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if not raw or len(raw) > LIMIT or hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("input length or fingerprint mismatch")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                      parse_constant=_constant)


def _reject_references(value):
    if isinstance(value, dict):
        if {"$ref", "$dynamicRef", "$recursiveRef"} & value.keys():
            raise ValueError("reference resolution is outside the offline fixture scope")
        for child in value.values():
            _reject_references(child)
    elif isinstance(value, list):
        for child in value:
            _reject_references(child)


def run_suite(schema_path, suite_path, *, schema_sha256, suite_sha256, profile=SCHEMA_ID):
    entry = PROFILES.get(profile)
    if entry is None:
        raise ValueError("unsupported conformance profile")
    schema = _read_pinned(schema_path, schema_sha256)
    suite = _read_pinned(suite_path, suite_sha256)
    if (type(schema) is not dict or schema.get("$id") != entry["schema_id"]
            or schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema"):
        raise ValueError("unsupported schema identity")
    _reject_references(schema)
    from jsonschema import Draft202012Validator
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    if (type(suite) is not dict or set(suite) != {"schema", "profile", "cases"}
            or suite["schema"] != entry["suite_id"] or suite["profile"] != profile):
        raise ValueError("unsupported fixture inventory")
    cases = suite["cases"]
    if type(cases) is not list or not 1 <= len(cases) <= 128:
        raise ValueError("invalid fixture count")
    ids = set()
    categories = set()
    rows = []
    for case in cases:
        if (type(case) is not dict or set(case) != {"id", "category", "expected_valid", "input"}
                or type(case["id"]) is not str or not 1 <= len(case["id"]) <= 80
                or not all(c.isascii() and (c.isalnum() or c in "-_.") for c in case["id"])
                or case["id"] in ids or case["category"] not in CATEGORIES
                or type(case["expected_valid"]) is not bool):
            raise ValueError("invalid or duplicate fixture")
        if ((case["category"] == "positive" and not case["expected_valid"])
                or (case["category"] == "negative" and case["expected_valid"])):
            raise ValueError("fixture category contradicts expected validity")
        ids.add(case["id"])
        categories.add(case["category"])
        errors = list(validator.iter_errors(case["input"]))
        actual = not errors
        rows.append({"id": case["id"], "category": case["category"],
                     "expected_valid": case["expected_valid"], "actual_valid": actual,
                     "failed_keywords": sorted({str(error.validator) for error in errors}),
                     "result": "PASS" if actual == case["expected_valid"] else "FAIL"})
    if categories != CATEGORIES:
        raise ValueError("missing positive, negative or boundary fixtures")
    return {"schema": entry["report_schema"],
            "profile": profile, "fixture_version": entry["suite_id"],
            "schema_sha256": schema_sha256, "suite_sha256": suite_sha256,
            "rows": sorted(rows, key=lambda row: row["id"]),
            "result": "PASS" if all(row["result"] == "PASS" for row in rows) else "FAIL",
            "scope": "JSON_SCHEMA_STRUCTURE_ONLY",
            "unsupported": ["component semantic compatibility", "package integrity",
                            "truth of evidence", "signature and reviewer authority",
                            "independent conformance and physical qualification"],
            "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", required=True, type=Path)
    parser.add_argument("--schema-sha256", required=True)
    parser.add_argument("--suite", required=True, type=Path)
    parser.add_argument("--suite-sha256", required=True)
    parser.add_argument("--profile", default=SCHEMA_ID,
                        choices=sorted(PROFILES))
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = run_suite(args.schema, args.suite, schema_sha256=args.schema_sha256,
                       suite_sha256=args.suite_sha256, profile=args.profile)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, sort_keys=True, indent=2, allow_nan=False)
        handle.write("\n")
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
