"""Regression tests for the REUSE annotation inventory."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]

# Every top-level document and repository template carries the project licence
# through an annotation; a file that is neither annotated nor headed with an
# SPDX identifier is unlicensed as far as REUSE can tell.
REQUIRED = (
    ".github/ISSUE_TEMPLATE/bug-report.md",
    ".github/ISSUE_TEMPLATE/config.yml",
    ".github/ISSUE_TEMPLATE/feature-request.md",
    ".github/PULL_REQUEST_TEMPLATE.md",
    "AUTHORS.md",
    "CHANGELOG.md",
    "CODE_OF_CONDUCT.md",
    "CODEOWNERS",
    "CONTRIBUTING.md",
    "GOVERNANCE.md",
    "README.md",
    "REUSE.toml",
    "SECURITY.md",
    "SUPPORT.md",
    "pyproject.toml",
)


def annotations():
    """The annotated paths; a missing or unreadable list is a failure, not an empty set."""
    text = (ROOT / "REUSE.toml").read_text(encoding="utf-8")
    block = re.search(r"^path = \[(.*?)^\]", text, re.M | re.S)
    if block is None:
        raise ValueError("REUSE.toml has no path annotation list")
    return re.findall(r'"([^"]+)"', block.group(1))


def covers(pattern, path):
    """REUSE path patterns: a literal path, or a `dir/**` subtree including the directory."""
    if pattern.endswith("/**"):
        base = pattern[:-3]
        return path == base or path.startswith(base + "/")
    return path == pattern


class ReuseCoverageTests(unittest.TestCase):
    def test_required_documents_are_annotated(self):
        paths = annotations()
        for required in REQUIRED:
            with self.subTest(path=required):
                self.assertTrue((ROOT / required).is_file(), f"{required} does not exist")
                self.assertTrue(any(covers(pattern, required) for pattern in paths),
                                f"{required} has no REUSE annotation")

    def test_annotation_paths_name_something(self):
        for pattern in annotations():
            target = pattern[:-3] if pattern.endswith("/**") else pattern
            with self.subTest(pattern=pattern):
                self.assertTrue((ROOT / target).exists(), f"{pattern} names nothing in the tree")


if __name__ == "__main__":
    unittest.main()
