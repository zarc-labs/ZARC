# SPDX-License-Identifier: MIT
import unittest

from engineering.local_exchange.serialization import canonical_bytes, sha256_object


class CanonicalTests(unittest.TestCase):
    def test_sorted_keys_and_compact_separators(self):
        self.assertEqual(
            canonical_bytes({"b": 1, "a": [1, 2]}),
            b'{"a":[1,2],"b":1}',
        )

    def test_digest_is_stable_across_key_order(self):
        self.assertEqual(sha256_object({"a": 1, "b": 2}), sha256_object({"b": 2, "a": 1}))

    def test_non_finite_numbers_are_refused(self):
        with self.assertRaises(ValueError):
            canonical_bytes({"value": float("nan")})


if __name__ == "__main__":
    unittest.main()
