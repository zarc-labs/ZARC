# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.platform.configuration_identity import (MAX_COMPONENTS, STAGES, main,
                                                         reconcile_identities)


class ConfigurationIdentityTests(unittest.TestCase):
    def setUp(self):
        stages = {}
        records = []
        for i, stage in enumerate(STAGES):
            allocation = dict(origin="source-"+stage, organization="org-"+str(i),
                              scope="lab", max_age_ms=100,
                              configuration_sha256=str(i)*64,
                              image_sha256="a"*64 if i >= 2 else None,
                              components={"service":"b"*64})
            stages[stage] = allocation
            records.append(dict(controller="ecu", stage=stage,
                                **{k:deepcopy(v) for k,v in allocation.items() if k != "max_age_ms"},
                                captured_ms=950, uncertainty_ms=5, quality="VALID"))
        self.plan = dict(schema="zarc.configuration-identity-plan/1",
                         configuration="fixture", controllers=[dict(id="ecu", stages=stages)])
        self.evidence = dict(schema="zarc.configuration-identity-evidence/1",
                             configuration="fixture", plan_sha256=sha256_object(self.plan),
                             records=records)

    def check(self, **overrides):
        self.evidence["plan_sha256"] = sha256_object(self.plan)
        args = dict(expected_plan_sha256=sha256_object(self.plan),
                    expected_evidence_sha256=sha256_object(self.evidence), as_of_ms=1000)
        return reconcile_identities(self.plan, self.evidence, **{**args, **overrides})

    def test_exact_five_stage_match_preserves_distinct_sources(self):
        result = self.check()
        self.assertEqual(result["result"], "MATCH")
        self.assertEqual([r["stage"] for r in result["stages"]], list(STAGES))
        self.assertEqual(len({r["observation"]["configuration_sha256"] for r in result["stages"]}), 5)
        self.assertFalse(result["deployment_authority"])
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result, self.check())

    def test_wrong_image_and_unexpected_component(self):
        self.evidence["records"][-1]["image_sha256"] = "c"*64
        self.evidence["records"][-1]["components"]["extra"] = "d"*64
        result = self.check()
        self.assertEqual(result["result"], "HOLD")
        self.assertEqual({f["code"] for f in result["findings"]},
                         {"IDENTITY_MISMATCH", "UNEXPECTED_COMPONENT"})
        self.assertEqual(result["stages"][-1]["observation"]["image_sha256"], "c"*64)

    def test_component_inventory_at_and_above_the_declared_maximum(self):
        """The component bound is inclusive: MAX_COMPONENTS admit, one more refuses.

        Every fixture in this file allocates a single component, so
        `_components` was only ever exercised far below its ceiling; tightening
        `len(value) <= MAX_COMPONENTS` to a strict `<` — which refuses a legal
        full inventory as "invalid component inventory" — kept this suite green.
        """
        for count, refuses in ((MAX_COMPONENTS, False), (MAX_COMPONENTS + 1, True)):
            with self.subTest(count=count):
                self.setUp()
                comps = {f"c{n:03d}": f"{n % 16:01x}" * 64 for n in range(count)}
                for stage in STAGES:
                    self.plan["controllers"][0]["stages"][stage]["components"] = deepcopy(comps)
                for row in self.evidence["records"]:
                    row["components"] = deepcopy(comps)
                if refuses:
                    with self.assertRaisesRegex(ValueError, "component inventory"):
                        self.check()
                else:
                    report = self.check()
                    self.assertEqual(report["result"], "MATCH")
                    self.assertEqual(report["findings"], [])
                    self.assertEqual(len(report["stages"][0]["expected"]["components"]), count)

    def test_absent_and_unexpected_controller(self):
        self.evidence["records"] = [dict(self.evidence["records"][-1], controller="unknown")]
        result = self.check()
        self.assertEqual({f["code"] for f in result["findings"]},
                         {"MISSING_CONTROLLER", "MISSING_STAGE", "UNEXPECTED_CONTROLLER"})
        self.assertEqual(len(result["stages"]), 6)

    def test_stale_uncertain_and_inaccessible_fields(self):
        row = self.evidence["records"][-1]
        row.update(captured_ms=905, uncertainty_ms=5, image_sha256=None,
                   components={"service":None})
        self.assertNotIn("STALE", {f["code"] for f in self.check()["findings"]})
        row["uncertainty_ms"] = 6
        self.assertEqual({f["code"] for f in self.check()["findings"]},
                         {"STALE", "INACCESSIBLE", "INACCESSIBLE_COMPONENT"})
        row.update(captured_ms=999, uncertainty_ms=2)
        self.assertIn("TIME_UNCERTAIN_OR_FUTURE", {f["code"] for f in self.check()["findings"]})

    def test_unavailable_and_wrong_source(self):
        row = self.evidence["records"][-1]
        row.update(quality="UNAVAILABLE", configuration_sha256=None, image_sha256=None,
                   components=None, organization="other")
        self.assertEqual({f["code"] for f in self.check()["findings"]},
                         {"SOURCE_MISMATCH", "OBSERVATION_UNAVAILABLE"})
        row["image_sha256"] = "a"*64
        with self.assertRaisesRegex(ValueError, "trusted values"):
            self.check()

    def test_duplicate_missing_stage_and_pin_refusal(self):
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.check(expected_evidence_sha256="0"*64)
        self.evidence["records"].append(deepcopy(self.evidence["records"][-1]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.check()
        self.evidence["records"].pop()
        self.evidence["records"].pop()
        self.assertEqual(self.check()["findings"][0]["code"], "MISSING_STAGE")

    def test_local_cli_holds_and_never_overwrites(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            p, e, output = (root / name for name in ("plan.json", "evidence.json", "report.json"))
            p.write_text(json.dumps(self.plan))
            self.evidence["records"][-1]["image_sha256"] = "c"*64
            e.write_text(json.dumps(self.evidence))
            args = ["--plan", str(p), "--evidence", str(e),
                    "--plan-sha256", sha256_object(self.plan), "--evidence-sha256",
                    sha256_object(self.evidence), "--as-of-ms", "1000", "--output", str(output)]
            self.assertEqual(main(args), 1)
            self.assertEqual(json.loads(output.read_text())["result"], "HOLD")
            with self.assertRaises(FileExistsError):
                main(args)
            e.write_text('{"schema":"one","schema":"two"}')
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                main(args)

if __name__ == "__main__":
    unittest.main()
