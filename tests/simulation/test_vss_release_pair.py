# SPDX-License-Identifier: MIT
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
