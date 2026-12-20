"""The assessment reconciliation tool must report staleness and never forge review state."""
# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stderr, redirect_stdout
import copy
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from engineering.local_exchange.serialization import git_blob_sha1, sha256_bytes

import engineering.tooling.pipeline.reconcile_assessment_pins as tool

HEAD = "f" * 40
REVIEWED = "a" * 40
DESIGN = "docs/architecture/5.0.0/06-software-design.md"
SOURCE = "src/engineering/services/component_contract.py"
COMPOSITION = "src/engineering/services/composition.py"
WORKFLOW = ".github/workflows/verify-architecture.yml"


def blob(content: str) -> str:
    data = content.encode("utf-8")
    return git_blob_sha1(data)


def record(rid: str, component: str = "CMP-001", **overrides) -> dict:
    item = {"requirement_id": rid, "disposition": "PARTIAL",
            "reviewed_base": REVIEWED, "allocation_review_base": REVIEWED,
            "reviewed_files": {SOURCE: blob("source"), "src/deleted.py": "b" * 64},
            "reviewed_allocation": {"component": component, "scope": "P", "gate": "G1",
                                    "interfaces": ["INT-001"]}}
    item.update(overrides)
    return item


def link(rid: str, source_paths: list) -> dict:
    return {"requirement_id": rid, "design": DESIGN, "source_paths": source_paths,
            "test_paths": [], "workflow": WORKFLOW, "scope": "reviewed mapping"}


class FakeSubprocess:
    """Stand in for the subprocess module so Git failures can be injected."""

    CalledProcessError = subprocess.CalledProcessError

    def __init__(self, run):
        self.run = run


class AssessmentReconciliationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "docs/design/engineering-services").mkdir(parents=True)
        register = self.root / "docs/requirements/5.0.0"
        register.mkdir(parents=True)
        (register / "requirements.csv").write_bytes(b"ID,Scope\nR1,P\nR2,P\nR3,P\n")
        (register / "clauses.csv").write_bytes(b"Clause_ID,Parent_ID,Scope\nR1.1,R1,P\n")
        allocation = self.root / "docs/architecture/5.0.0/traceability"
        allocation.mkdir(parents=True)
        (allocation / "requirements-traceability.csv").write_bytes(b"Requirement_ID,Component_ID\nR1,CMP-001\nR2,CMP-999\nR3,CMP-001\n")
        (allocation / "clause-traceability.csv").write_bytes(b"Clause_ID,Component_ID\nR1.1,CMP-001\n")
        self.write_json(tool.ASSESSMENTS_REL, {"schema": "zarc.implementation-assessments/2",
                                               "records": [record("R1"), record("R2", component="CMP-999"),
                                                           record("R3")]})
        self.write_json(tool.LINKS_REL, {"schema": 1, "links": [link("R1", [SOURCE]),
                                                               link("R2", ["src/absent.py"])]})
        (self.root / SOURCE).parent.mkdir(parents=True, exist_ok=True)
        (self.root / SOURCE).write_bytes(b"source")
        self.blobs = {DESIGN: blob("design"), SOURCE: blob("source"), COMPOSITION: blob("composition"),
                      WORKFLOW: blob("workflow")}

    def write_json(self, relative, payload):
        (self.root / relative).write_bytes((json.dumps(payload, indent=2) + "\n").encode("utf-8"))

    def patch(self, **values):
        for name, value in values.items():
            original = getattr(tool, name)
            tool.__dict__[name] = value
            self.addCleanup(setattr, tool, name, original)

    def run_main(self, argv, clean=False):
        self.patch(REPO_ROOT=self.root, current_head=lambda root: HEAD,
                   committed_blob_identities=lambda root: dict(self.blobs),
                   tracked_checkout_is_clean=lambda root: clean)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tool.main(argv)
        return code, out.getvalue() + err.getvalue()

    def controlled_state(self):
        return {relative: (self.root / relative).read_bytes()
                for relative in (tool.ASSESSMENTS_REL, tool.LINKS_REL)}

    def test_dry_run_default_writes_only_under_build(self):
        before = self.controlled_state()
        code, output = self.run_main(["--out", "build/recon"])
        self.assertEqual(code, 0)
        self.assertIn("Dry run", output)
        self.assertEqual(self.controlled_state(), before)
        written = sorted(path.relative_to(self.root).as_posix() for path in (self.root / "build/recon").iterdir())
        self.assertEqual(written, ["build/recon/candidate-links-proposed.json",
                                   "build/recon/reconciliation-report.json"])
        report = json.loads((self.root / "build/recon/reconciliation-report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["mode"], "dry-run")
        self.assertEqual(report["controlled_writes"], [])
        self.assertEqual(report["mapping_drift"]["records"], 3)
        self.assertEqual(report["mapping_drift"]["records_with_structural_gaps"], 3)

    def test_dry_run_outside_build_is_rejected(self):
        before = self.controlled_state()
        with self.assertRaises(SystemExit):
            self.run_main(["--out", "docs/recon"])
        self.assertEqual(self.controlled_state(), before)
        self.assertFalse((self.root / "docs/recon").exists())

    def test_apply_refuses_a_dirty_tracked_checkout(self):
        before = self.controlled_state()
        code, output = self.run_main(["--out", "build/recon", "--apply"], clean=False)
        self.assertEqual(code, 2)
        self.assertIn("REFUSED", output)
        self.assertEqual(self.controlled_state(), before)

    def test_apply_never_rewrites_assessment_records(self):
        before = self.controlled_state()
        code, output = self.run_main(["--out", "build/recon", "--apply"], clean=True)
        self.assertEqual(code, 0)
        self.assertIn("Assessment records were not written", output)
        after = self.controlled_state()
        self.assertEqual(after[tool.ASSESSMENTS_REL], before[tool.ASSESSMENTS_REL])
        links = json.loads((self.root / tool.LINKS_REL).read_text(encoding="utf-8"))["links"]
        self.assertEqual([item["requirement_id"] for item in links], ["R1", "R2", "R3"])
        generated = links[2]
        self.assertEqual(generated["source_paths"], [SOURCE])
        # A generated mapping is not a review record and must not claim one.
        self.assertNotIn("reviewed_base", generated)
        self.assertNotIn("reviewed_files", generated)
        report = json.loads((self.root / "build/recon/reconciliation-report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["controlled_writes"], [tool.LINKS_REL])

    def test_review_bases_are_reported_but_never_moved(self):
        records = [record("R1"), record("R2", allocation_review_base="c" * 40)]
        snapshot = copy.deepcopy(records)
        summary = tool.compare_review_bases(records, HEAD)
        self.assertEqual(records, snapshot)
        self.assertEqual(summary["reviewed_base_diverging"], 2)
        self.assertEqual(summary["allocation_review_base_diverging"], 2)
        self.assertEqual(summary["recorded_reviewed_bases"], {REVIEWED: 2})
        self.assertIn("new reviewer record", summary["action"])

    def test_pins_are_compared_against_committed_blob_identity(self):
        records = [record("R1")]
        snapshot = copy.deepcopy(records)
        pins = tool.compare_file_pins(records, self.blobs, self.root)
        self.assertEqual(records, snapshot)
        self.assertEqual(pins["pin_states"], {"UNCHANGED": 1, "PATH_NOT_TRACKED": 1})
        self.assertEqual(pins["changed_or_untracked_pins"], 1)
        other = tool.compare_file_pins([record("R1", reviewed_files={SOURCE: blob("edited"),
                                                                    DESIGN: "d" * 64})], self.blobs, self.root)
        self.assertEqual(other["pin_states"], {"CHANGED": 1, "NON_BLOB_IDENTITY_FORMAT": 1})

    def test_historical_sha256_pin_can_never_satisfy_the_consumer(self):
        digest = sha256_bytes(b"source")
        pins = tool.compare_file_pins([record("R1", reviewed_files={SOURCE: digest})], self.blobs, self.root)
        self.assertEqual(pins["pin_states"], {"NON_BLOB_IDENTITY_FORMAT": 1})
        self.assertEqual(pins["pins_still_matching_working_tree"], 1)
        self.assertEqual(pins["details"][0]["committed_blob"], self.blobs[SOURCE])

    def test_coverage_denominator_is_the_controlled_register(self):
        register = tool.register_ids(self.root)
        self.assertEqual(register, {"R1", "R2", "R3", "R1.1"})
        summary = tool.coverage([link("R1", [SOURCE]), link("R2", ["src/absent.py"]), link("R9", [SOURCE])],
                                [record("R1")], register, self.blobs)
        self.assertEqual(summary["register_total"], 4)
        self.assertEqual(summary["mapped"], 2)
        self.assertEqual(summary["mapped_with_tracked_source"], 1)
        self.assertEqual(summary["unmapped"], 2)
        self.assertEqual(summary["links_outside_register"], 1)
        self.assertIn("controlled register", summary["denominator"])
        _, output = self.run_main(["--out", "build/recon"])
        self.assertIn("1/4 (25.0%)", output)

    def test_empty_controlled_register_is_reported_never_divided(self):
        # A header-only controlled register is a named n/a, not a ZeroDivisionError.
        report = {"source_commit": "a" * 40,
                  "review_bases": {"reviewed_base_diverging": 0,
                                   "allocation_review_base_diverging": 0},
                  "file_pins": {"pin_states": {}, "pins_still_matching_working_tree": 0},
                  "coverage": {"register_total": 0, "mapped": 0,
                               "mapped_with_tracked_source": 0, "unmapped": 0,
                               "links_outside_register": 0, "assessments_outside_register": 0,
                               "denominator": "controlled register rows in probe.csv"},
                  "candidate_links_generated": [], "candidate_links_skipped": []}
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            tool.summarize(report)
        self.assertIn("0/0 (n/a", buffer.getvalue())

    def test_generated_mappings_require_tracked_template_paths(self):
        generated, skipped = tool.build_candidate_links(
            [record("R1"), record("R2", component="CMP-999"), record("R3"), record("R4", component="CMP-002")],
            [link("R1", [SOURCE])], self.blobs,
            {"R1": "CMP-001", "R2": "CMP-999", "R3": "CMP-001", "R4": "CMP-002"})
        self.assertEqual([item["requirement_id"] for item in generated], ["R3"])
        self.assertEqual([item["requirement_id"] for item in skipped], ["R2", "R4"])
        self.assertIn("no unambiguous current component mapping template", skipped[0]["reason"])

    def test_duplicate_register_identity_is_refused(self):
        (self.root / "docs/requirements/5.0.0/requirements.csv").write_bytes(b"ID,Scope\nR1,P\nR1,P\n")
        with self.assertRaisesRegex(ValueError, "duplicate identity"):
            tool.register_ids(self.root)

    def test_ambiguous_template_and_bad_json_are_refused(self):
        allocation = {"R1": "CMP-001", "R2": "CMP-001", "R3": "CMP-001"}
        generated, skipped = tool.build_candidate_links(
            [record("R3")], [link("R1", [SOURCE]), link("R2", [COMPOSITION])], self.blobs, allocation)
        self.assertEqual(generated, [])
        self.assertEqual(len(skipped), 1)
        path = self.root / "duplicate.json"
        path.write_text('{"a": 1, "a": 2}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
            tool.read_json(path)

    def test_mapping_note_never_claims_an_inspection(self):
        alloc = {"component": "CMP-001", "scope": "P", "gate": "G1", "interfaces": ["INT-001"]}
        for disposition in ("PARTIAL", "NOT_VERIFIED", "NOT_DEMONSTRATED", "EXTERNAL_GATE", "PHYSICAL_GATE",
                            "IMPLEMENTED"):
            note = tool.mapping_note("R1", disposition, alloc)
            self.assertIn("no source inspection, test execution or review was performed by this tool", note)
            self.assertIn("Tool-generated candidate mapping", note)
            if disposition in {"PARTIAL", "IMPLEMENTED"}:
                self.assertIn("this tool inspected no source", note)
            self.assertNotIn("verified by source inspection", note)

    def test_removed_provenance_mutation_helpers(self):
        self.assertFalse(hasattr(tool, "DESIGN_DOCS"))
        self.assertFalse(hasattr(tool, "sha256_file"))
        self.assertFalse(hasattr(tool, "reconcile_file_pins"))
        self.assertFalse(hasattr(tool, "build_unmapped_links"))

    def test_git_failure_is_never_silently_accepted(self):
        calls = []

        def empty_run(args, **kwargs):
            calls.append(kwargs)
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        self.patch(subprocess=FakeSubprocess(empty_run))
        with self.assertRaises(ValueError):
            tool.current_head(self.root)
        self.assertTrue(all(kwargs["check"] for kwargs in calls))

        def failing(args, **kwargs):
            raise subprocess.CalledProcessError(128, args)

        self.patch(subprocess=FakeSubprocess(failing))
        with self.assertRaises(subprocess.CalledProcessError):
            tool.current_head(self.root)
        with self.assertRaises(subprocess.CalledProcessError):
            tool.committed_blob_identities(self.root)
        with self.assertRaises(subprocess.CalledProcessError):
            tool.tracked_checkout_is_clean(self.root)

    def test_committed_identity_matches_the_consumer(self):
        from engineering.tooling.pipeline.assess_implementation import tracked_blobs
        root = Path(tool.__file__).resolve().parents[4]
        self.assertEqual(tool.committed_blob_identities(root), tracked_blobs(root))


class MappingDriftTests(unittest.TestCase):
    def test_historical_paths_and_unpinned_current_artifacts(self):
        old = {"requirement_id": "R1", "design": "d", "source_paths": ["old/a.py"],
               "test_paths": [], "workflow": "old.yml", "scope": "old"}
        new = {**old, "source_paths": ["new/a.py"], "test_paths": ["t"],
               "workflow": "new.yml", "scope": "new"}
        records = [{"requirement_id": "R1", "candidate_link": old,
                    "reviewed_files": {"d": "1", "old/a.py": "2"}}]
        links = [new]
        blobs = dict.fromkeys(["d", "new/a.py", "other/a.py", "t", "new.yml"], "x")
        before = copy.deepcopy((records, links, blobs))
        result = tool.compare_candidate_mappings(records, links, blobs)
        self.assertEqual((records, links, blobs), before)
        self.assertEqual(result["records_with_structural_gaps"], 1)
        row = result["details"][0]
        self.assertEqual(row["changed_fields"], ["source_paths", "test_paths", "workflow", "scope"])
        self.assertEqual(row["missing_reviewed_paths"], ["old/a.py"])
        self.assertEqual(row["missing_historical_link_paths"], ["old.yml", "old/a.py"])
        self.assertEqual(row["current_artifacts_without_review_pins"], ["new/a.py", "t"])
        self.assertEqual(row["relocation_hints"]["old/a.py"], ["new/a.py", "other/a.py"])
        self.assertEqual(row["missing_current_link_paths"], [])

    def test_order_only_change_is_not_drift(self):
        link = {"requirement_id": "R1", "design": "d", "source_paths": ["a", "b"],
                "test_paths": [], "workflow": None, "scope": "same"}
        record = {"requirement_id": "R1", "candidate_link": link,
                  "reviewed_files": dict.fromkeys(["d", "a", "b"], "x")}
        result = tool.compare_candidate_mappings([record], [{**link, "source_paths": ["b", "a"]}],
                                                record["reviewed_files"])
        self.assertEqual(result["records_with_structural_gaps"], 0)

    def test_missing_links_are_explicit(self):
        records = [{"requirement_id": "R1", "candidate_link": None, "reviewed_files": {}}]
        result = tool.compare_candidate_mappings(records, [], {})
        self.assertEqual(result["gap_counts"], {"CURRENT_LINK_ABSENT": 1, "HISTORICAL_LINK_ABSENT": 1})

    def test_duplicate_identity_refused(self):
        records = [{"requirement_id": "R1"}]
        with self.assertRaises(ValueError):
            tool.compare_candidate_mappings(records * 2, [], {})
        with self.assertRaises(ValueError):
            tool.compare_candidate_mappings([], [{"requirement_id": "R1"}] * 2, {})


if __name__ == "__main__":
    unittest.main()
