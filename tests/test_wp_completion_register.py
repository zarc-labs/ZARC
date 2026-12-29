"""The closure register may not claim more than its activities and evidence support."""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import copy
import io
import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.tooling.governance.wp_closure import (
    REGISTER,
    REPO_ROOT,
    REPORT,
    load,
    main,
    package_status,
    render,
    resolve_assessed_revision,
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


def register(packages, anchor="a" * 40):
    return {"schema": "zarc.wp-closure-register/1", "baseline": "ZARC 3.0.0",
            "assessed_against": anchor, "limitations": ["limitation"],
            "work_packages": packages}


class ClosureRegisterTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "kept.txt").write_text("kept\n", encoding="utf-8")
        self.head = None

    def git(self, *arguments):
        return subprocess.run(["git", "-C", str(self.root), *arguments],
                              capture_output=True, text=True, timeout=120)

    def repo(self):
        """Turn the fixture root into a checkout, so its tip is a commit git can confirm.

        Deep-review 2026-12-29, lane Z4 (row F-14): `render` no longer accepts an anchor it has
        not resolved, so the synthetic fixtures must supply a real commit object instead of the
        made-up hex they used to carry. The hex is still what the refusal tests need -- they just
        have to be wrong on purpose.
        """
        if self.head is None:
            for arguments in (["init", "-q"], ["add", "-A"],
                              ["-c", "user.name=closure", "-c", "user.email=closure@invalid",
                               "commit", "-q", "-m", "fixture"]):
                result = self.git(*arguments)
                self.assertEqual(result.returncode, 0,
                                 f"fixture `git {arguments[0]}` failed: {result.stderr}")
            self.head = self.git("rev-parse", "HEAD").stdout.strip()
            self.assertRegex(self.head, r"^[0-9a-f]{40}$")
        return self.head

    def probed(self, packages):
        """A register whose anchor has been resolved with git, which is what `load` publishes."""
        data = register(packages, self.repo())
        data["revision_probe"] = resolve_assessed_revision(self.root, data["assessed_against"])
        return data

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
        data = self.probed(self.base())
        text = render(data)
        self.assertIn("| WP-01 | Package 1 | PARTIALLY IMPLEMENTED | 15 | 0 | 0 | 0 |", text)
        self.assertIn("## WP-18 — Package 18", text)
        self.assertIn("Physical qualification", text)
        self.assertEqual(text, render(self.probed(self.base())))

    def test_check_reports_stale_markdown(self):
        # The committed register carries the anchor only; `load` re-derives the probe. So the JSON
        # written here has no probe field and the comparison below is against the probed render.
        data = self.probed(self.base())
        (self.root / REPORT).parent.mkdir(parents=True, exist_ok=True)
        (self.root / REPORT).write_text(render(data), encoding="utf-8", newline="\n")
        register_path = self.root / "docs" / "design" / "engineering-services" / "wp-closure-register.json"
        register_path.write_text(json.dumps(register(self.base(), self.repo())),
                                 encoding="utf-8", newline="\n")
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


