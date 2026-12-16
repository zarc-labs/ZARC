# SPDX-License-Identifier: Apache-2.0
import csv
import hashlib
import io
import unittest

from engineering.tooling.requirements.requirement_volatility import (
    CLAUSE_FIELDS, REQUIREMENT_FIELDS, compare, snapshot,
)


def register(fields, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(fields)
    writer.writerows(rows)
    return stream.getvalue().encode()


def parent(identifier, **updates):
    values = dict.fromkeys(REQUIREMENT_FIELDS, "unchanged")
    values.update(ID=identifier, **updates)
    return [values[key] for key in REQUIREMENT_FIELDS]


def clause(identifier, owner, text="criterion"):
    return [identifier, owner, "D", text, "test"]


def capture(revision, parents, clauses):
    req = register(REQUIREMENT_FIELDS, parents)
    sub = register(CLAUSE_FIELDS, clauses)
    return snapshot(revision, req, sub, hashlib.sha256(req).hexdigest(), hashlib.sha256(sub).hexdigest())


class RequirementVolatilityTests(unittest.TestCase):
    a, b, c, d = (f"ZARC-VER-{n:03}" for n in range(1, 5))

    def baseline(self):
        return capture("a" * 40, [parent(self.a), parent(self.b), parent(self.c)],
                       [clause(self.a + ".1", self.a)])

    def test_controlled_and_administrative_changes(self):
        current = capture("b" * 40, [parent(self.a, Requirement="changed", Evidence="new"),
                                     parent(self.b, Status="changed"), parent(self.d)],
                          [clause(self.a + ".1", self.a, "revised")])
        result = compare(self.baseline(), current)
        rows = result["requirements"]
        self.assertEqual(rows["added"], [self.d])
        self.assertEqual(rows["removed"], [self.c])
        self.assertEqual(rows["modified"], [{"id": self.a, "changed_fields": ["Evidence", "Requirement"]}])
        self.assertEqual(rows["administrative_only"], [{"id": self.b, "changed_fields": ["Status"]}])
        self.assertEqual(rows["controlled_change_count"], 3)
        self.assertEqual(result["clauses"]["controlled_change_count"], 1)
        self.assertFalse(result["approval_verified"])

    def test_order_does_not_change_content(self):
        current = capture("b" * 40, [parent(self.c), parent(self.b), parent(self.a)],
                          [clause(self.a + ".1", self.a)])
        result = compare(self.baseline(), current)
        self.assertEqual(result["requirements"]["unchanged"], 3)
        self.assertEqual(result["requirements"]["controlled_change_count"], 0)

    def test_duplicate_parent(self):
        with self.assertRaises(ValueError):
            capture("b" * 40, [parent(self.a), parent(self.a)], [clause(self.a + ".1", self.a)])

    def test_orphan_clause(self):
        with self.assertRaises(ValueError):
            capture("b" * 40, [parent(self.a)], [clause(self.b + ".1", self.b)])

    def test_invalid_digest(self):
        with self.assertRaises(ValueError):
            snapshot("a" * 40, b"wrong", b"wrong", "0" * 64, "0" * 64)

    def test_same_revision_rejected(self):
        with self.assertRaises(ValueError):
            compare(self.baseline(), self.baseline())

    def test_invalid_header_and_blank_values(self):
        req = register(("ID",), [[self.a]])
        with self.assertRaises(ValueError):
            snapshot("a" * 40, req, b"", hashlib.sha256(req).hexdigest(), hashlib.sha256(b"").hexdigest())
        with self.assertRaises(ValueError):
            capture("b" * 40, [parent(self.a, Acceptance=" ")], [clause(self.a + ".1", self.a)])


    def test_register_specific_identities_and_padding(self):
        cases = [
            ([parent(self.a + ".1")], [clause(self.a + ".2", self.a + ".1")]),
            ([parent(self.a)], [clause(self.a, self.a)]),
            ([parent(self.a)], [clause(self.a + ".0", self.a)]),
            ([parent(self.a)], [clause(self.a + ".01", self.a)]),
            ([parent(self.a), parent(self.b)], [clause(self.b + ".1", self.a)]),
            ([parent(self.a, Acceptance=" padded ")], [clause(self.a + ".1", self.a)]),
        ]
        for parents, clauses in cases:
            with self.subTest(parents=parents, clauses=clauses), self.assertRaises(ValueError):
                capture("b" * 40, parents, clauses)


if __name__ == "__main__":
    unittest.main()
