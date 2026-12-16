# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import unittest

from engineering.simulation.vss_release_pair import assess_release_pair


def fixture(version, datatype="boolean"):
    node = {"type": "actuator", "datatype": datatype}
    for key in reversed("Vehicle.Body.Lights.Beam.Low.IsOn".split(".")):
        node = {key: node}
    node["fixture_version"] = version
    return json.dumps(node).encode()


def assess(old, new, versions=("4.2", "5.0")):
    return assess_release_pair(old, new, versions=versions,
                               previous_sha256=hashlib.sha256(old).hexdigest(),
                               candidate_sha256=hashlib.sha256(new).hexdigest())


class ReleasePairTests(unittest.TestCase):
    def test_candidate(self):
        report = assess(fixture("4.2"), fixture("5.0"))
        self.assertTrue(report["compatible"])
        self.assertEqual(report["profile_approval"], "NOT RUN")
        self.assertEqual(report["artifact_provenance"], "NOT VERIFIED")

    def test_rejections(self):
        old = fixture("4.2")
        for new in (old, fixture("5.0", "uint8"), b"{}", b'{"a":1,"a":2}'):
            with self.subTest(new=new), self.assertRaises(ValueError):
                assess(old, new)
        with self.assertRaises(ValueError):
            assess(old, fixture("5.0"), ("4.1", "5.0"))
        with self.assertRaises(ValueError):
            assess_release_pair(old, fixture("5.0"), versions=("4.2", "5.0"),
                                previous_sha256="0"*64, candidate_sha256="0"*64)


class ReleaseAssetCaptureTests(unittest.TestCase):
    def metadata(self, version, raw):
        from simulation.providers.verify_vss_release_pair import RELEASES, REPOSITORY
        name, commit = RELEASES[version]
        tag = "v" + version
        return {"tag_name": tag, "html_url": REPOSITORY + "/releases/tag/" + tag,
                "draft": False, "prerelease": False,
                "assets": [{"name": name, "id": 123, "state": "uploaded", "size": len(raw),
                            "digest": None, "browser_download_url":
                                REPOSITORY + "/releases/download/" + tag + "/" + name}]}, commit

    def test_release_metadata_and_capture(self):
        from simulation.providers.verify_vss_release_pair import evaluate
        old, new = fixture("4.2"), fixture("5.0")
        om, oc = self.metadata("4.2", old)
        nm, nc = self.metadata("5.0", new)
        nm["assets"][0]["digest"] = "sha256:" + hashlib.sha256(new).hexdigest()
        report = evaluate(old, new, om, nm, oc, nc)
        self.assertTrue(report["compatible"])
        self.assertEqual(report["release_assets"][0]["digest_basis"], "CAPTURED_BYTES_ONLY")
        self.assertEqual(report["release_assets"][1]["digest_basis"], "RELEASE_METADATA_MATCH")
        self.assertEqual(report["independent_provenance"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_refuse_wrong_commit_asset_size_digest_or_ambiguous_metadata(self):
        from copy import deepcopy
        from simulation.providers.verify_vss_release_pair import capture
        raw = fixture("4.2")
        meta, commit = self.metadata("4.2", raw)
        with self.assertRaises(ValueError):
            capture("4.2", raw, meta, "0"*40)
        for key, value in (("size", 0), ("digest", "sha256:" + "0"*64),
                           ("browser_download_url", "https://example.invalid"),
                           ("state", "new"), ("id", True)):
            changed = deepcopy(meta)
            changed["assets"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                capture("4.2", raw, changed, commit)
        meta["assets"].append(meta["assets"][0].copy())
        with self.assertRaises(ValueError):
            capture("4.2", raw, meta, commit)

if __name__ == "__main__":
    unittest.main()
