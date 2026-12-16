# SPDX-License-Identifier: Apache-2.0
"""The published interface package and its coverage manifest must stay in step.

The audit finding CROSS-REV-000002 is that the package is published but not consumed. The first
remedy is a coverage manifest that states, per file and per shared record type, whether a definition
is authoritative, ad-hoc or simply unused. This module refuses:

  * a schema file that the manifest does not enumerate, and a manifest entry with no file;
  * a recorded digest that no longer matches the committed bytes;
  * a keyword that the platform subset validator refuses and that no declared extension covers;
  * a registry entry, ``$id`` or status that disagrees between the manifest and ``registry.json``;
  * a published schema that refuses the records the repository itself ships for it.
"""
import hashlib
import json
from pathlib import Path
import unittest

from engineering.local_exchange.json_schema import _ALLOWED, SchemaDefinitionError, validate
from engineering.local_exchange.registry import SchemaRegistry, SchemaError

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "interfaces" / "schemas"
MANIFEST_PATH = PACKAGE / "coverage-manifest.json"
FIXTURES = ROOT / "tests" / "fixtures" / "local-engineering"
STATUSES = {"authoritative-schema-consumed", "ad-hoc-pending", "not-shared"}
# A file cannot record its own committed digest; the manifest is pinned by the consumers instead.
SELF_DIGESTED = {MANIFEST_PATH.relative_to(ROOT).as_posix()}


