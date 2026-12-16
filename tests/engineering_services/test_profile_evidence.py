"""Scoped evidence pack inventory and separation regressions."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import hashlib
import unittest

from engineering.services.profile_evidence import WORK_PRODUCTS, build, fingerprint

REVISION = "a" * 40


class ProfileEvidenceTests(unittest.TestCase):
    def fixture(self, domains):
        config = {"id": "fixture", "selected_assurance_domains": domains}
        allocations = {d: {p: {"owner": d + "-owner", "due_gate": "G3"}
                           for p in WORK_PRODUCTS[d]} for d in domains}
        return config, {"source_commit": REVISION,
                        "expected_configuration_sha256": fingerprint(config),
                        "allocations": allocations, "records": [], "artifacts": {}}

    def add(self, kwargs, domain, product, raw=b"fixture evidence", result="PASS"):
        digest = hashlib.sha256(raw).hexdigest()
        kwargs["artifacts"][digest] = raw
        kwargs["records"].append({"domain": domain, "work_product": product,
                                  "configuration_sha256": kwargs["expected_configuration_sha256"],
                                  "source_commit": REVISION, "artifact_sha256": digest,
                                  "source_result": result, "finding": domain + " scoped finding"})

    def test_selected_domains_and_unselected_configuration(self):
        for domains in ([], ["safety"], ["security"], ["security", "safety"]):
            with self.subTest(domains=domains):
                config, kwargs = self.fixture(domains)
                report = build(config, **kwargs)
                self.assertEqual(set(report["packs"]), set(domains))
                self.assertEqual(report["acceptance"], "NOT RUN")
                self.assertFalse(report["certification_authority"])
                for domain, pack in report["packs"].items():
                    self.assertEqual([r["work_product"] for r in pack["rows"]], list(WORK_PRODUCTS[domain]))
                    self.assertEqual(pack["checklist_state"], "HOLD")
                    self.assertTrue(all(r["state"] == "MISSING" and r["owner"] and r["due_gate"]
                                        for r in pack["rows"]))

    def test_shared_artifact_requires_separate_domain_conclusions(self):
        config, kwargs = self.fixture(["safety", "security"])
        self.add(kwargs, "safety", "test_reports")
        first = build(config, **kwargs)
        self.assertEqual(first["packs"]["security"]["rows"][3]["state"], "MISSING")
        self.add(kwargs, "security", "test_reports", result="FAIL")
        result = build(config, **kwargs)
        a, b = [result["packs"][d]["rows"][3] for d in ("safety", "security")]
        self.assertEqual(a["artifact_sha256"], b["artifact_sha256"])
        self.assertEqual((a["state"], b["state"]), ("REVIEW_REQUIRED", "HOLD"))
        self.assertNotEqual(a["finding"], b["finding"])

    def test_complete_inventory_never_approves(self):
        config, kwargs = self.fixture(["safety", "security"])
        for domain, products in WORK_PRODUCTS.items():
            for product in products:
                self.add(kwargs, domain, product, (domain + product).encode())
        first = build(config, **kwargs)
        kwargs["records"].reverse()
        self.assertEqual(build(config, **kwargs), first)
        for pack in first["packs"].values():
            self.assertEqual(pack["checklist_state"], "REVIEW_REQUIRED")
            self.assertEqual(pack["independent_review"], "NOT RUN")
        self.assertEqual(first["pack_sha256"], fingerprint({k: v for k, v in first.items()
                                                            if k != "pack_sha256"}))

    def test_refuses_scope_identity_inventory_and_conclusion_errors(self):
        config, kwargs = self.fixture(["safety"])
        self.add(kwargs, "safety", "plan")
        for mutate in (
                lambda x: x["allocations"]["safety"].pop("plan"),
                lambda x: x["allocations"]["safety"]["plan"].update(owner=""),
                lambda x: x["records"].append(deepcopy(x["records"][0])),
                lambda x: x["records"][0].update(domain="security"),
                lambda x: x["records"][0].update(source_commit="b" * 40),
                lambda x: x["records"][0].update(configuration_sha256="b" * 64),
                lambda x: x["records"][0].update(artifact_sha256="b" * 64),
                lambda x: x["records"][0].update(source_result="APPROVED"),
                lambda x: x["records"][0].update(finding=""),
                lambda x: x["artifacts"].update({next(iter(x["artifacts"])): b"tampered"}),
                lambda x: x["artifacts"].update({hashlib.sha256(b"unused").hexdigest(): b"unused"}),
                lambda x: x.update(expected_configuration_sha256="b" * 64)):
            candidate = deepcopy(kwargs)
            mutate(candidate)
            with self.assertRaises(ValueError):
                build(config, **candidate)
        with self.assertRaises(ValueError):
            build(dict(config, selected_assurance_domains=["security"]), **kwargs)


if __name__ == "__main__":
    unittest.main()
