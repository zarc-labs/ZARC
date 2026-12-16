# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.services.conformance_appeals import project_appeals

SCHEME = dict(schema="zarc.conformance-scheme/1", specification="a"*64,
              harness="b"*64, oracle="c"*64, case="d"*64,
              qualification_policy="e"*64)
FIXED = dict(SCHEME, oracle="f"*64)
S, F = sha256_object(SCHEME), sha256_object(FIXED)


def event(kind, actor, tick, observation, *, result=None, scheme=S, previous=None):
    return dict(schema="zarc.conformance-review/1", kind=kind, case="case-1",
                configuration="1"*64, scheme=scheme, actor=actor, tick=tick,
                previous=previous, result=result, observation=observation,
                rationale="fixture discrepancy")


def project(rows, head=None):
    return project_appeals(rows, expected_head=head or sha256_object(rows[-1]),
                           schemes={S: SCHEME, F: FIXED},
                           assessors=frozenset({"first", "second"}),
                           appellants=frozenset({"recipient"}))


class ConformanceAppealsTests(unittest.TestCase):
    def test_faulty_oracle_and_reassessment(self):
        original = event("OBSERVE", "first", 1, "2"*64, result="FAIL")
        appeal = event("APPEAL", "recipient", 2, sha256_object(original),
                       previous=sha256_object(original))
        self.assertEqual(project([original, appeal])["status"], "DISPUTED")
        corrected = event("REASSESS", "second", 3, "3"*64, result="PASS",
                          scheme=F, previous=sha256_object(appeal))
        report = project([original, appeal, corrected])
        self.assertEqual(report["status"], "CURRENT")
        self.assertEqual(report["current"]["result"], "PASS")
        self.assertEqual(report["history"][0]["result"], "FAIL")
        self.assertEqual(report["acceptance"], "NOT RUN")
        withdrawn = event("WITHDRAW", "second", 4, sha256_object(corrected),
                          scheme=F, previous=sha256_object(corrected))
        self.assertEqual(project([original, appeal, corrected, withdrawn])["status"], "WITHDRAWN")

    def test_reject_unreviewed_reassessment_and_tamper(self):
        original = event("OBSERVE", "first", 1, "2"*64, result="FAIL")
        appeal = event("APPEAL", "recipient", 2, sha256_object(original),
                       previous=sha256_object(original))
        corrected = event("REASSESS", "second", 3, "3"*64, result="PASS",
                          scheme=F, previous=sha256_object(appeal))
        for bad in (dict(corrected, actor="first"), dict(corrected, observation="2"*64),
                    dict(corrected, scheme="0"*64), dict(corrected, tick=0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                project([original, appeal, bad])
        with self.assertRaises(ValueError):
            project([original, dict(corrected, previous=sha256_object(original))])
        with self.assertRaises(ValueError):
            project([original], head=sha256_object(appeal))
        with self.assertRaises(ValueError):
            project([dict(original, result="PASS"), appeal])

if __name__ == "__main__":
    unittest.main()
