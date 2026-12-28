# SPDX-License-Identifier: Apache-2.0
"""Regression gate for the component ownership registry verifier (finding M-09).

Before ``engineering.tooling.governance.ownership_registry`` existed, the only
references to ``docs/governance/component-ownership-registry.json`` in the whole
repository were prose cross-links inside other governance records; no code, test, or
workflow loaded it. This suite is what stops that: it proves the verifier passes
against the registry as committed, and -- because a gate that never fails is not a
gate -- it proves each FAIL path on a temporary mutated copy. The committed registry
is never written to by this suite; the byte digest is asserted unchanged.

Known open items are not hidden. ``ACCEPTED_DEVIATIONS`` in the verifier names the
violations that survive in the committed registry pending the owner decision, and
``test_accepted_deviation_ledger_is_exact`` asserts that ledger is *exactly* the set
the gate reproduces, so a newly introduced violation fails and a resolved one fails
too until the entry is deleted.

Gap analysis (delivered here rather than as a dated file under docs/governance/,
because this task's constraints forbid creating files there while sibling agents own
that tree):

* The registry is now loaded by ``src/engineering/tooling/governance/ownership_registry.py``
  and by this suite; that closes the "declares a schema, nothing reads it" half of M-09.
* Measured at 38927068: all 24 ZARC-side/foreign paths resolve where the record says
  they should; counts {24, 22, 2} equalled the recomputed values; the 4 bound
  revisions are confirmed on the remote of the repository each one cites.
* Both OWNER-DECISION-REQUIRED items were answered by delegated owner direction on
  2026-12-18 (ODR-1 for CMP-X05, ODR-R1 for CMP-X22), so the committed counts are now
  {24, 24, 0}; the decisions and what remains implementation-only are recorded in
  ``docs/governance/delegated-decisions-2026-12-18.md`` and in each record's evidence.
* CMP-X19 lists exact historical and revision-qualified OAIF files; the historical
  anchor is unchanged. CMP-X08 inventories both the admission module and its
  build-side consumer; no accepted deviations remain in the committed ledger.
* Reported, deliberately not gated: ``ZARC_STUDIO_MASTER_TODO.md`` (CMP-X10) is present
  at the Studio pin 41e47283 but absent from Studio 9944724d and the Studio tip, so the
  CMP-X10 evidence string "files verified at Studio pin 41e47283 and main 9944724d"
  overstates what holds at main. A sibling repository moving must not redden ZARC CI.
"""
from pathlib import Path
import copy
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from engineering.tooling.governance import ownership_registry as gate

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / gate.REGISTRY_RELATIVE


def committed_registry():
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def component(registry, cid):
    return next(c for c in registry["components"] if c["id"] == cid)


def codes(report):
    return {(v["code"], v.get("component")) for v in report["violations"]}


def make_owner_decision_entry(registry, cid, *, repository=gate.AMBIGUOUS,
                             question="synthetic open question",
                             issues=("ZARC #1208 WP03",)):
    """Reshape a committed DEFINED record into the OWNER-DECISION-REQUIRED shape.

    The registry as committed has no open owner decisions (ODR-1 and ODR-R1 were
    answered on 2026-12-18), so the four rules that protect that state can only be
    proven by constructing the violating record here. Without this helper those tests
    would silently assert against a record shape the committed file no longer has.
    """
    entry = component(registry, cid)
    owner = entry["authoritative_owner"]
    owner["repository"] = repository
    entry["disposition"] = "OWNER-DECISION-REQUIRED"
    if question is not None:
        entry["question"] = question
    if issues is not None:
        entry["responsible_issues"] = list(issues)
    return entry


