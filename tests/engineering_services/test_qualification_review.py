# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.qualification_review import RECORDED_BASIS, review_inputs, validate_worklist
from engineering.services.trust import openssl, sign_development
from engineering.tooling.requirements.generate_validation_plan import ROOT, build


class QualificationReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.worklist = build(ROOT)

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.keys, self.private, actors = {}, {}, {}
        for role in ("producer", "reviewer"):
            key = root / (role + ".pem")
            openssl("genpkey", "-algorithm", "ED25519", "-out", key)
            public = openssl("pkey", "-in", key, "-pubout")
            digest = sha256_bytes(public)
            self.private[role] = key
            self.keys[digest] = public
            actors[role] = {"identity": role, "organization": role + "-fixture", "key_sha256": digest}
        self.parent = next(row for row in self.worklist if not row["parent_id"]
                           and any(c["parent_id"] == row["id"] for c in self.worklist))
        self.clause = next(row for row in self.worklist if row["parent_id"] == self.parent["id"])
        expected, observed = b"fixture expected result", b"fixture captured result"
        self.expected, self.observed = sha256_bytes(expected), sha256_bytes(observed)
        self.artifacts = {self.expected: expected, self.observed: observed}
        self.campaign = {"schema": "zarc.qualification-review-campaign/1",
                         "source_commit": "a"*40, "requirements_manifest_sha256": "b"*64,
                         "configuration_sha256": "c"*64, "worklist_sha256": sha256_object(self.worklist),
                         "cases": {row["id"]: {"criterion_sha256": sha256_object(row),
                                              "environment": "SYNTHETIC_HOST", "test_id": "fixture",
                                              "expected_result_sha256": self.expected,
                                              "scope_review_sha256": "d"*64, **deepcopy(actors)}
                                   for row in (self.parent, self.clause)}}

    def signed(self, *, verdict="PASS", deviation="", environment="SYNTHETIC_HOST", decision="CONCUR"):
        case = self.campaign["cases"][self.parent["id"]]
        record = {"schema": "zarc.qualification-observation/1",
                  "campaign_sha256": sha256_object(self.campaign), "case_id": self.parent["id"],
                  **{k: self.campaign[k] for k in ("source_commit", "configuration_sha256")},
                  **{k: case[k] for k in ("criterion_sha256", "test_id", "producer", "expected_result_sha256")},
                  "environment": environment, "source_result": verdict, "deviation": deviation,
                  "raw_sha256": [self.observed]}
        review = {"schema": "zarc.qualification-review-observation/1",
                  "campaign_sha256": sha256_object(self.campaign), "case_id": self.parent["id"],
                  "producer_record_sha256": sha256_object(record), "reviewer": case["reviewer"],
                  "decision": decision, "finding": "fixture review"}
        return {"producer_record": record, "producer_signature": sign_development(canonical_bytes(record), self.private["producer"]),
                "review_record": review, "review_signature": sign_development(canonical_bytes(review), self.private["reviewer"])}

    def review(self, entries, **changes):
        args = {"expected_worklist_sha256": sha256_object(self.worklist),
                "expected_campaign_sha256": sha256_object(self.campaign)}
        return review_inputs(self.worklist, self.campaign, entries, self.artifacts, self.keys, **{**args, **changes})

    def test_signed_review_does_not_cover_clause(self):
        report = self.review([self.signed()])
        self.assertEqual(len(report["rows"]), 428)
        self.assertEqual(report["counts"], {"REVIEW_INPUT_CONSISTENT": 1, "HOLD": 0, "MISSING": 1, "OTHER_SCOPE_OPEN": 426})
        self.assertEqual(report["selected_input_result"], "HOLD")
        self.assertFalse(report["qualification_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["actual_independence"], "NOT VERIFIED")

    def test_failure_and_deviation_cannot_be_promoted(self):
        for verdict, deviation in (("FAIL", "negative fixture"), ("PASS", "unresolved deviation")):
            report = self.review([self.signed(verdict=verdict, deviation=deviation)])
            self.assertEqual(report["counts"]["HOLD"], 1)
            self.assertEqual(report["counts"]["REVIEW_INPUT_CONSISTENT"], 0)

    def test_tampering_and_wrong_scope_refused(self):
        entry = self.signed()
        entry["review_record"]["finding"] = "changed"
        with self.assertRaises(ValueError):
            self.review([entry])
        with self.assertRaisesRegex(ValueError, "scope mismatch"):
            self.review([self.signed(environment="PHYSICAL")])
        self.artifacts[self.observed] = b"altered"
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.review([self.signed()])

    def test_prose_scope_and_profile_are_not_planned_items(self):
        for update in ({"profile": "P-SAFETY and P-SECURITY, each independently selectable"},
                       {"scope": "H1 scope review"}):
            with self.subTest(update=update):
                worklist = deepcopy(self.worklist)
                worklist[0].update(update)
                with self.assertRaisesRegex(ValueError, "invalid or duplicate planned item"):
                    validate_worklist(worklist)

    def test_inherited_context_must_match_parent(self):
        for update in ({"planning_basis": RECORDED_BASIS}, {"gate": ""}, {"profile": "Core"}):
            with self.subTest(update=update):
                worklist = deepcopy(self.worklist)
                next(row for row in worklist if row["id"] == self.clause["id"]).update(update)
                with self.assertRaisesRegex(ValueError, "inherited clause planning context"):
                    validate_worklist(worklist)

    def test_legacy_signed_campaign_keeps_original_row_identity(self):
        self.worklist = deepcopy(self.worklist)
        for row in self.worklist:
            del row["planning_basis"]
            if row["parent_id"]:
                row["gate"] = ""
            if row["id"] in self.campaign["cases"]:
                self.campaign["cases"][row["id"]]["criterion_sha256"] = sha256_object(row)
        self.campaign["worklist_sha256"] = sha256_object(self.worklist)
        report = self.review([self.signed()])
        self.assertEqual(report["counts"]["REVIEW_INPUT_CONSISTENT"], 1)
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.worklist[0]["planning_basis"] = RECORDED_BASIS
        with self.assertRaisesRegex(ValueError, "invalid qualification worklist row"):
            validate_worklist(self.worklist)

    def test_missing_and_conflicting_review_authority(self):
        self.artifacts = {}
        report = self.review([])
        self.assertEqual(report["counts"]["MISSING"], 2)
        case = self.campaign["cases"][self.parent["id"]]
        case["reviewer"] = deepcopy(case["producer"])
        with self.assertRaisesRegex(ValueError, "separately allocated"):
            self.review([])


    def profile_case(self, identity, policy, result, environment):
        self.parent = next(row for row in self.worklist if row["id"] == identity)
        case = deepcopy(next(iter(self.campaign["cases"].values())))
        expected, observed = canonical_bytes(policy), canonical_bytes(result)
        self.expected, self.observed = sha256_bytes(expected), sha256_bytes(observed)
        self.artifacts = {self.expected: expected, self.observed: observed}
        case.update(criterion_sha256=sha256_object(self.parent), test_id="profile-observation-v1",
                    environment=environment, expected_result_sha256=self.expected)
        self.campaign["cases"] = {identity: case}
        return self.review([self.signed(environment=environment)])

    def test_timing_uses_physical_edges_and_uncertainty(self):
        scope = dict(target="board", workload="loaded")
        policy = dict(**scope, period_ns=100, deadline_ns=20, jitter_ns=3,
                      max_uncertainty_ns=1, samples=2)
        data = dict(**scope, uncertainty_ns=1, edges=[[0, 18], [101, 119]])

        def check(env):
            return self.profile_case("ZARC-ADOPT-053", policy, data, env)

        self.assertEqual(check("PHYSICAL")["selected_input_result"], "REVIEW_REQUIRED")
        with self.assertRaisesRegex(ValueError, "physical timing"):
            check("SYNTHETIC_HOST")
        data["edges"][1] = [102, 120]
        with self.assertRaisesRegex(ValueError, "jitter exceeded"):
            check("PHYSICAL")
        data["edges"][1] = [100, 119]
        with self.assertRaisesRegex(ValueError, "deadline exceeded"):
            check("PHYSICAL")

    def test_signed_monitoring_requires_conservation(self):
        policy = dict(retention_limit_s=30, max_event_bytes=100)
        row = dict(generated=2, retained=2, dropped=0, refused=0, retention_s=5, peak_event_bytes=42)
        data = dict(normal=row, overload=dict(row, retained=1, dropped=1),
                    unavailable=dict(row, retained=0, dropped=2), refused=dict(row, retained=0, refused=2))
        self.profile_case("ZARC-SEC-002", policy, data, "SIL")
        data["overload"]["dropped"] = 0
        with self.assertRaisesRegex(ValueError, "event accounting"):
            self.profile_case("ZARC-SEC-002", policy, data, "SIL")

    def test_unresolved_safety_scope_cannot_pass(self):
        data = {"sensor": dict(decision="APPLICABLE", rationale_sha256="a"*64, scenario_sha256="b"*64)}
        policy = {"functions": ["sensor"]}
        self.profile_case("ZARC-SAF-002", policy, data, "HIL")
        data["sensor"]["decision"] = "UNRESOLVED"
        with self.assertRaisesRegex(ValueError, "unresolved"):
            self.profile_case("ZARC-SAF-002", policy, data, "HIL")

    def test_peer_round_trip_requires_all_consumers(self):
        pins = dict(oaif_commit="d"*40, studio_commit="e"*40)
        policy = dict(**pins, canonical_sha256="a"*64, refusal_cases=["unknown"])
        peer = dict(input_sha256="a"*64, output_sha256="a"*64, refused=["unknown"])
        data = dict(**pins, peers={name: dict(peer) for name in ("OAIF", "ZARC", "ZARC-Studio")})
        self.profile_case("ZARC-INT-002", policy, data, "SIL")
        data["peers"]["ZARC-Studio"]["output_sha256"] = "b"*64
        with self.assertRaisesRegex(ValueError, "peer round trip"):
            self.profile_case("ZARC-INT-002", policy, data, "SIL")


    def test_baseline_scope_reports_missing_h0_and_refuses_other_manifest(self):
        from engineering.services.qualification_review import review_baseline_scope
        from engineering.tooling.governance.baseline_approval import MANIFEST, status

        def coverage():
            return review_baseline_scope(
                self.worklist, self.campaign, [], {}, self.keys,
                manifest_bytes=(ROOT / MANIFEST).read_bytes(), baseline_status=status(ROOT),
                expected_worklist_sha256=sha256_object(self.worklist),
                expected_campaign_sha256=sha256_object(self.campaign))

        with self.assertRaisesRegex(ValueError, "baseline mismatch"):
            coverage()
        self.campaign["requirements_manifest_sha256"] = sha256_bytes((ROOT / MANIFEST).read_bytes())
        report = coverage()
        self.assertGreater(report["h0_count"], 0)
        self.assertEqual(len(report["h0_open"]), report["h0_count"])
        self.assertEqual(report["acceptance"], "NOT RUN")

if __name__ == "__main__":
    unittest.main()
