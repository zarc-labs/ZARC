"""The closure register may not claim more than its activities and evidence support."""
# SPDX-License-Identifier: Apache-2.0
import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.tooling.governance.wp_closure import (
    REPO_ROOT,
    REPORT,
    load,
    main,
    package_status,
    render,
    validate,
)

BLOCKER = {"activity": "WP-01.01", "missing": "hardware", "why": "no board",
           "authority": "custodian", "preparation": "plan", "closure_evidence": "signature"}
COUNTS = (15, 15, 15, 15, 18, 16, 15, 16, 18, 16, 24, 16, 20, 22, 18, 20, 20, 24)


def activity(index, status="PARTIALLY IMPLEMENTED", package=1):
    return [f"WP-{package:02d}.{index:02d}", f"Activity {index}", status]


def package(index, activities, blockers=(), evidence=("kept.txt",)):
    return {"id": f"WP-{index:02d}", "name": f"Package {index}", "objective": "objective",
            "exit_evidence": "evidence", "evidence": list(evidence),
            "activities": activities, "blockers": list(blockers)}


def register(packages):
    return {"schema": "zarc.wp-closure-register/1", "baseline": "ZARC 3.0.0",
            "assessed_against": "a" * 40, "limitations": ["limitation"],
            "work_packages": packages}


class ClosureRegisterTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "kept.txt").write_text("kept\n", encoding="utf-8")

    def base(self):
        return [package(index, [activity(number, package=index) for number in range(1, count + 1)])
                for index, count in enumerate(COUNTS, 1)]

    def rejects(self, packages, message):
        with self.assertRaisesRegex(ValueError, message):
            validate(self.root, register(packages))

    def test_synthetic_register_is_accepted(self):
        validate(self.root, register(self.base()))

    def test_inventory_is_fixed(self):
        self.rejects(self.base()[:17], "expected 18 work packages")
        swapped = self.base()
        swapped[0], swapped[1] = swapped[1], swapped[0]
        self.rejects(swapped, "numeric order")
        self.rejects(self.base()[:17] + [package(18, [activity(n, package=18) for n in range(1, 23)])],
                     "expected 323 closure activities")

    def test_activity_records_are_exact(self):
        packages = self.base()
        packages[0]["activities"][1][2] = "DONE"
        self.rejects(packages, "outside the recorded vocabulary")
        packages = self.base()
        packages[0]["activities"][1][0] = "WP-02.01"
        self.rejects(packages, "outside its package")
        packages = self.base()
        packages[0]["activities"][1] = list(packages[0]["activities"][0])
        self.rejects(packages, "duplicate activity")
        packages = self.base()
        packages[0]["activities"].reverse()
        self.rejects(packages, "numeric order")
        packages = self.base()
        packages[0]["activities"][0].append("note")
        validate(self.root, register(packages))

    def test_evidence_must_exist(self):
        packages = self.base()
        packages[0]["evidence"] = ["absent.txt"]
        self.rejects(packages, "does not exist")
        packages = self.base()
        packages[0]["evidence"] = []
        validate(self.root, register(packages))

    def test_blockers_are_complete_and_bound(self):
        packages = self.base()
        packages[0]["activities"][0][2] = "BLOCKED"
        self.rejects(packages, "without a recorded blocker")
        packages = self.base()
        packages[0]["activities"][0][2] = "BLOCKED"
        packages[0]["blockers"] = [BLOCKER]
        validate(self.root, register(packages))
        packages = self.base()
        packages[0]["blockers"] = [BLOCKER]
        self.rejects(packages, "only a BLOCKED activity")
        packages = self.base()
        packages[0]["activities"][0][2] = "BLOCKED"
        incomplete = dict(BLOCKER)
        del incomplete["authority"]
        packages[0]["blockers"] = [incomplete]
        self.rejects(packages, "must record")
        packages = self.base()
        packages[0]["activities"][0][2] = "BLOCKED"
        packages[0]["blockers"] = [dict(BLOCKER, authority=" ")]
        self.rejects(packages, "empty field")
        packages = self.base()
        packages[0]["activities"][0][2] = "BLOCKED"
        packages[0]["blockers"] = [dict(BLOCKER, activity="WP-01.02")]
        self.rejects(packages, "only a BLOCKED activity")

    def test_package_status_cannot_outrun_activities(self):
        items = [activity(n) for n in range(1, 15)] + [activity(15, "NOT STARTED")]
        self.assertEqual(package_status(package(1, items)), "PARTIALLY IMPLEMENTED")
        items = [activity(n, "IMPLEMENTED \u2014 NOT VERIFIED") for n in range(1, 15)] + [activity(15, "NOT STARTED")]
        self.assertEqual(package_status(package(1, items)), "IMPLEMENTED \u2014 NOT VERIFIED")
        items[0] = activity(1, "PARTIALLY IMPLEMENTED")
        self.assertEqual(package_status(package(1, items)), "PARTIALLY IMPLEMENTED")
        self.assertEqual(package_status(package(1, [activity(n, "NOT STARTED") for n in range(1, 16)])),
                         "NOT STARTED")
        self.assertEqual(package_status(package(1, [activity(n, "NOT STARTED") for n in range(1, 16)],
                                                [BLOCKER])), "BLOCKED")

    def test_complete_requires_everything(self):
        completed = [activity(n, "COMPLETE") for n in range(1, 16)]
        self.assertEqual(package_status(package(1, completed)), "COMPLETE")
        with self.assertRaisesRegex(ValueError, "unfinished activity"):
            package_status(package(1, completed[:-1] + [activity(15, "NOT STARTED")]))
        with self.assertRaisesRegex(ValueError, "cannot be COMPLETE"):
            package_status(package(1, completed, [BLOCKER]))

    def test_summary_counts_and_render_are_stable(self):
        data = register(self.base())
        text = render(data)
        self.assertIn("| WP-01 | Package 1 | PARTIALLY IMPLEMENTED | 15 | 0 | 0 | 0 |", text)
        self.assertIn("## WP-18 — Package 18", text)
        self.assertIn("Physical qualification", text)
        self.assertEqual(text, render(register(self.base())))

    def test_check_reports_stale_markdown(self):
        data = register(self.base())
        (self.root / REPORT).parent.mkdir(parents=True, exist_ok=True)
        (self.root / REPORT).write_text(render(data), encoding="utf-8", newline="\n")
        register_path = self.root / "docs" / "design" / "engineering-services" / "wp-closure-register.json"
        register_path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(main(["--check", "--root", str(self.root)]), 0)
        (self.root / REPORT).write_text("stale\n", encoding="utf-8")
        self.assertEqual(main(["--check", "--root", str(self.root)]), 1)
        (self.root / REPORT).unlink()
        self.assertEqual(main(["--check", "--root", str(self.root)]), 1)

    def test_committed_register_is_current(self):
        data = load(REPO_ROOT)
        self.assertEqual(len(data["work_packages"]), 18)
        self.assertEqual(sum(len(row["activities"]) for row in data["work_packages"]), 323)
        self.assertEqual((REPO_ROOT / REPORT).read_text(encoding="utf-8"), render(data))
        for row in data["work_packages"]:
            self.assertEqual(package_status(copy.deepcopy(row)),
                             render(data).split(f"## {row['id']} — ")[1].splitlines()[2].split("**Status:** ")[1])


if __name__ == "__main__":
    unittest.main()
