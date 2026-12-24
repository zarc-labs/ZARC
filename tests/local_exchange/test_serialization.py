# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engineering.local_exchange.serialization import (
    CanonicalError, canonical_bytes, duplicate_key_rejector, load_json, sha256_object,
    write_json,
)


class DuplicateKeyRejectorTests(unittest.TestCase):
    """The shared duplicate-key hook every converted call site now uses (PRD-189)."""

    def test_distinct_keys_decode_unchanged(self):
        hook = duplicate_key_rejector("duplicate JSON key")
        self.assertEqual(hook([("a", 1), ("b", 2)]), {"a": 1, "b": 2})

    def test_empty_document_is_an_empty_object(self):
        self.assertEqual(duplicate_key_rejector("duplicate JSON key")([]), {})

    def test_repeated_key_is_refused_with_the_stated_message(self):
        hook = duplicate_key_rejector("duplicate JSON key")
        with self.assertRaises(ValueError) as caught:
            hook([("a", 1), ("a", 2)])
        self.assertEqual(str(caught.exception), "duplicate JSON key")

    def test_key_naming_message_receives_the_offending_key(self):
        hook = duplicate_key_rejector(lambda key: "duplicate JSON field: " + key)
        with self.assertRaises(ValueError) as caught:
            hook([("schema", 1), ("schema", 2)])
        self.assertEqual(str(caught.exception), "duplicate JSON field: schema")

    def test_repr_message_form_keeps_the_key_quoted(self):
        hook = duplicate_key_rejector(lambda key: f"duplicate JSON field {key!r}")
        with self.assertRaises(ValueError) as caught:
            hook([("a", 1), ("b", 2), ("b", 3)])
        self.assertEqual(str(caught.exception), "duplicate JSON field 'b'")

    def test_a_call_site_guard_keeps_its_own_refusal_route(self):
        seen = []

        def guard(condition, detail):
            seen.append((condition, detail))
            if not condition:
                raise KeyError(detail)

        hook = duplicate_key_rejector("duplicate context key", guard=guard)
        self.assertEqual(hook([("a", 1)]), {"a": 1})
        with self.assertRaises(KeyError):
            hook([("a", 1), ("a", 2)])
        self.assertEqual(seen, [(True, "duplicate context key"),
                               (True, "duplicate context key"),
                               (False, "duplicate context key")])

    def test_json_loads_silently_keeps_the_last_duplicate_without_the_hook(self):
        """The reason the hook exists: prove the default behaviour it guards against."""
        self.assertEqual(json.loads('{"schema": 1, "schema": 2}'), {"schema": 2})
        with self.assertRaises(ValueError):
            json.loads('{"schema": 1, "schema": 2}',
                       object_pairs_hook=duplicate_key_rejector("duplicate JSON key"))

    def test_converted_call_sites_still_refuse_through_the_shared_hook(self):
        from engineering.tooling.verification import source_quality
        from engineering.tooling.governance import technology_change_review
        with self.assertRaises(ValueError) as caught:
            json.loads('{"a": 1, "a": 2}', object_pairs_hook=source_quality.strict_object)
        self.assertEqual(str(caught.exception), "duplicate JSON field: a")
        with self.assertRaises(ValueError) as caught:
            json.loads('{"a": 1, "a": 2}',
                       object_pairs_hook=technology_change_review._unique_pairs)
        self.assertEqual(str(caught.exception), "duplicate JSON key")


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