class OwnershipRegistryGateTests(unittest.TestCase):
    # ------------------------------------------------------------------ pass path
    def test_real_registry_is_reachable_and_parses(self):
        self.assertTrue(REGISTRY_PATH.is_file(), REGISTRY_PATH)
        registry = committed_registry()
        self.assertEqual(registry["schema"], gate.REGISTRY_SCHEMA)
        self.assertEqual(len(registry["components"]), 24)

    def test_gate_passes_against_the_committed_registry(self):
        report = gate.validate(committed_registry(), ROOT)
        self.assertEqual(report["violations"], [],
                         f"unexpected violations: {sorted(codes(report))}")
        self.assertEqual(report["result"], "PASS")

    def test_declared_counts_equal_recomputed_counts(self):
        report = gate.validate(committed_registry(), ROOT)
        self.assertEqual(report["counts"]["declared"], report["counts"]["recomputed"])
        self.assertEqual(report["counts"]["declared"],
                         {"components": 24, "defined": 24, "owner_decision_required": 0})

    def test_no_component_is_left_owner_decision_required(self):
        registry = committed_registry()
        ambiguous = sorted(c["id"] for c in registry["components"]
                           if c["authoritative_owner"]["repository"] == gate.AMBIGUOUS)
        required = sorted(c["id"] for c in registry["components"]
                          if c["disposition"] == "OWNER-DECISION-REQUIRED")
        self.assertEqual(ambiguous, [])
        self.assertEqual(required, ambiguous,
                         "AMBIGUOUS and OWNER-DECISION-REQUIRED must be the same set")
        # Both questions were answered by delegated owner direction on 2026-12-18;
        # a re-ambiguous record must not silently re-open them without a question.
        for cid in ("CMP-X05", "CMP-X22"):
            entry = component(registry, cid)
            self.assertEqual(entry["disposition"], "DEFINED", cid)
            self.assertNotIn("question", entry, cid)
            self.assertIn("DECIDED 2026-12-18", entry["evidence"], cid)

    # ------------------------------------------------------------------ FAIL paths
    def test_fail_mutated_counts(self):
        registry = committed_registry()
        registry["counts"]["defined"] = 21
        report = gate.validate(registry, ROOT)
        self.assertIn(("COUNTS_MISMATCH", None), codes(report))
        self.assertEqual(report["result"], "FAIL")

    def test_fail_counts_drift_after_adding_a_component(self):
        registry = committed_registry()
        registry["components"].append(copy.deepcopy(component(registry, "CMP-X18")))
        registry["components"][-1]["id"] = "CMP-X25"
        report = gate.validate(registry, ROOT)
        self.assertIn(("COUNTS_MISMATCH", None), codes(report),
                      "counts must be recomputed, not merely restated")

    def test_fail_owner_decision_entry_with_empty_question(self):
        registry = committed_registry()
        make_owner_decision_entry(registry, "CMP-X05", question="   ")
        report = gate.validate(registry, ROOT)
        self.assertIn(("OWNER_DECISION_QUESTION_MISSING", "CMP-X05"), codes(report))

    def test_fail_owner_decision_entry_without_responsible_issues(self):
        registry = committed_registry()
        make_owner_decision_entry(registry, "CMP-X22", issues=())
        report = gate.validate(registry, ROOT)
        self.assertIn(("OWNER_DECISION_RESPONSIBLE_ISSUES_MISSING", "CMP-X22"), codes(report))

    def test_fail_owner_decision_entry_not_marked_ambiguous(self):
        registry = committed_registry()
        make_owner_decision_entry(registry, "CMP-X05", repository="zarc-labs/ZARC")
        report = gate.validate(registry, ROOT)
        self.assertIn(("OWNER_DECISION_REPOSITORY_NOT_AMBIGUOUS", "CMP-X05"), codes(report))

    def test_fail_nonexistent_zarc_path(self):
        registry = committed_registry()
        paths = component(registry, "CMP-X06")["authoritative_owner"]["paths"]
        paths.append("src/engineering/tooling/verification/definitely_not_here.py")
        report = gate.validate(registry, ROOT)
        self.assertIn(("ZARC_PATH_MISSING_AT_HEAD", "CMP-X06"), codes(report))
        self.assertIn(("ZARC_PATH_MISSING_AT_BOUND_REVISION", "CMP-X06"), codes(report))

    def test_fail_quiet_undefined_owner(self):
        """A DEFINED entry may not hide an unowned or unknown-repository component."""
        registry = committed_registry()
        component(registry, "CMP-X18")["authoritative_owner"]["repository"] = "zarc-labs/Elsewhere"
        report = gate.validate(registry, ROOT)
        self.assertIn(("REPOSITORY_UNKNOWN", "CMP-X18"), codes(report))

    def test_fail_ambiguous_component_marked_defined(self):
        registry = committed_registry()
        entry = component(registry, "CMP-X22")
        entry["authoritative_owner"]["repository"] = gate.AMBIGUOUS
        report = gate.validate(registry, ROOT)
        self.assertIn(("AMBIGUOUS_WITHOUT_OWNER_DECISION", "CMP-X22"), codes(report))

    def test_fail_unknown_schema_is_an_input_error_not_a_green_run(self):
        registry = committed_registry()
        registry["schema"] = "zarc.component-ownership-registry/2"
        with self.assertRaises(gate.RegistryError):
            gate.validate(registry, ROOT)

    def test_fail_new_same_capability_implementation(self):
        """Implementation drift: an unaccounted file matching a component capability.

        Remove the build-side consumer from the reviewed CMP-X08 inventory and
        prove the ordinary gate reports it as unaccounted; no exception is needed.
        """
        registry = committed_registry()
        component(registry, "CMP-X08")["authoritative_owner"]["paths"] = [
            "src/engineering/simulation/p01_project.py"]
        report = gate.validate(registry, ROOT)
        drift = [v for v in report["violations"] if v["code"] == "IMPLEMENTATION_DRIFT"]
        self.assertTrue(any(any(p.endswith("p01_project_build.py") for p in v.get("paths") or [])
                            for v in drift),
                        f"drift on p01_project_build.py not detected: {drift}")

    def test_fail_unledgered_drift_violates_immediately(self):
        """A widened pattern on an unaccepted component fails without strict mode."""
        registry = committed_registry()
        registry["detection_patterns"] = {"CMP-X18": ["src/engineering/tooling/evidence/*.py"]}
        report = gate.validate(registry, ROOT)
        drift = [v for v in report["violations"]
                 if v["code"] == "IMPLEMENTATION_DRIFT" and v["component"] == "CMP-X18"]
        self.assertEqual(len(drift), 1, f"expected an unaccepted drift failure: {drift}")
        self.assertGreater(len(drift[0]["paths"]), 1,
                           "the widened pattern must expose several unaccounted modules")
        self.assertEqual(report["result"], "FAIL")

    def test_revision_paths_preserve_historical_anchor_and_close_cmp_x19(self):
        registry = committed_registry()
        self.assertEqual(registry["bound_revisions"]["zarc"],
                         "2eb68bfb2e12ce7890c8d2c401d35dc739f3e151")
        report = gate.validate(registry, ROOT, strict=True)
        self.assertFalse(any(v.get("component") == "CMP-X19"
                             for v in report["violations"]))
        self.assertNotIn(("PATH_GRAMMAR_INVALID", "CMP-X19"), gate.ACCEPTED_DEVIATIONS)
        self.assertNotIn(("IMPLEMENTATION_DRIFT", "CMP-X19"), gate.ACCEPTED_DEVIATIONS)

    def test_revision_qualified_file_removed_from_inventory_exposes_drift(self):
        registry = committed_registry()
        owner = component(registry, "CMP-X19")["authoritative_owner"]
        omitted = owner["revision_paths"][0]["paths"].pop()
        report = gate.validate(registry, ROOT)
        self.assertTrue(any(v["code"] == "IMPLEMENTATION_DRIFT"
                            and v["component"] == "CMP-X19"
                            and omitted in v["paths"] for v in report["violations"]))

    def test_revision_qualified_paths_fail_for_unresolved_commit(self):
        registry = committed_registry()
        owner = component(registry, "CMP-X19")["authoritative_owner"]
        owner["revision_paths"][0]["revision"] = "0" * 40
        report = gate.validate(registry, ROOT)
        self.assertIn(("REVISION_PATHS_INVALID_REVISION", "CMP-X19"), codes(report))

    def test_revision_qualified_path_cannot_claim_file_before_it_existed(self):
        registry = committed_registry()
        owner = component(registry, "CMP-X19")["authoritative_owner"]
        owner["revision_paths"][0]["revision"] = registry["bound_revisions"]["zarc"]
        report = gate.validate(registry, ROOT)
        self.assertIn(("REVISION_PATH_MISSING_AT_REVISION", "CMP-X19"), codes(report))

    def test_revision_qualified_path_rejects_directory_and_duplicate(self):
        registry = committed_registry()
        owner = component(registry, "CMP-X19")["authoritative_owner"]
        paths = owner["revision_paths"][0]["paths"]
        paths.extend([paths[0], "src/engineering/tooling/verification"])
        report = gate.validate(registry, ROOT)
        self.assertIn(("REVISION_PATHS_DUPLICATE", "CMP-X19"), codes(report))
        self.assertIn(("REVISION_PATH_MISSING_AT_REVISION", "CMP-X19"), codes(report))

    def test_fail_dead_detection_pattern(self):
        registry = committed_registry()
        registry["detection_patterns"] = {"CMP-X18": ["no/such/place/*nothing*.py"]}
        report = gate.validate(registry, ROOT)
        self.assertIn(("DETECTION_PATTERN_NO_MATCH", "CMP-X18"), codes(report))

    def test_fail_detection_pattern_for_unknown_component(self):
        registry = committed_registry()
        registry["detection_patterns"] = {"CMP-X99": ["src/**/*.py"]}
        report = gate.validate(registry, ROOT)
        self.assertIn(("DETECTION_PATTERN_UNKNOWN_COMPONENT", "CMP-X99"), codes(report))

    def test_fail_unknown_top_level_key(self):
        registry = committed_registry()
        registry["owner_fiat"] = "silently changed elsewhere"
        report = gate.validate(registry, ROOT)
        self.assertIn(("TOP_LEVEL_KEY_UNKNOWN", None), codes(report))

    def test_fail_short_bound_revision(self):
        """Abbreviated citations are not acceptable as bound revisions."""
        registry = committed_registry()
        registry["bound_revisions"]["zarc"] = "2eb68bfb"
        report = gate.validate(registry, ROOT)
        self.assertIn(("BOUND_REVISION_NOT_FULL_SHA", None), codes(report))

    def test_fail_duplicate_component_id(self):
        registry = committed_registry()
        registry["components"].append(copy.deepcopy(component(registry, "CMP-X01")))
        report = gate.validate(registry, ROOT)
        self.assertIn(("COMPONENT_ID_DUPLICATE", "CMP-X01"), codes(report))

    # ------------------------------------------------------- accepted-deviation ledger
    def test_accepted_deviation_ledger_is_exact(self):
        report_strict = gate.validate(committed_registry(), ROOT, strict=True)
        reproduced = {(v["code"], v.get("component")) for v in report_strict["violations"]}
        self.assertEqual(reproduced, set(gate.ACCEPTED_DEVIATIONS),
                         "the committed registry's open items must equal the ledger exactly")
        self.assertEqual(report_strict["result"], "FAIL" if reproduced else "PASS",
                         "strict mode must surface any outstanding accepted items")
        self.assertEqual(gate.ACCEPTED_DEVIATIONS, {})

    def test_accepted_deviation_resolves_to_stale_failure(self):
        registry = committed_registry()
        # A synthetic obsolete exception must still fail after the underlying
        # inventory has been corrected; the production ledger remains empty.
        exception = {("IMPLEMENTATION_DRIFT", "CMP-X08"): {
            "reason": "synthetic previously observed drift"}}
        with patch.dict(gate.ACCEPTED_DEVIATIONS, exception, clear=True):
            report = gate.validate(registry, ROOT)
        stale = {(s["code"], s["component"]) for s in report["stale_accepted_deviations"]}
        self.assertIn(("IMPLEMENTATION_DRIFT", "CMP-X08"), stale)
        self.assertIn(("ACCEPTED_DEVIATION_STALE", "CMP-X08"), codes(report))

    def test_accepted_deviation_only_applies_to_exact_pair(self):
        registry = committed_registry()
        component(registry, "CMP-X08")["authoritative_owner"]["paths"] = [
            "src/engineering/simulation/p01_project.py"]
        exception = {("IMPLEMENTATION_DRIFT", "CMP-X08"): {
            "reason": "synthetic previously observed drift"}}
        with patch.dict(gate.ACCEPTED_DEVIATIONS, exception, clear=True):
            ordinary = gate.validate(registry, ROOT)
            strict = gate.validate(registry, ROOT, strict=True)
        self.assertEqual(ordinary["result"], "PASS")
        self.assertIn(("IMPLEMENTATION_DRIFT", "CMP-X08"), codes(strict))
        self.assertEqual(strict["result"], "FAIL")

    def test_no_unaccepted_violation_in_committed_state(self):
        """Guard against an accepted-deviation entry masking a different violation."""
        report = gate.validate(committed_registry(), ROOT)
        self.assertEqual(report["stale_accepted_deviations"], [])
        self.assertEqual(len(report["accepted_deviations"]), len(gate.ACCEPTED_DEVIATIONS))

    # ------------------------------------------------------------------ hermeticity
    def test_default_run_does_not_touch_the_network(self):
        report = gate.validate(committed_registry(), ROOT)
        statuses = {f["status"] for f in report["findings"] if f["code"] == "FOREIGN_PATH"}
        self.assertEqual(statuses, {"NOT VERIFIED"},
                         "foreign paths must read NOT VERIFIED unless --verify-remote")
        self.assertFalse(report["verify_remote"])

    def test_committed_registry_is_never_mutated(self):
        before = REGISTRY_PATH.read_bytes()
        registry = committed_registry()
        component(registry, "CMP-X05")["question"] = ""
        gate.validate(registry, ROOT)
        self.assertEqual(REGISTRY_PATH.read_bytes(), before,
                         "the committed registry must be byte-identical after the suite")

    def test_main_writes_json_report_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as directory:
            scratch = Path(directory)
            report_path = scratch / "ownership-registry-verification.json"
            self.assertEqual(gate.main(["--repo-root", str(ROOT), "--quiet",
                                       "--report", str(report_path)]), 0)
            self.assertTrue(report_path.is_file())
            written = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(written["schema"],
                             "zarc.component-ownership-registry-verification/1")
            self.assertEqual(written["result"], "PASS")

            broken = scratch / "broken.json"
            registry = committed_registry()
            registry["counts"]["components"] = 99
            broken.write_text(json.dumps(registry), encoding="utf-8")
            self.assertEqual(gate.main(["--repo-root", str(ROOT), "--quiet",
                                        "--registry", str(broken),
                                        "--report", str(report_path)]), 1)
            self.assertEqual(gate.main(["--repo-root", str(ROOT), "--quiet",
                                        "--registry", str(report_path)]), 2,
                             "a non-registry JSON input is an input error, not a pass")

    def test_module_is_not_an_undispatched_cli_entry_point(self):
        """No __main__ block: the unified CLI and catalog own dispatch (issue #1226)."""
        source = (Path(gate.__file__)).read_text(encoding="utf-8")
        self.assertNotIn('__name__ == "__main__"', source)
        self.assertNotIn("__name__ == '__main__'", source)

    def test_report_directory_is_gitignored(self):
        result = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q",
                                 gate.REPORT_RELATIVE], capture_output=True)
        self.assertEqual(result.returncode, 0,
                         f"{gate.REPORT_RELATIVE} must not be a tracked artifact")


if __name__ == "__main__":
    unittest.main()
