# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.platform.reference_ports import (
    ReferencePortError, generate_support_matrix, validate_declaration,
)


def port(family="family-a", board="board-1", revision="r1", toolchain="gcc",
         toolchain_version="13.2", profile="core", conformance="PASS", evidence="a" * 64):
    return {"schema": "zarc.reference-port/1", "family": family, "board": board,
            "board_revision": revision, "toolchain": toolchain,
            "toolchain_version": toolchain_version, "profile": profile,
            "conformance": conformance, "evidence_sha256": evidence}


def declaration(*ports, families=("family-a", "family-b")):
    return {"schema": "zarc.reference-port-declaration/1", "families": list(families),
            "ports": list(ports)}


class ReferencePortTests(unittest.TestCase):
    def test_matrix_generates_from_admitted_evidence(self):
        declared = declaration(port(), port(board="board-2", family="family-b"))
        self.assertEqual(validate_declaration(declared), declared)
        evidence = {("family-a", "board-1", "r1", "gcc", "13.2", "core"): "a" * 64,
                    ("family-b", "board-2", "r1", "gcc", "13.2", "core"): "a" * 64}
        matrix = generate_support_matrix(declared, release="release-1", current_evidence=evidence)
        self.assertEqual(matrix["schema"], "zarc.support-matrix/1")
        self.assertEqual(matrix["families"], ["family-a", "family-b"])
        self.assertEqual(len(matrix["entries"]), 2)
        self.assertEqual(matrix["blocked"], [])
        self.assertFalse(matrix["publication_authority"])
        self.assertEqual(matrix["acceptance"], "NOT RUN")

    def test_stale_unsupported_and_unpassed_entries_blocked(self):
        declared = declaration(
            port(),                                     # stale: evidence not current
            port(board="board-2", family="family-c"),   # unsupported family
            port(board="board-3", conformance="FAIL", evidence=None),
            port(board="board-4", conformance="NOT RUN", evidence=None))
        evidence = {("family-a", "board-1", "r1", "gcc", "13.2", "core"): "b" * 64}
        matrix = generate_support_matrix(declared, release="release-1", current_evidence=evidence)
        self.assertEqual(matrix["entries"], [])
        reasons = {entry["board"]: entry["reason"] for entry in matrix["blocked"]}
        self.assertEqual(reasons, {"board-1": "STALE_EVIDENCE", "board-2": "UNSUPPORTED_FAMILY",
                                   "board-3": "CONFORMANCE_NOT_PASSED", "board-4": "CONFORMANCE_NOT_PASSED"})

    def test_declaration_and_evidence_validation(self):
        for bad in ({**declaration(), "schema": "zarc.reference-port-declaration/2"},
                    declaration(port(), families=[]),
                    declaration(port(conformance="PASS", evidence="not-a-digest")),
                    declaration(port(conformance="FAIL", evidence="a" * 64)),
                    declaration(port(), port()),
                    declaration(port(board=""))):
            with self.subTest(bad=bad), self.assertRaises(ReferencePortError):
                validate_declaration(bad)
        declared = declaration(port())
        for bad in (None, "x", 42, [("family-a", "board-1")]):
            with self.subTest(bad=bad), self.assertRaises(ReferencePortError):
                generate_support_matrix(declared, release="release-1", current_evidence=bad)
        with self.assertRaises(ReferencePortError):
            generate_support_matrix(declared, release="", current_evidence={})


if __name__ == "__main__":
    unittest.main()
