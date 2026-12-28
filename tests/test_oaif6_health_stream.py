# SPDX-License-Identifier: Apache-2.0
"""Synthetic declaration seam and explicit host clock; no native evidence.

The member identity a stream echoes is deliberately not authored here. `bundle.schema.json`
`$defs/member` requires `name`, `kind`, `type`, `unit`, `meaning` and `access`, and
`HealthStream.declaration()` reads `unit` and `meaning` fail-closed, so a fixture record that omits
them is the fixture's defect and not the module's. The record is therefore looked up from the
Edition 6 candidate bundle the repository vendors, read at test time by a parser that shares no code
with the module under test -- the same convention `tests/test_edition6_observation_identity.py` uses,
so the declared words cannot drift from the contract here either.
"""
import json
import pathlib
import unittest

from engineering.integration.oaif.edition6_health_stream import HealthStream

ROOT = pathlib.Path(__file__).resolve().parents[1]
GENESIS_RECORD = (ROOT / "src" / "engineering" / "integration" / "oaif" / "contract"
                  / "edition6" / "genesis-zonal.json")


def declared_member(name):
    """The vendored contract's own member record, independent of the module under test."""
    members = json.loads(GENESIS_RECORD.read_text(encoding="utf-8"))["contract"]["members"]
    for member in members:
        if member["name"] == name:
            return member
    raise AssertionError(f"the vendored candidate contract declares no member {name!r}")


#: The shipped zoneHealth flow is capacity 32 and lifetimeNs 1_000_000_000, which no bounded test
#: scenario can exhaust in three publishes or ten ticks. Only these two numbers are scaled down; every
#: other flow attribute keeps the contract's declared value, and both stay inside the ceilings
#: `HealthStream.__init__` enforces (capacity <= 256, lifetimeNs <= 60_000_000_000).
FLOW_OVERRIDE = {"capacity": 2, "lifetimeNs": 10}


class BundleFixture:
    bundle_digest = "sha256:" + "a"*64

    def member(self, name):
        if name != "zoneHealth":
            raise ValueError(f"unknown fixture member {name!r}")
        member = dict(declared_member("zoneHealth"))
        member["flow"] = {**member["flow"], **FLOW_OVERRIDE}
        return member

    def document(self):
        return {"service": [{"member": "zoneHealth", "provider": "central", "discovered": True,
                             "authorized": True, "revoked": False, "required": ["read", "resume"],
                             "supported": ["read", "resume"]}],
                "session": [{"member": "zoneHealth", "provider": "central", "consumer": "studio-observer",
                             "required": ["read", "resume"], "offered": ["read", "resume"], "resume": "replay"}]}

    def validate_member_value(self, member, value, *, purpose):
        if member != "zoneHealth" or purpose != "payload" or type(value.get("state")) is not int:
            raise ValueError("fixture value refused")


def sample(seq):
    return {"zone": 1, "state": 0, "sequence": seq, "sampleTime": seq}


def build():
    tick = [0]
    stream = HealthStream(BundleFixture(), "sha256:" + "a"*64, "central", "studio-observer", lease_ns=40, clock=lambda: tick[0])
    token = stream.open("studio-observer", ("read", "resume"))["session"]
    return stream, tick, token


class HealthStreamTests(unittest.TestCase):
    def test_copy_and_replay_after_unacknowledged_read(self):
        s, _, token = build()
        value = sample(1)
        s.publish("central", value)
        value["state"] = 2
        first = s.read_next("studio-observer", token)
        self.assertEqual(first["value"]["state"], 0)
        # The delivered record carries the contract's own words for this member, and says out loud
        # that they are a declaration rather than an observation of execution.
        declared = declared_member("zoneHealth")
        self.assertEqual((first["unit"], first["meaning"]), (declared["unit"], declared["meaning"]))
        self.assertEqual(first["declaration"]["unit"], declared["unit"])
        self.assertEqual(first["declaration"]["meaning"], declared["meaning"])
        self.assertEqual(first["declaration"]["basis"],
                         "ADMITTED_CANDIDATE_DECLARATION_NOT_AN_OBSERVATION")
        self.assertEqual(first["declaration"]["flow"], {**declared["flow"], **FLOW_OVERRIDE})
        first["value"]["state"] = 1
        self.assertEqual(s.disconnect("studio-observer", token), 0)
        s.resume("studio-observer", token, 0)
        self.assertEqual(s.read_next("studio-observer", token)["value"]["state"], 0)
        self.assertEqual(s.acknowledge("studio-observer", token, 1), 1)
        self.assertEqual(s.read_next("studio-observer", token)["kind"], "EMPTY")

    def test_capacity_gap_explicit_ack(self):
        s, _, token = build()
        for seq in range(1, 4):
            s.publish("central", sample(seq))
        gap = s.read_next("studio-observer", token)
        self.assertEqual((gap["first_missing"], gap["last_missing"]), (1, 1))
        with self.assertRaises(ValueError):
            s.acknowledge("studio-observer", token, 1)
        s.acknowledge("studio-observer", token, 1, gap=True)
        self.assertEqual(s.read_next("studio-observer", token)["sequence"], 2)

    def test_lifetime_gap_and_lease(self):
        s, tick, token = build()
        s.publish("central", sample(1))
        tick[0] = 10
        self.assertEqual(s.read_next("studio-observer", token)["expiry_drops"], 1)
        tick[0] = 40
        with self.assertRaisesRegex(ValueError, "lease"):
            s.acknowledge("studio-observer", token, 1, gap=True)

    def test_bad_provider_sequence_and_resume_refused(self):
        s, _, token = build()
        with self.assertRaises(ValueError):
            s.publish("other", sample(1))
        with self.assertRaises(ValueError):
            s.publish("central", sample(2))
        s.disconnect("studio-observer", token)
        with self.assertRaises(ValueError):
            s.resume("studio-observer", token, 1)

    def test_close_clears_storage_and_refuses_publish(self):
        s, _, token = build()
        s.publish("central", sample(1))
        s.close("studio-observer", token)
        self.assertEqual(s.status()["retained"], 0)
        with self.assertRaises(ValueError):
            s.publish("central", sample(2))


if __name__ == "__main__":
    unittest.main()
