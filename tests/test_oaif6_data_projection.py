# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import unittest

from engineering.integration.oaif.edition6_data_projection import (
    exact_float32, source_stamp, compare_peer,
)


def encode(value):
    raw = json.dumps(value).encode("utf-8")
    return raw, hashlib.sha256(raw).hexdigest()


class Edition6DataProjectionTests(unittest.TestCase):
    def test_exact_speed(self):
        self.assertEqual(exact_float32(72), 72.0)
        self.assertEqual(exact_float32(12.5), 12.5)
        for value in (True, float("inf"), float("nan"), 1.1, 2**24+1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                exact_float32(value)

    def test_stamp_keeps_large_timestamp_exact(self):
        stamp = {"source": "hpc", "epoch": "run-1", "sequence": "1",
                 "timestamp_ns": "9223372036854775807", "clock": "guest"}
        self.assertEqual(source_stamp(stamp), stamp)
        for value in ("9223372036854775808", "01", 1, "-1"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                source_stamp({**stamp, "timestamp_ns": value})

    def test_match_and_mismatch_preserve_scope(self):
        projection = {"schema": "zarc.oaif6-data-projection/1", "target": "VSS", "edition": "4.0",
                      "selector": "Vehicle.Speed", "data": {"value": 72.0}, "acceptance": "NOT RUN",
                      "delivery": "NOT RUN"}
        peer = {"target": "VSS", "edition": "4.0", "selector": "Vehicle.Speed", "value": 72}
        self.assertEqual(compare_peer(*encode(projection), *encode(peer))["verdict"], "MATCH")
        result = compare_peer(*encode(projection), *encode({**peer, "value": 73}))
        self.assertEqual(result["verdict"], "MISMATCH")
        self.assertEqual(result["independent_peer"], "NOT_ESTABLISHED")
        with self.assertRaises(ValueError):
            compare_peer(*encode(projection), *encode({**peer, "edition": "5.0"}))

    def test_bool_peer_no_integer_alias(self):
        projection = {"schema": "zarc.oaif6-data-projection/1", "target": "uProtocol", "edition": "1.0",
                      "selector": "//example/1/1/8001", "data": {"value": True},
                      "acceptance": "NOT RUN", "delivery": "NOT RUN"}
        peer = {"target": "uProtocol", "edition": "1.0", "selector": "//example/1/1/8001", "value": True}
        self.assertEqual(compare_peer(*encode(projection), *encode(peer))["verdict"], "MATCH")
        with self.assertRaises(ValueError):
            compare_peer(*encode(projection), *encode({**peer, "value": 1}))


if __name__ == "__main__":
    unittest.main()