def blob(path):
    return hashlib.sha1(b"blob %d\0" % path.stat().st_size + path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def keywords(node, found=None):
    """Every keyword a schema uses, recursing through the subschema positions."""
    if found is None:
        found = set()
    if isinstance(node, bool):
        return found
    if not isinstance(node, dict):
        return found
    for key, child in node.items():
        found.add(key)
        if key in {"properties", "$defs", "definitions"} and isinstance(child, dict):
            for sub in child.values():
                keywords(sub, found)
        elif key in {"additionalProperties", "items"} and isinstance(child, (dict, bool)):
            keywords(child, found)
        elif key in {"oneOf", "anyOf", "allOf"} and isinstance(child, list):
            for sub in child:
                keywords(sub, found)
    return found


class InterfacePackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = load(MANIFEST_PATH)
        cls.entries = {row["path"]: row for row in cls.manifest["published_files"]}
        cls.committed = sorted(
            p.relative_to(ROOT).as_posix() for p in PACKAGE.rglob("*.json") if p.is_file())

    def test_package_files_and_manifest_enumerate_the_same_set(self):
        # A new or renamed schema has to be recorded; an unrecorded file cannot pass here.
        self.assertEqual(sorted(self.entries), self.committed)
        self.assertEqual(len(self.entries), len(self.manifest["published_files"]))
        for path, row in self.entries.items():
            self.assertIn(row["status"], STATUSES, path)
            self.assertTrue(str(row["basis"]).strip(), path)
            if row["status"] == "authoritative-schema-consumed":
                self.assertTrue(row["studio_consumers"], path)
                self.assertTrue(all(c.startswith("contracts/") or c.startswith("tests/")
                                    for c in row["studio_consumers"]), path)

    def test_oaif_review_candidate_matches_local_delivery_bytes(self):
        pin = load(ROOT / "docs" / "oaif-review-pin.json")
        manifest_path = ROOT / "docs" / "oaif-review-manifest.json"
        candidate = load(manifest_path)
        self.assertEqual(pin["schema"], "oaif.consumer-review-pin/1")
        self.assertEqual(pin["candidate_repository"], "zarc-labs/OAIF")
        self.assertRegex(pin["candidate_commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(pin["status"], "REVIEW_ONLY")
        self.assertIs(pin["normative_admission"], False)
        self.assertEqual(blob(manifest_path), pin["manifest_git_blob"])
        self.assertEqual(candidate["version"], pin["candidate_version"])
        self.assertEqual(candidate["authority"], pin["authority"])
        self.assertEqual(pin["authority"], "zarc-labs/ZARC")
        self.assertIs(candidate["normative_admission"], False)
        self.assertEqual(len(candidate["contracts"]), 1)
        contract = candidate["contracts"][0]
        self.assertEqual(contract["id"], "synthetic.one-to-many-delivery/1")
        self.assertEqual(contract["license"], "MIT")
        target = PACKAGE / "engineering-exchange" / "delivery.json"
        self.assertEqual(contract["git_blob"], blob(target))
        self.assertEqual(contract["sha256"], hashlib.sha256(target.read_bytes()).hexdigest())
        self.assertEqual(contract["bytes"], target.stat().st_size)

    def test_recorded_digests_match_the_committed_bytes(self):
        for path, row in self.entries.items():
            if path in SELF_DIGESTED:
                self.assertIsNone(row["git_blob"])
                self.assertIsNone(row["sha256"])
                continue
            target = ROOT / path
            self.assertEqual(row["git_blob"], blob(target), path)
            self.assertEqual(row["sha256"], hashlib.sha256(target.read_bytes()).hexdigest(), path)
            self.assertEqual(row["bytes"], target.stat().st_size, path)

    def test_record_schemas_only_use_supported_or_declared_keywords(self):
        declared = {k for row in self.manifest["declared_extensions"] for k in row["keywords"]}
        for path, row in self.entries.items():
            if row["kind"] != "record-schema":
                continue
            used = keywords(load(ROOT / path))
            unsupported = sorted(used - _ALLOWED)
            if unsupported:
                # An unsupported keyword is only allowed while the manifest marks the file as a
                # declared dialect gap and names a defect for it.
                self.assertEqual(row["platform_validator"], "declared-dialect-gap", path)
                self.assertTrue(any(d["record_type"] == row["record_type"] for d in self.manifest["defects"]),
                                f"{path} uses {unsupported} with no recorded defect")
                self.assertTrue(set(unsupported) <= declared,
                                f"{path} uses {unsupported} outside the declared extension set")
            else:
                self.assertEqual(row["platform_validator"], "supported", path)

    def test_registry_membership_and_identifiers_agree_with_the_manifest(self):
        registry = load(PACKAGE / "local-engineering" / "registry.json")
        registered = {entry["file"] for entry in registry["schemas"].values()}
        for path, row in self.entries.items():
            name = Path(path).name
            if row["kind"] != "record-schema":
                self.assertFalse(row["in_schema_registry"], path)
                continue
            self.assertEqual(row["in_schema_registry"], name in registered, path)
            if row["in_schema_registry"]:
                resolved = SchemaRegistry().resolve(row["schema_id"])
                self.assertEqual(resolved.path.name, name, path)
                self.assertEqual(load(ROOT / path).get("$id"), row["schema_id"], path)
            else:
                # IFC-DEF-002: the one published record that crosses the repository boundary is the
                # one outside the registry, so the version policy cannot reach it.
                self.assertIsNone(load(ROOT / path).get("$id"), path)
                defect = [d for d in self.manifest["defects"] if d["record_type"] == row["record_type"]
                          and "registry" in d["description"]]
                self.assertTrue(defect, path)

    def test_published_schemas_admit_the_records_the_repository_ships(self):
        registry = SchemaRegistry()
        cases = [(FIXTURES / "supplier-workspace" / name, name) for name in (
            "workspace.json", "needs.json", "inventory.rev1.json", "inventory.rev2.json",
            "requirements.json", "design.json", "verification.json", "evidence.json",
            "permissions.json", "change-request.json", "conformance.json")]
        cases += [(FIXTURES / "cases" / f"H0-{i}.json", f"H0-{i}.json") for i in ("01", "02", "03", "04")]
        seen = set()
        for path, label in cases:
            self.assertTrue(path.exists(), label)
            record = load(path)
            schema_id = record["schema"]
            seen.add(schema_id)
            errors = validate(record, registry.resolve(schema_id).schema)
            self.assertEqual(errors, [], f"{label}: {errors}")

    def test_every_record_schema_is_reachable_from_a_manifest_record_type(self):
        types = {row["record_type"] for row in self.entries.values() if row["kind"] == "record-schema"}
        self.assertEqual(len(types), sum(1 for row in self.entries.values()
                                         if row["kind"] == "record-schema"))
        consumed = {row["record_type"] for row in self.entries.values()
                    if row["status"] == "authoritative-schema-consumed" and row["kind"] == "record-schema"}
        adhoc = {row["record_type"] for row in self.manifest["shared_record_types"]["entries"]}
        self.assertEqual(self.manifest["shared_record_types"]["ad_hoc_pending"], len(adhoc))
        self.assertEqual(self.manifest["shared_record_types"]["total_identified"], len(adhoc) +
                         self.manifest["shared_record_types"]["authoritative_schema_consumed"])
        # The claimed coverage has to be a subset of what is actually published.
        self.assertTrue(consumed <= types, consumed - types)
        for row in self.manifest["shared_record_types"]["entries"]:
            self.assertEqual(row["status"], "ad-hoc-pending", row["record_type"])
            self.assertIsNone(row["published_definition"], row["record_type"])
            self.assertTrue(row["zarc_files"] and row["studio_files"], row["record_type"])
            self.assertEqual(row["defect"], "IFC-DEF-003", row["record_type"])
        for row in self.manifest["studio_only_record_types"]:
            self.assertEqual(row["status"], "not-shared", row["record_type"])
            self.assertTrue(row["studio_files"], row["record_type"])

    def test_delivery_coverage_distinguishes_contract_tests_from_product_use(self):
        consumed = [row for row in self.entries.values()
                    if row["kind"] == "record-schema"
                    and row["status"] == "authoritative-schema-consumed"]
        for row in consumed:
            self.assertIn(row["studio_execution_scope"], {"test-only", "product"}, row["path"])
        claim = self.manifest["coverage_claim"]
        self.assertEqual(claim["published_schemas_consumed_by_studio"], len(consumed))
        self.assertEqual(claim["published_schemas_checked_by_studio_tests"],
                         sum(any(c.startswith("tests/") for c in row["studio_consumers"])
                             for row in consumed))
        self.assertEqual(claim["published_schemas_confirmed_in_studio_product"],
                         sum(row["studio_execution_scope"] == "product" for row in consumed))
        delivery = self.entries["interfaces/schemas/engineering-exchange/delivery.json"]
        self.assertEqual(delivery["studio_execution_scope"], "product")
        entry = delivery["studio_product_entrypoint"]
        self.assertEqual(entry["source_files"], ["cli/main.mjs", "cli/delivery-preview.mjs"])
        self.assertEqual(entry["scope"], "SYNTHETIC STRUCTURAL PREVIEW ONLY")
        self.assertEqual(entry["acceptance"], "NOT RUN")
        delivery_record = delivery["studio_product_evidence"]
        self.assertRegex(delivery_record["studio_head"], r"^[0-9a-f]{40}$")
        self.assertRegex(delivery_record["zarc_source"], r"^[0-9a-f]{40}$")
        self.assertGreater(delivery_record["workflow_run"], 0)
        self.assertGreater(delivery_record["artifact_id"], 0)
        self.assertEqual(delivery_record["recipients"], 3)
        self.assertEqual(delivery_record["structural_validation"], "PASS")
        self.assertEqual(delivery_record["semantic_verification"], "NOT RUN")
        self.assertEqual(delivery_record["acceptance"], "NOT RUN")
        self.assertIn("tests/zarc-contract-package.test.mjs", delivery["studio_consumers"])
        for row in self.entries.values():
            self.assertNotIn("tests/zarc-contract-consumption.test.mjs",
                             row.get("studio_consumers", ()))

    def test_a_schema_that_refuses_its_own_shape_is_reported(self):
        # Guard the guard: the validator used above does reject a broken record, so the admission
        # test cannot pass on an empty or inverted check.
        registry = SchemaRegistry()
        schema = registry.resolve("zarc.requirements/1.0.0").schema
        self.assertTrue(validate({"schema": "zarc.requirements/1.0.0"}, schema))
        with self.assertRaises(SchemaDefinitionError):
            validate({}, {"type": "object", "notAKeyword": True})
        with self.assertRaises(SchemaError):
            registry.resolve("zarc.nope/1.0.0")


if __name__ == "__main__":
    unittest.main()
