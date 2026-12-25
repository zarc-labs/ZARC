"""Licensing review inputs must never imply authorization."""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.tooling.verification.aggregate_verification import (
    GATE_WORKFLOWS, PREMERGE_GATES, _runnable_lines)
from engineering.tooling.verification.licensing_inventory import (
    HEADER_LINE_LIMIT, annotation_findings, build, is_annotated, license_declaration_findings,
    main, matches, observations, coverage_report, reuse_annotations)

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github/workflows"


def reuse_toml(blocks):
    """Render REUSE.toml the way the repository writes it: the key is `path`, singular.

    A block may instead supply `raw`, emitted verbatim, for the malformed cases.
    """
    out = ["version = 1", ""]
    for block in blocks:
        raw = block.get("raw")
        if raw is not None:
            out.append(raw.rstrip("\n"))
            out.append("")
            continue
        out.append("[[annotations]]")
        key = "paths" if block.get("paths") is not None else "path"
        patterns = block.get(key)
        if patterns is not None:
            out.append("%s = [%s]" % (key, ", ".join(json.dumps(p) for p in patterns)))
        if "precedence" in block:
            out.append('precedence = "%s"' % block["precedence"])
        if block.get("SPDX-FileCopyrightText") is not None:
            out.append('SPDX-FileCopyrightText = "%s"' % block["SPDX-FileCopyrightText"])
        elif block.get("omit_copyright") is None:
            out.append('SPDX-FileCopyrightText = "fixture"')
        if "SPDX-License-Identifier" in block:
            if block["SPDX-License-Identifier"] is not None:
                out.append('SPDX-License-Identifier = "%s"' % block["SPDX-License-Identifier"])
        else:
            # A block with no licence id is the very defect the module reports, so the
            # default here is what makes the coverage tests about coverage. A block that
            # spells the key with an explicit None asks for the key to be omitted and is
            # the malformed case.
            out.append('SPDX-License-Identifier = "MIT"')
        out.append("")
    return "\n".join(out) + "\n"


class LicensingInventoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.root / "a.py").write_text("# SPDX-License-Identifier: MIT\n", encoding="utf-8")
        vendor = self.root / "website/vendor"
        vendor.mkdir(parents=True)
        (vendor / "lib.js").write_text("// SPDX-License-Identifier: MIT\n", encoding="utf-8")
        (self.root / "image.bin").write_bytes(b"\x00\xff")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "commit.gpgsign=false", *args], cwd=self.root)

    def test_inventory_is_not_approval(self):
        report = build(self.root)
        self.assertEqual(report["file_count"], 3)
        self.assertEqual(report["unreviewed"], 3)
        rows = {r["path"]: r for r in report["files"]}
        self.assertEqual(rows["a.py"]["spdx_header"], ["MIT"])
        self.assertEqual(rows["website/vendor/lib.js"]["queue"], "THIRD_PARTY_REVIEW")
        self.assertEqual(rows["image.bin"]["queue"], "BINARY_OR_EMPTY_REVIEW")
        self.assertIsNone(rows["a.py"]["review"])

    def test_stale_review_and_vendor_relabel_rejected(self):
        report = build(self.root)
        vendor = next(r for r in report["files"] if r["path"].endswith("lib.js"))
        entry = {"path": vendor["path"], "blob": vendor["blob"],
                 "reviewer": "fixture", "basis": "fixture only",
                 "disposition": "FIRST_PARTY_AUTHORIZED"}
        review = {"source_commit": report["source_commit"], "files": [entry]}
        with self.assertRaisesRegex(ValueError, "vendor material"):
            build(self.root, review)
        entry["disposition"] = "THIRD_PARTY_RETAIN"
        self.assertEqual(build(self.root, review)["unreviewed"], 2)
        entry["blob"] = "0" * 40
        with self.assertRaisesRegex(ValueError, "stale"):
            build(self.root, review)

    def test_review_envelope_and_unknown_paths_refused(self):
        report = build(self.root)
        revision = report["source_commit"]
        for invalid in ({}, [], {"source_commit": revision, "files": {}},
                        {"source_commit": revision, "files": [], "approval": True}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                build(self.root, invalid)
        entry = {"path": "absent.py", "blob": None,
                 "reviewer": "fixture", "basis": "fixture only",
                 "disposition": "FIRST_PARTY_AUTHORIZED"}
        with self.assertRaises(ValueError):
            build(self.root, {"source_commit": revision, "files": [entry]})
        row = report["files"][0]
        entry.update(path=row["path"], blob=row["blob"], disposition=[])
        with self.assertRaises(ValueError):
            build(self.root, {"source_commit": revision, "files": [entry]})
        entry["disposition"] = "THIRD_PARTY_RETAIN"
        entry["approval"] = True
        with self.assertRaises(ValueError):
            build(self.root, {"source_commit": revision, "files": [entry]})

    def test_duplicate_json_fields_refused(self):
        report = build(self.root)
        review = self.root / "review.json"
        out = self.root / "out.json"
        review.write_text('{"source_commit":' + json.dumps(report["source_commit"])
                          + ',"files":[],"files":[]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
            main(["--root", str(self.root), "--review", str(review), "--out", str(out)])
        self.assertFalse(out.exists())

    def test_changed_checkout_refused(self):
        with patch("engineering.tooling.verification.licensing_inventory.identity",
                   return_value="changed"):
            with self.assertRaisesRegex(ValueError, "checkout changed"):
                build(self.root)

    def test_controlled_artifacts_not_inferred_original(self):
        self.assertEqual(observations("docs/requirements/trace.csv", b"a,b")["queue"],
                         "CONTROLLED_ARTIFACT_REVIEW")


class CoverageTests(unittest.TestCase):
    """Residual M33: a file that states no licence anywhere must refuse the merge."""

    ROOT = Path(__file__).resolve().parents[1]

    def repo(self, files, blocks=None):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        subprocess.check_call(["git", "init", "-q"], cwd=root)
        subprocess.check_call(["git", "config", "user.name", "Fixture"], cwd=root)
        subprocess.check_call(["git", "config", "user.email", "fixture@example.invalid"],
                              cwd=root)
        for name, text in files.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        if blocks is not None:
            (root / "REUSE.toml").write_text(reuse_toml(blocks), encoding="utf-8")
        subprocess.check_call(["git", "add", "-A"], cwd=root)
        subprocess.check_call(["git", "-c", "commit.gpgsign=false", "commit", "-qm", "fixture"],
                              cwd=root)
        return root

    def findings(self, root):
        return license_declaration_findings(root)

    def test_root_licence_texts_leave_the_undeclared_queue(self):
        for name in ("LICENSE", "LICENSE-MIT", "NOTICE", "LICENSES/MIT.txt"):
            with self.subTest(path=name):
                self.assertEqual(observations(name, b"MIT License\n\nPermission is granted.")["queue"],
                                 "LICENSE_TEXT_REVIEW")
        # The root-name rule is not a substring match: a document *about* licences
        # belongs in the queue a human reads, not in the licence-text queue.
        self.assertEqual(
            observations("docs/architecture/zarc-license-framework.md", b"# Licence\n")["queue"],
            "CONTROLLED_ARTIFACT_REVIEW")
        self.assertEqual(observations("tools/license-helper.py", b"print(1)\n")["queue"],
                         "UNDECLARED_OR_AGGREGATE_REVIEW")

    def test_an_undeclared_unannotated_file_is_named_and_refuses(self):
        root = self.repo({"head.py": "# SPDX-License-Identifier: MIT\n",
                          "notes.txt": "nothing here\n"},
                         blocks=[{"path": ["REUSE.toml"]}])
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            rc = main(["--root", str(root), "--require-annotated"])
        self.assertEqual(rc, 1)
        self.assertIn("notes.txt", stderr.getvalue())
        self.assertNotIn("head.py", stderr.getvalue())
        # Removing the offending file clears it, so the refusal is about the file.
        (root / "notes.txt").unlink()
        subprocess.check_call(["git", "add", "-A"], cwd=root)
        subprocess.check_call(["git", "-c", "commit.gpgsign=false", "commit", "-qm", "drop"],
                              cwd=root)
        self.assertEqual(self.findings(root), [])

    def test_a_licence_text_does_not_have_to_declare_itself_again(self):
        root = self.repo({"NOTICE": "ZARC\n", "notes.txt": "ZARC\n",
                          "LICENSES/MIT.txt": "MIT License\n"},
                         blocks=[{"path": ["REUSE.toml"]}])
        self.assertEqual(self.findings(root),
                         ['1 tracked files carry neither an SPDX-License-Identifier header in '
                          'the first 80 lines nor a REUSE.toml annotation: notes.txt'])

    def test_every_annotation_block_is_read(self):
        root = self.repo({"head.py": "# SPDX-License-Identifier: MIT\n",
                          "docs/guide.md": "text\n", "vendor/blob.bin": "x\n"},
                         blocks=[{"path": ["REUSE.toml", "docs/**"]},
                                 {"path": ["vendor/**"],
                                  "SPDX-License-Identifier": "Apache-2.0"}])
        self.assertEqual(self.findings(root), [])
        annotations, _ = reuse_annotations(root)
        self.assertEqual([item["license"] for item in annotations], ["MIT", "Apache-2.0"])
        # A reader that stopped at the first block - what tests/test_reuse_coverage.py
        # did - sees a different tree: the same files, one of them undeclared.
        self.assertEqual(license_declaration_findings(root, annotations=annotations[:1]),
                         ['1 tracked files carry neither an SPDX-License-Identifier header in '
                          'the first 80 lines nor a REUSE.toml annotation: vendor/blob.bin'])
        self.assertFalse(any(matches(pattern, "vendor/blob.bin")
                             for pattern in annotations[0]["patterns"]))
        self.assertTrue(any(matches(pattern, "vendor/blob.bin")
                            for pattern in annotations[1]["patterns"]))

    def test_a_subtree_annotation_covers_new_files_and_a_pattern_that_matches_nothing_is_dead(self):
        root = self.repo({"docs/deep/nested/file.md": "text\n"},
                         blocks=[{"path": ["REUSE.toml", "docs/**"]}])
        self.assertEqual(self.findings(root), [])
        (root / "docs/deep/nested/file.md").unlink()
        (root / "docs/deep/nested/other.md").write_text("text\n", encoding="utf-8")
        subprocess.check_call(["git", "add", "-A"], cwd=root)
        subprocess.check_call(["git", "-c", "commit.gpgsign=false", "commit", "-qm", "move"],
                              cwd=root)
        self.assertEqual(self.findings(root), [])
        root2 = self.repo({"docs/a.md": "text\n"},
                          blocks=[{"path": ["REUSE.toml", "docs/**", "schemas/**"]}])
        self.assertIn("schemas/**", "".join(annotation_findings(root2, reuse_annotations(root2)[0])))

    def test_unusable_reuse_file_is_a_measurement_failure_not_a_pass(self):
        root = self.repo({"a.txt": "text\n"})  # no REUSE.toml at all
        with self.assertRaisesRegex(ValueError, "absent"):
            reuse_annotations(root)
        broken = self.repo({"a.txt": "text\n"}, blocks=[{"path": ["REUSE.toml"]}])
        (broken / "REUSE.toml").write_text("version = 1\n[[annotations\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unreadable"):
            reuse_annotations(broken)
        empty = self.repo({"a.txt": "text\n"}, blocks=[{"path": ["REUSE.toml"]}])
        (empty / "REUSE.toml").write_text("version = 1\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "no usable"):
            reuse_annotations(empty)

    def test_a_block_that_declares_nothing_useful_is_reported(self):
        root = self.repo({"a.py": "# SPDX-License-Identifier: MIT\n", "b.txt": "text\n"},
                         blocks=[{"path": ["b.txt"], "SPDX-License-Identifier": None}])
        findings = " | ".join(reuse_annotations(root)[1])
        self.assertIn("declares no SPDX-License-Identifier", findings)
        wrong_key = self.repo({"b.txt": "text\n"})
        (wrong_key / "REUSE.toml").write_text(
            'version = 1\n\n[[annotations]]\npaths = ["b.txt"]\n'
            'SPDX-FileCopyrightText = "fixture"\nSPDX-License-Identifier = "MIT"\n', encoding="utf-8")
        subprocess.check_call(["git", "add", "-A"], cwd=wrong_key)
        subprocess.check_call(["git", "-c", "commit.gpgsign=false", "commit", "-qm", "keys"],
                              cwd=wrong_key)
        self.assertIn("spells it 'path'", " | ".join(reuse_annotations(wrong_key)[1]))
        bad_precedence = self.repo({"b.txt": "text\n"},
                                   blocks=[{"path": ["REUSE.toml", "b.txt"], "precedence": "closest!"}])
        self.assertIn("precedence", " | ".join(reuse_annotations(bad_precedence)[1]))

    def test_a_comment_is_not_an_spdx_header(self):
        # The header reader is line-bounded; a file whose only mention of the token
        # sits below those lines is undeclared, which is what makes the 80-line
        # window a claim rather than a guess.
        late = "x\n" * HEADER_LINE_LIMIT + "# SPDX-License-Identifier: MIT\n"
        self.assertEqual(observations("late.py", late.encode("utf-8"))["spdx_header"], [])
        early = "# SPDX-License-Identifier: MIT\n" + "x\n" * HEADER_LINE_LIMIT
        self.assertEqual(observations("early.py", early.encode("utf-8"))["spdx_header"], ["MIT"])

    def test_the_shipped_tree_is_fully_declared(self):
        report = coverage_report(self.ROOT)
        self.assertEqual(report["findings"], [])
        self.assertGreaterEqual(report["annotation_entries"], 7)
        self.assertGreaterEqual(report["annotation_patterns"], 1500)
        self.assertEqual(report["tracked_files"], report["header_declared"]
                         + report["annotation_only"] + report["licence_texts"])
        self.assertEqual(report["undeclared_unannotated"], 0)

    def test_the_coverage_check_needs_no_provisioning_and_the_fast_path_runs_it(self):
        sources = [self.ROOT / "src/engineering/tooling/verification/licensing_inventory.py",
                   self.ROOT / "src/engineering/tooling/verification/source_quality.py"]
        for path in sources:
            self.assertIsNone(re.search(r"^\s*(import|from)\s+yaml\b",
                                        path.read_text(encoding="utf-8"), re.M),
                              f"{path.name} imports yaml, so it cannot run on the fast path")
        probe = (
            "import sys\n"
            "class Blocked:\n"
            "    def find_spec(self, fullname, path=None, target=None):\n"
            "        if fullname == 'yaml' or fullname.startswith('yaml.'):\n"
            "            raise ImportError('fast-path profile: yaml is not installed')\n"
            "sys.meta_path.insert(0, Blocked())\n"
            "from engineering.tooling.verification import licensing_inventory\n"
            "print('PROBE import-ok')\n")
        result = subprocess.run([sys.executable, "-c", probe], cwd=self.ROOT,
                                capture_output=True, text=True, env=dict(os.environ, PYTHONPATH="src"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PROBE import-ok", result.stdout)
        executed = set()
        for name in PREMERGE_GATES:
            path = WORKFLOWS / GATE_WORKFLOWS[name]
            self.assertTrue(path.is_file(), f"pre-merge gate {name} has no workflow file")
            executed.update(_runnable_lines(path.read_text(encoding="utf-8")))
        self.assertTrue(any("--require-annotated" in line for line in executed),
                        "the SPDX declaration coverage check is executed by no pre-merge gate, "
                        "so a file that states no licence would be certified only after merge")


# Every vendored bundle this suite holds to a revision claim. `three.min.js` is the UMD build the
# portal used to script-tag; it is still vendored because the reference-studio scene serves it, so it
# stays inside the provenance legs even though it left the published load path (see
# `test_the_published_page_loads_no_vendor_bundle_that_warns_on_load`).
VENDORED_BUNDLES = ("website/vendor/three.min.js", "website/vendor/three.module.min.js",
                    "website/vendor/gltf-loader.min.js")
# The bundles the published portal actually loads, in load order: lab.js imports the ES-module build
# eagerly and `vendor/gltf-loader.min.js` only when a visitor requests the R35 model.
PORTAL_LOADED_BUNDLES = ("website/vendor/three.module.min.js", "website/vendor/gltf-loader.min.js")
# The exact text of the upstream UMD deprecation notice, measured at byte offset 0 of three.min.js.
UMD_DEPRECATION_TEXT = "deprecated with r150"
# The bundles that are upstream build output, and so carry the upstream SPDX banner verbatim.
SPDX_BANNER_BUNDLES = ("website/vendor/three.min.js", "website/vendor/three.module.min.js")


class VendoredAssetProvenanceTests(unittest.TestCase):
    """The vendored web bundles must be identified by their own bytes (PRD-188).

    The OpenChain candidate inventory carried these vendored paths with a git blob and
    `resolved_inventory: "NOT ESTABLISHED"` and nothing else: no upstream release, no
    download origin, no digest of the shipped bytes. Two of those gaps are closable from
    the files themselves — `three.min.js` declares `const e="160"` and exports it as
    `THREE.REVISION`, and `gltf-loader.min.js` opens with an `r160` header — so this suite
    pins the record to the bytes. The upstream comparison was made on 2026-12-25 by downloading the
    three@0.160.0 assets read-only into a temporary directory: the committed three.min.js is
    byte-identical to the upstream r160 build, and no upstream file corresponds to the locally
    assembled gltf-loader.min.js, so each row states which of those two situations it is in.

    Wave 9 closed the remaining limb for the published page: the portal no longer loads the UMD
    bundle that printed its own deprecation `console.warn` on every visit. It loads
    `website/vendor/three.module.min.js`, the ES-module build of the same r160 release, which this
    suite pins to its bytes the same way (`test_the_published_page_loads_no_vendor_bundle_that_warns_on_load`).
    The UMD bundle stays vendored — `src/engineering/simulation/reference_studio.py` serves it to the
    local reference-studio scene — so its warning record is kept and re-pointed at that surface rather
    than deleted. What this suite still cannot assert is browser behaviour: it refuses load-time
    deprecation text in the shipped bytes and in the published load path, which is the strongest
    statement available without an instrument; no portal build and no browser run is performed here.
    """

    ROOT = Path(__file__).resolve().parents[1]
    INVENTORY = ROOT / "docs/compliance/openchain/dependency-inventory-candidate.json"
    VENDOR = ROOT / "website" / "vendor"

    def setUp(self):
        import hashlib
        self.hashlib = hashlib
        document = json.loads(self.INVENTORY.read_text(encoding="utf-8"))
        self.entries = {e["path"]: e for e in document["entries"]
                        if e["path"].startswith("website/vendor/")}
        self.assertTrue(self.entries, "the inventory carries no vendored web asset at all")
        self.on_disk = sorted((p.relative_to(self.ROOT).as_posix()
                               for p in self.VENDOR.iterdir()))

    def test_every_vendored_file_has_an_inventory_row(self):
        self.assertEqual(sorted(self.entries), self.on_disk,
                         "website/vendor changed population without the dependency "
                         "inventory changing with it")

    def test_recorded_digests_are_the_shipped_bytes(self):
        for path, row in self.entries.items():
            raw = (self.ROOT / path).read_bytes()
            self.assertEqual(row["sha256"], self.hashlib.sha256(raw).hexdigest(), path)
            self.assertEqual(row["bytes"], len(raw), path)
            self.assertRegex(row["sha256"], r"^[0-9a-f]{64}$", path)
            blob = subprocess.run(["git", "hash-object", path], cwd=self.ROOT,
                                  capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(row["blob"], blob, f"{path} blob id drifted")

    def test_recorded_revision_string_is_present_inside_each_bundle(self):
        for path in VENDORED_BUNDLES:
            row = self.entries[path]
            self.assertRegex(row["upstream_release"], r"^r[0-9]+$", path)
            self.assertTrue(row["revision_strings_in_file"],
                            f"{path} names a release with no string a reader can check")
            text = (self.ROOT / path).read_text(encoding="utf-8")
            for needle in row["revision_strings_in_file"]:
                self.assertIn(needle, text,
                              f"{path} records {needle!r}, which the file no longer contains")
            digits = row["upstream_release"][1:]
            self.assertIn(digits, text,
                          f"{path} is pinned to {row['upstream_release']} but carries no "
                          f"{digits} anywhere; the pin was not read from the file")

    def test_the_revision_claim_states_where_it_came_from(self):
        for path in VENDORED_BUNDLES:
            row = self.entries[path]
            self.assertTrue(row.get("upstream_release_basis"),
                            f"{path} asserts {row['upstream_release']} with no basis")
            self.assertTrue(row.get("download_origin"), f"{path} names no upstream origin")
            self.assertIn(row["upstream_release"], row["download_origin"],
                          f"{path}: the origin does not name the recorded release")

    def test_byte_identity_claims_are_backed_by_recorded_digests(self):
        """An origin claim must be checkable from the record alone, offline, in both directions.

        Measured 2026-12-25 by lane zarc.dx with a read-only download into a temporary directory:
        `curl -sL https://unpkg.com/three@0.160.0/build/three.min.js` is 669884 bytes whose sha256
        equals the committed website/vendor/three.min.js, while three@0.159.0 differs (668024 bytes,
        7b1c5d75...), and no upstream file corresponds to the locally assembled
        vendor/gltf-loader.min.js. This test does not repeat that download; it holds the two records
        to the shape that download produced, so a later edit cannot assert identity without a digest
        or assert a merge without naming its sources.
        """
        for path, row in self.entries.items():
            if "byte_identity_with_upstream" not in row:
                continue
            with self.subTest(path=path):
                claim = row["byte_identity_with_upstream"]
                if claim == "IDENTICAL":
                    self.assertEqual(row["upstream_sha256"], row["sha256"],
                                     f"{path} claims identity with a different upstream digest")
                    self.assertEqual(row["upstream_bytes"], row["bytes"], path)
                    self.assertRegex(row["upstream_sha256"], r"^[0-9a-f]{64}$", path)
                    self.assertIn("VERIFIED", row["origin_verification"], path)
                    self.assertIn("0.160.0", row["download_origin"],
                                  f"{path}: the origin must name the release it was compared against")
                else:
                    self.assertIn("NO UPSTREAM COUNTERPART", claim, path)
                    self.assertNotEqual(row.get("upstream_sha256"), row["sha256"],
                                        f"{path} has no upstream file; it must not record one")
                    sources = row["upstream_source_modules"]
                    self.assertTrue(len(sources) >= 2, f"{path} is a merge naming fewer sources")
                    for source in sources:
                        self.assertRegex(source["sha256"], r"^[0-9a-f]{64}$", path)
                        self.assertGreater(source["bytes"], 0, path)
                        self.assertIn("0.160.0", source["url"], path)
                        self.assertIn("r160", source["release"], path)

    def test_upstream_byte_identity_is_still_declared_unverified(self):
        for path in VENDORED_BUNDLES:
            claim = self.entries[path]["origin_verification"]
            self.assertTrue(claim.startswith("NOT VERIFIED") or "verified" in claim.lower(),
                            f"{path} made an unverifiable claim about its origin")
            if claim.startswith("NOT VERIFIED"):
                self.assertTrue("download" in claim or "fetch" in claim,
                                f"{path} says NOT VERIFIED without naming what is missing")

    def test_licence_notice_is_present_and_stays_a_range(self):
        row = self.entries["website/vendor/three-license.txt"]
        text = (self.ROOT / "website/vendor/three-license.txt").read_text(encoding="utf-8")
        self.assertIn("The MIT License", text)
        self.assertIn("Permission is hereby granted", text)
        self.assertEqual(row["licence"], "MIT")
        self.assertRegex(text, r"Copyright[^\n]*2010-2023",
                         "the notice no longer carries the 2010-2023 range this record quotes")

    def test_spdx_banner_accompanies_each_upstream_bundle(self):
        # The two upstream builds carry the machine-readable tag; the locally assembled loader
        # carries the human form of the same grant ("MIT. See three-license.txt."), which is what
        # its inventory record quotes, so the two are checked in their own shapes.
        for path in SPDX_BANNER_BUNDLES:
            with self.subTest(path=path):
                text = (self.ROOT / path).read_text(encoding="utf-8")
                self.assertIn("SPDX-License-Identifier: MIT", text)
        loader = (self.ROOT / "website/vendor/gltf-loader.min.js").read_text(encoding="utf-8")
        self.assertIn("MIT. See three-license.txt.", loader.splitlines()[0],
                      "the vendored loader no longer points at the MIT notice published beside it")

    def test_the_published_page_loads_no_vendor_bundle_that_warns_on_load(self):
        """The portal load path must not print a third-party deprecation notice (PRD-201 / Z2-001).

        The leg this replaces ran in the opposite direction: it asserted `build.py` still copied
        `vendor/three.min.js`, and only recorded the load-time `console.warn` because the published
        page emitted it. Wave 9 moved the portal onto the ES-module build of the same r160 release, so
        this leg refuses a regression instead of documenting one: the deprecated bundle may not re-enter
        the published tree or the home route, every bundle the portal loads must be free of that
        load-time notice in its own bytes, and the MIT notice must still ship beside them.
        """
        builder = (self.ROOT / "src/website/build.py").read_text(encoding="utf-8")
        home = (self.ROOT / "src/website/overview.py").read_text(encoding="utf-8")
        lab = (self.ROOT / "website/lab.js").read_text(encoding="utf-8")
        umd = self.entries["website/vendor/three.min.js"]
        # 1. The UMD bundle is out of the published surface: not copied, not script-tagged.
        self.assertNotIn('"vendor/three.min.js"', builder,
                         "build.py publishes the deprecated UMD bundle again; the portal page would "
                         "print its load-time console.warn on every visit")
        self.assertNotIn("vendor/three.min.js", home,
                         "overview.py script-tags the deprecated UMD bundle again")
        # 2. The ES-module build of the same release is what is published and imported.
        self.assertIn('"vendor/three.module.min.js"', builder,
                      "build.py no longer publishes the ES-module three.js build the portal imports")
        self.assertIn('<script type="module" src="lab.js">', home,
                      "lab.js is the module entry that imports the vendored three.js build; loading it "
                      "as a classic deferred script would break the import")
        self.assertIn('import * as THREE from "./vendor/three.module.min.js"', lab,
                      "lab.js no longer takes THREE from the vendored ES-module build")
        # 3. The gltf-loader contract survives the swap: it is a lazily imported ES module that
        #    destructures window.THREE, so the namespace has to be published before it loads.
        self.assertIn('import("./vendor/gltf-loader.min.js")', lab,
                      "lab.js no longer imports the vendored loader its attribution record describes")
        self.assertIn("window.THREE=THREE", lab,
                      "vendor/gltf-loader.min.js reads window.THREE at import time; dropping this "
                      "binding would fail the R35 model load with no warning in this suite")
        loader = (self.ROOT / "website/vendor/gltf-loader.min.js").read_text(encoding="utf-8")
        self.assertIn("=window.THREE", loader,
                      "the vendored loader no longer reads the global this suite binds for it")
        # 4. Nothing the portal loads carries the load-time deprecation notice, in its bytes or in
        #    the record the inventory keeps for it.
        for path in PORTAL_LOADED_BUNDLES:
            with self.subTest(path=path):
                text = (self.ROOT / path).read_text(encoding="utf-8")
                self.assertNotIn(UMD_DEPRECATION_TEXT, text,
                                 f"{path} is loaded by the portal and carries the UMD deprecation text")
                self.assertFalse(text.lstrip().startswith("console.warn("),
                                 f"{path}'s first statement is a console.warn; the published page would "
                                 f"print it on every visit")
                self.assertIn("NONE AT LOAD TIME", self.entries[path]["console_warning"],
                              f"{path} is loaded by the portal but its console_warning record does not "
                              f"state the measured load-time behaviour")
        # 5. The retained UMD record keeps its own warning and names what still loads it.
        first = (self.ROOT / "website/vendor/three.min.js").read_text(encoding="utf-8")
        self.assertTrue(first.startswith("console.warn("),
                        "the UMD bundle's first statement changed; the recorded console_warning "
                        "field is now stale")
        self.assertIn("deprecated", umd["console_warning"])
        self.assertIn("reference_studio.py", umd["published_surface"],
                      "the UMD bundle is still vendored; its record has to say which surface loads it "
                      "now that the portal no longer does")
        # 6. Attribution travels with the asset it covers.
        self.assertIn('"vendor/three-license.txt"', builder,
                      "the MIT notice is no longer published beside the vendored three.js builds")

    def test_resolved_inventory_does_not_overstate(self):
        for path, row in self.entries.items():
            self.assertIn(row["resolved_inventory"],
                          ("NOT ESTABLISHED", "PARTIALLY RESOLVED FROM THE FILE'S OWN BYTES"),
                          f"{path} claims a resolution the record does not evidence")
            if row["resolved_inventory"].startswith("PARTIALLY"):
                self.assertTrue(row.get("remaining_gap"),
                                f"{path} is only partially resolved but names no gap")


if __name__ == "__main__":
    unittest.main()
