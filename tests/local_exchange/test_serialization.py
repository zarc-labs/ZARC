# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engineering.local_exchange.serialization import (
    CanonicalError, canonical_bytes, load_json, sha256_object, write_json,
)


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

    def test_unicode_is_encoded_as_utf8(self):
        value = {"label": "Größe — 温度"}
        self.assertEqual(canonical_bytes(value), '{"label":"Größe — 温度"}'.encode("utf-8"))

    def test_invalid_unicode_raises_canonical_error(self):
        for value in ({"label": "\ud800"}, {"\udfff": 1}):
            with self.subTest(value=repr(value)):
                with self.assertRaises(CanonicalError):
                    canonical_bytes(value)

    def test_failed_serialization_preserves_previous_output(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "record.json"
            write_json(path, {"label": "温度"})
            original = path.read_bytes()
            self.assertEqual(load_json(path), {"label": "温度"})
            with self.assertRaises(CanonicalError):
                write_json(path, {"label": "\ud800"})
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_failed_replace_preserves_previous_output_and_removes_temp(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "record.json"
            write_json(path, {"revision": 1})
            original = path.read_bytes()
            with patch("engineering.local_exchange.serialization.os.replace",
                       side_effect=OSError("replacement failed")):
                with self.assertRaisesRegex(OSError, "replacement failed"):
                    write_json(path, {"revision": 2})
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])


    def test_failed_sync_preserves_previous_output_and_removes_temp(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "record.json"
            write_json(path, {"revision": 1})
            original = path.read_bytes()
            with patch("engineering.local_exchange.serialization.os.fsync",
                       side_effect=OSError("sync failed")):
                with self.assertRaisesRegex(OSError, "sync failed"):
                    write_json(path, {"revision": 2})
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
