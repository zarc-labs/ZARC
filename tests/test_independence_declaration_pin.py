# SPDX-License-Identifier: Apache-2.0
"""Gate the revision-bound pins in the independent review declaration.

`independence-declaration.md` is an unsigned template awaiting an independent assessor; it
records no verdict. What it *does* print are reference digests for the requirements
manifest, and a stale digest presented as the expected value is a false statement about the
revision. These tests recompute the manifest digest and git blob from the checkout under
test and refuse drift in the document. `pin_findings()` takes a document path so drift can
be demonstrated on a scratch copy without editing the tracked record.

The tests also hold the honesty line: the form must stay visibly unsigned. Filling a
reviewer name, date or signature, or describing the template as completed, is a human act
that has not happened here and must not be recorded by an agent.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECLARATION = "docs/architecture/5.0.0/review/independence-declaration.md"
MANIFEST = "docs/requirements/5.0.0/manifest.json"
HEX64 = re.compile(r"\b[0-9a-f]{64}\b")
HEX40 = re.compile(r"\b[0-9a-f]{40}\b")


def git_output(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()


def measured_pins() -> dict:
    """Recompute the manifest identity at the revision under test."""
    blob = git_output("rev-parse", f"HEAD:{MANIFEST}")
    raw = subprocess.run(["git", "show", f"HEAD:{MANIFEST}"], cwd=ROOT,
                         capture_output=True, check=True).stdout
    return {"git_blob": blob, "sha256": hashlib.sha256(raw).hexdigest()}


def declared_values(text: str, label: str, pattern: re.Pattern) -> list[str]:
    """Digests printed on the §1.1 rows whose label contains `label`."""
    return [found for line in text.splitlines() if label in line for found in pattern.findall(line)]


def pin_findings(declaration: Path = ROOT / DECLARATION) -> list[str]:
    """Every way the declaration's manifest pins disagree with the checkout."""
    text = declaration.read_text(encoding="utf-8")
    pins = measured_pins()
    errors: list[str] = []

    stated_sha = declared_values(text, "manifest.json", HEX64)
    if pins["sha256"] not in stated_sha:
        errors.append(f"{DECLARATION}: states {stated_sha or 'no'} manifest SHA-256, "
                      f"HEAD carries {pins['sha256']}")
    stated_blob = declared_values(text, "git blob", HEX40)
    if pins["git_blob"] not in stated_blob:
        errors.append(f"{DECLARATION}: does not state the current git blob {pins['git_blob']}")
    for stale in re.findall(r"expected\s*[`']\s*([0-9a-f]{40,64})", text):
        errors.append(f"{DECLARATION}: presents {stale[:12]}… as an expected pin that was "
                      "not re-measured at this revision")
    return errors


class IndependenceDeclarationPinTests(unittest.TestCase):
    def test_measured_pins_are_the_ones_printed_in_the_declaration(self):
        self.assertEqual(pin_findings(), [])

    def test_manifest_digest_recomputes_from_the_checkout(self):
        pins = measured_pins()
        worktree = hashlib.sha256((ROOT / MANIFEST).read_bytes()).hexdigest()
        self.assertEqual(pins["sha256"], worktree)
        self.assertEqual(pins["git_blob"], git_output("hash-object", MANIFEST))

    def test_the_form_is_still_an_unsigned_template(self):
        text = (ROOT / DECLARATION).read_text(encoding="utf-8")
        self.assertIn("TEMPLATE — UNSIGNED", text)
        for label in ("Commit (40-hex)", "Review date", "| Name |", "Reviewer signature"):
            line = next((l for l in text.splitlines() if label in l), "")
            self.assertIn("_", line, f"{label}: the field no longer reads as unfilled")
        self.assertIn("NOT RECORDED", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
