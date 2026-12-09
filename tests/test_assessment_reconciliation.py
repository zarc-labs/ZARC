"""The assessment reconciliation tool must report staleness and never forge review state."""
# SPDX-License-Identifier: MIT
from contextlib import redirect_stderr, redirect_stdout
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import engineering.tooling.pipeline.reconcile_assessment_pins as tool

HEAD = "f" * 40
REVIEWED = "a" * 40
DESIGN = "docs/architecture/5.0.0/06-software-design.md"
SOURCE = "src/engineering/services/component_contract.py"
COMPOSITION = "src/engineering/services/composition.py"
WORKFLOW = ".github/workflows/verify-architecture.yml"
ALLOCATION = {"R1": "CMP-001", "R2": "CMP-777", "R3": "CMP-001", "R4": "CMP-003"}


def blob(content: str) -> str:
    data = content.encode("utf-8")
    return hashlib.sha1(f"blob {len(data)}\0".encode("utf-8") + data).hexdigest()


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
        self.write_json(tool.ASSESSMENTS_REL, {"schema": "zarc.implementation-assessments/2",
                                               "records": [record("R1"), record("R2", component="CMP-999"),
                                                           record("R3")]})
        self.write_json(tool.LINKS_REL, {"schema": 1, "links": [link("R1", [SOURCE]),
                                                               link("R2", ["src/absent.py"])]})
        (self.root / SOURCE).parent.mkdir(parents=True, exist_ok=True)
        (self.root / SOURCE).write_bytes(b"source")
        self.write_allocation()
        self.blobs = {DESIGN: blob("design"), SOURCE: blob("source"), COMPOSITION: blob("composition"),
                      WORKFLOW: blob("workflow")}

    def write_json(self, relative, payload):
        (self.root / relative).write_bytes((json.dumps(payload, indent=2) + "\n").encode("utf-8"))

    def write_allocation(self, allocation=None):
        path = self.root / tool.ALLOCATION_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = ["Requirement_ID,Component_ID"]
        rows += [f"{rid},{component}" for rid, component in (allocation or ALLOCATION).items()]
        path.write_bytes(("\n".join(rows) + "\n").encode("utf-8"))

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
                                   "build/recon/observation-history.jsonl",
                                   "build/recon/reconciliation-report.json"])
        report = json.loads((self.root / "build/recon/reconciliation-report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["mode"], "dry-run")
        self.assertEqual(report["controlled_writes"], [])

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
        digest = hashlib.sha256(b"source").hexdigest()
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

    def test_generated_mappings_require_tracked_template_paths(self):
        generated, repairs, skipped = tool.build_candidate_links(
            [record("R1"), record("R2", component="CMP-999"), record("R3"),
             record("R4", component="CMP-002")],
            [link("R1", [SOURCE])], self.blobs, ALLOCATION)
        self.assertEqual([item["requirement_id"] for item in generated], ["R3"])
        self.assertEqual(repairs, [])
        self.assertEqual([item["requirement_id"] for item in skipped], ["R2", "R4"])
        self.assertIn("no candidate template derived from the controlled registers", skipped[0]["reason"])

    def test_templates_are_derived_from_the_controlled_registers(self):
        templates = tool.artifact_templates(
            [record("R1"), record("R3")], [link("R1", [SOURCE])], ALLOCATION, self.blobs)
        self.assertEqual(sorted(templates), ["CMP-001"])
        self.assertEqual(templates["CMP-001"]["source_paths"], [SOURCE])
        self.assertEqual(templates["CMP-001"]["workflows"], [WORKFLOW])
        # A mapping whose own references do not resolve cannot seed a template.
        broken = tool.artifact_templates(
            [record("R2")], [link("R2", ["src/absent.py"])], ALLOCATION, self.blobs)
        self.assertEqual(broken, {})

    def test_unresolvable_existing_mapping_is_repaired_not_ignored(self):
        allocation = dict(ALLOCATION, R2="CMP-001")
        generated, repairs, skipped = tool.build_candidate_links(
            [record("R1"), record("R2")],
            [link("R1", [SOURCE]), link("R2", ["src/absent.py"])], self.blobs, allocation)
        self.assertEqual(generated, [])
        self.assertEqual([item["requirement_id"] for item in repairs], ["R2"])
        self.assertEqual(repairs[0]["source_paths"], [SOURCE])
        self.assertEqual(skipped, [])

    def test_repair_replaces_the_broken_link_on_apply(self):
        allocation = dict(ALLOCATION, R2="CMP-001")
        self.write_allocation(allocation)
        self.write_json(tool.LINKS_REL, {"schema": 1, "links": [link("R1", [SOURCE]),
                                                                 link("R2", ["src/absent.py"])]})
        code, _ = self.run_main(["--out", "build/recon", "--apply"], clean=True)
        self.assertEqual(code, 0)
        links = json.loads((self.root / tool.LINKS_REL).read_text(encoding="utf-8"))["links"]
        self.assertEqual([item["requirement_id"] for item in links], ["R1", "R2", "R3"])
        self.assertEqual(links[1]["source_paths"], [SOURCE])

    def test_unresolved_and_withdrawn_workflow_references_are_distinguished(self):
        missing = link("R1", [SOURCE])
        missing["workflow"] = ".github/workflows/absent.yml"
        self.assertTrue(tool.validate_link(missing, self.blobs))
        self.assertEqual(tool.validate_link(missing, self.blobs, {missing["workflow"]}), [])

    def test_duplicate_register_identity_is_refused(self):
        (self.root / "docs/requirements/5.0.0/requirements.csv").write_bytes(b"ID,Scope\nR1,P\nR1,Q\n")
        with self.assertRaisesRegex(ValueError, "duplicate identity R1"):
            tool.register_ids(self.root)

    def test_duplicate_json_field_is_refused(self):
        path = self.root / "duplicate.json"
        path.write_bytes(b'{"a": 1, "a": 2}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON field: a"):
            tool.read_json(path)

    def test_duplicate_assessment_record_is_refused(self):
        self.write_json(tool.ASSESSMENTS_REL, {"schema": "zarc.implementation-assessments/3",
                                               "records": [record("R1"), record("R1")]})
        with self.assertRaisesRegex(ValueError, "duplicate assessment record: R1"):
            tool.load_controlled(self.root)

    def test_conflicting_current_allocation_is_refused(self):
        path = self.root / tool.ALLOCATION_REL
        path.write_bytes(b"Requirement_ID,Component_ID\nR1,CMP-001\nR1,CMP-002\n")
        with self.assertRaisesRegex(ValueError, "conflicting current allocations for R1"):
            tool.current_allocation(self.root)

    def test_recorded_review_allocation_is_reported_against_the_current_one(self):
        summary = tool.allocation_divergence([record("R1", component="CMP-002")], ALLOCATION)
        self.assertEqual(summary["diverging"], 1)
        self.assertEqual(summary["details"][0]["recorded"], "CMP-002")
        self.assertEqual(summary["details"][0]["current"], "CMP-001")
        self.assertIn("recorded reviews are untouched", summary["action"])

    def test_earlier_observations_are_never_replaced(self):
        self.assertEqual(self.run_main(["--out", "build/recon"])[0], 0)
        self.assertEqual(self.run_main(["--out", "build/recon"])[0], 0)
        written = sorted(path.name for path in (self.root / "build/recon").iterdir()
                         if path.name != "observation-history.jsonl")
        self.assertEqual(written, ["candidate-links-proposed-2.json", "candidate-links-proposed.json",
                                   "reconciliation-report-2.json", "reconciliation-report.json"])
        history = (self.root / "build/recon/observation-history.jsonl").read_text(encoding="utf-8")
        self.assertEqual(len(history.strip().splitlines()), 2)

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


if __name__ == "__main__":
    unittest.main()