class AnchorProofTests(unittest.TestCase):
    """F-14: the published "Assessed against revision" line is a claim about the object database.

    Before this lane the anchor was checked only against `[0-9a-f]{40}`, so `wp-closure-register.md`
    could print "assessed against" a commit that never existed while the same module proved every
    evidence path on disk. These legs are the negative controls for that asymmetry.
    """

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "kept.txt").write_text("kept\n", encoding="utf-8")
        for arguments in (["init", "-q"], ["add", "-A"],
                          ["-c", "user.name=closure", "-c", "user.email=closure@invalid",
                           "commit", "-q", "-m", "anchor"]):
            result = subprocess.run(["git", "-C", str(self.root), *arguments],
                                    capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, f"fixture `git {arguments[0]}` failed: {result.stderr}")
        self.head = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"],
                                   capture_output=True, text=True).stdout.strip()

    def packages(self):
        # `load` validates the full 18-package / 323-activity inventory before it probes, so the
        # legs that go through `load` need a register that passes the inventory rules.
        return [package(index, [activity(number, package=index) for number in range(1, count + 1)])
                for index, count in enumerate(COUNTS, 1)]

    def test_a_shape_valid_but_fabricated_anchor_is_refused(self):
        # The exact value the fixtures used to ship: 40 hex characters that name nothing.
        with self.assertRaisesRegex(ValueError, "does not resolve to a commit"):
            resolve_assessed_revision(self.root, "a" * 40)

    def test_render_refuses_an_unprobed_register(self):
        with self.assertRaisesRegex(ValueError, "has not been resolved with git"):
            render(register([package(1, [activity(n) for n in range(1, 16)])], self.head))

    def test_render_refuses_a_probe_for_another_commit(self):
        data = register([package(1, [activity(n) for n in range(1, 16)])], self.head)
        data["revision_probe"] = {"resolved": "b" * 40, "committed_at": "unmeasured"}
        with self.assertRaisesRegex(ValueError, "has not been resolved with git"):
            render(data)

    def test_load_refuses_a_committed_register_whose_anchor_is_missing(self):
        path = self.root / REGISTER
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = register(self.packages())
        path.write_text(json.dumps(payload), encoding="utf-8", newline="\n")
        with self.assertRaisesRegex(ValueError, "does not resolve to a commit"):
            load(self.root)

    def test_load_refuses_every_anchor_that_names_no_commit(self):
        # `validate` accepts any 40-hex shape; the probe is what separates a commit from a typo.
        for forged in ("a" * 40, "0" * 40, "f" * 40, "deadbeef" * 5):
            path = self.root / REGISTER
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(register(self.packages(), forged)),
                            encoding="utf-8", newline="\n")
            with self.assertRaisesRegex(ValueError, "does not resolve to a commit"):
                load(self.root)

    def test_main_refuses_without_a_traceback_and_writes_nothing(self):
        # The refusal has to be legible on stdout and side-effect-free, in both modes: an evidence
        # tool that aborts with a traceback is read as "broken", not as "your claim is unproven".
        path = self.root / REGISTER
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(register(self.packages())), encoding="utf-8", newline="\n")
        with contextlib.redirect_stdout(io.StringIO()) as check_out:
            check = main(["--check", "--root", str(self.root)])
        with contextlib.redirect_stdout(io.StringIO()) as write_out:
            write = main(["--root", str(self.root)])
        self.assertEqual((check, write), (1, 1))
        for stream in (check_out.getvalue(), write_out.getvalue()):
            self.assertIn("REFUSED:", stream)
            self.assertIn("does not resolve to a commit", stream)
            self.assertNotIn("Traceback", stream)
        self.assertFalse((self.root / REPORT).exists())

    def test_the_committed_register_probes_against_the_real_checkout(self):
        # The positive control: the anchor `wp-closure-register.md` publishes resolves here, and the
        # checkout-dependent probe stays out of the committed JSON so the report is not machine-bound.
        committed = json.loads((REPO_ROOT / REGISTER).read_text(encoding="utf-8"))
        self.assertNotIn("revision_probe", committed)
        data = load(REPO_ROOT)
        self.assertEqual(data["revision_probe"]["resolved"], committed["assessed_against"])
        self.assertRegex(data["revision_probe"]["committed_at"], r"^\d{4}-\d{2}-\d{2}T\d")
        self.assertIn(f"`{committed['assessed_against']}`", render(data))

    def test_an_anchor_that_is_not_an_ancestor_of_the_tip_is_refused(self):
        subprocess.run(["git", "-C", str(self.root), "checkout", "-q", "--orphan", "side"],
                       capture_output=True, text=True, check=True)
        (self.root / "side.txt").write_text("side\n", encoding="utf-8")
        for arguments in (["add", "-A"],
                          ["-c", "user.name=closure", "-c", "user.email=closure@invalid",
                           "commit", "-q", "-m", "side"]):
            subprocess.run(["git", "-C", str(self.root), *arguments], capture_output=True,
                           text=True, check=True)
        tip = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"],
                             capture_output=True, text=True).stdout.strip()
        self.assertNotEqual(tip, self.head)
        with self.assertRaisesRegex(ValueError, "not an ancestor of the checked-out tip"):
            resolve_assessed_revision(self.root, self.head)

    def test_the_report_publishes_the_measured_anchor_line_without_tip_distance(self):
        # The anchor line is deterministic per checkout; the commit distance is not, so it must
        # stay out of the generated file or `--check` would fail on every merge.
        data = register([package(1, [activity(n) for n in range(1, 16)])], self.head)
        probe = resolve_assessed_revision(self.root, self.head)
        data["revision_probe"] = probe
        text = render(data)
        line = [row for row in text.splitlines() if row.startswith("- Assessed against revision:")][0]
        self.assertIn(f"`{self.head}`", line)
        self.assertIn("resolved against this checkout", line)
        self.assertRegex(line, r"commit date \d{4}-\d{2}-\d{2}T")
        self.assertNotIn("commits between", text)

    def test_the_real_probe_is_load_bearing_not_decorative(self):
        # Remove the proof from a register that otherwise renders, and the render must fail.
        data = register([package(1, [activity(n) for n in range(1, 16)])], self.head)
        data["revision_probe"] = resolve_assessed_revision(self.root, self.head)
        self.assertIn(self.head, render(data))
        del data["revision_probe"]
        with self.assertRaises(ValueError):
            render(data)


if __name__ == "__main__":
    unittest.main()
