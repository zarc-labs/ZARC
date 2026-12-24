"""Regression tests for the REUSE annotation inventory."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import re
import subprocess
import unittest

try:  # Python 3.11 and later
    import tomllib
except ModuleNotFoundError:  # Python 3.10 ships no standard TOML reader
    tomllib = None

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

# REUSE.toml spells a path list two ways: an inline `path = ["a", "b"]` and a
# multi-line `path = [` ... `]`. The array starts at `path` and ends at its own
# closing bracket, so the reader tracks bracket depth instead of hoping the next
# line starts with `]`.
_PATH_ARRAY_OPEN = re.compile(r"^path\s*=\s*(?P<open>\[)", re.M)
_PATH_LINE = re.compile(r"^path\s*=")
_QUOTED = re.compile(r'"([^"\n]*)"|\'([^\'\n]*)\'')


def reuse_text():
    return (ROOT / "REUSE.toml").read_text(encoding="utf-8")


def _strings(chunk):
    return [m.group(1) if m.group(1) is not None else m.group(2)
            for m in _QUOTED.finditer(chunk)]


def path_arrays(text):
    """Every ``path`` array in REUSE.toml, in file order. A missing list is a failure."""
    arrays = []
    for match in _PATH_ARRAY_OPEN.finditer(text):
        depth = 0
        end = None
        for offset in range(match.start("open"), len(text)):
            char = text[offset]
            if char == "[":
                depth += 1
            elif char == "]":
                depth -= 1
                if depth == 0:
                    end = offset
                    break
        if end is None:
            raise ValueError("REUSE.toml has an unclosed path array")
        arrays.append(_strings(text[match.end("open"):end]))
    if not arrays:
        raise ValueError("REUSE.toml has no path annotation list")
    return arrays


def pattern_census(text):
    """A second, line-based count of every quoted pattern inside every path array.

    Deliberately written differently from `path_arrays` so the two agreeing is
    evidence rather than a tautology.
    """
    total = 0
    inside = False
    for line in text.splitlines():
        stripped = line.strip()
        if not inside:
            if not _PATH_LINE.match(stripped):
                continue
            if "]" in stripped:
                total += len(_QUOTED.findall(stripped.partition("[")[2]))
            else:
                inside = True
        elif stripped.startswith("]"):
            inside = False
        else:
            total += len(_QUOTED.findall(stripped))
    return total


def annotations():
    """Every annotated path, from every `[[annotations]]` table.

    PRD-221. This function used to run one `re.search(r"^path = \\[(.*?)^\\]", ...)`
    and read `block.group(1)`, so it returned the patterns of a single block: 28 of
    the 1519 annotated paths the file declares, 1.8 %. Both tests below therefore
    validated 28 patterns and left 1491 unvalidated against the tree, and a renamed
    or deleted path in any later block stayed invisible. The reader now walks every
    path array, cross-checks itself against `tomllib` where the interpreter has it,
    and `test_annotations_are_the_whole_census` refuses a partial read.
    """
    text = reuse_text()
    patterns = [pattern for array in path_arrays(text) for pattern in array]
    if tomllib is not None:
        document = tomllib.loads(text)
        declared = []
        for entry in document.get("annotations", []):
            value = entry.get("path")
            if value is None:
                raise ValueError("REUSE.toml has an [[annotations]] table with no path")
            declared.extend(value if isinstance(value, list) else [value])
        if declared != patterns:
            raise ValueError(f"path reader disagrees with the TOML parse: {len(patterns)} "
                             f"read against {len(declared)} declared")
    return patterns


def annotation_blocks():
    """(path patterns, declares-an-SPDX-identifier) for every `[[annotations]]` block."""
    text = (ROOT / "REUSE.toml").read_text(encoding="utf-8")
    chunks = text.split("[[annotations]]")[1:]
    if not chunks:
        raise ValueError("REUSE.toml declares no [[annotations]] block")
    blocks = []
    for chunk in chunks:
        head, _, _ = chunk.partition("precedence")
        patterns = re.findall(r'"([^"]+)"', head.partition("path")[2].partition("=")[2])
        if not patterns:
            raise ValueError("a [[annotations]] block in REUSE.toml declares no path")
        blocks.append((patterns, "SPDX-License-Identifier" in chunk))
    return blocks


def spdx_annotated_paths():
    """Paths an annotation covers *and* states a licence identifier for."""
    return {p for patterns, has_id in annotation_blocks() for p in patterns if has_id}


def tracked_files():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    return [p for p in out.stdout.decode("utf-8", "replace").split("\0") if p]


def has_spdx_header(rel):
    """An in-file SPDX identifier: REUSE reads the declaration, not this prose."""
    try:
        with (ROOT / rel).open("rb") as handle:
            head = handle.read(4096)
    except OSError:
        return False
    return b"SPDX-License-Identifier" in head


def covers(pattern, path):
    """REUSE path patterns: a literal path, or a `dir/**` subtree including the directory."""
    if pattern.endswith("/**"):
        base = pattern[:-3]
        return path == base or path.startswith(base + "/")
    return path == pattern


def pattern_index(patterns):
    """(literal set, subtree-directory set, subtree prefix tuple) for one-pass matching."""
    literals = frozenset(p for p in patterns if not p.endswith("/**"))
    bases = frozenset(p[:-3] for p in patterns if p.endswith("/**"))
    return literals, bases, tuple(base + "/" for base in sorted(bases))


def covered(path, index):
    literals, bases, prefixes = index
    return path in literals or path in bases or path.startswith(prefixes)


def unlicensed_paths(patterns, paths):
    """Paths that neither declare an identifier in-file nor sit under an annotation.

    Indexed once instead of scanning every pattern per path: the inventory is 1.5k
    patterns over 3k tracked files, which a naive nested scan measures at minutes.
    """
    index = pattern_index(patterns)
    return sorted(path for path in paths if not covered(path, index) and not has_spdx_header(path))


# The only tracked files that carry neither an in-file SPDX identifier nor a matching
# REUSE annotation, measured at this revision: the verbatim licence and notice corpus
# texts. REUSE expects a licence text to be content, not a declaration target, so the
# inventory deliberately leaves these five unpatterned. The gate below asserts this list
# is *exactly* the unlicensed set, so an added file that is licensed neither way fails.
UNLICENSED_EXEMPTIONS = (
    "LICENSE",
    "LICENSE-MIT",
    "LICENSES/Apache-2.0.txt",
    "LICENSES/MIT.txt",
    "NOTICE",
)


class ReuseCoverageTests(unittest.TestCase):
    def test_annotations_are_the_whole_census(self):
        # The defect was a partial parse, so the gate is a count: what the reader
        # returns must equal what the file declares, and every table must contribute.
        text = reuse_text()
        arrays = path_arrays(text)
        tables = len(re.findall(r"^\[\[annotations\]\]", text, re.M))
        self.assertEqual(len(arrays), tables,
                         f"REUSE.toml declares {tables} [[annotations]] tables but "
                         f"{len(arrays)} path arrays were read")
        patterns = annotations()
        self.assertEqual(len(patterns), pattern_census(text),
                         f"{len(patterns)} patterns were parsed but REUSE.toml declares "
                         f"{pattern_census(text)} inside its path arrays")
        self.assertGreater(len(patterns), len(arrays[0]),
                           "the reader stopped at the first path array, which is how "
                           "28 of 1519 patterns became the whole inventory")
        for index, array in enumerate(arrays):
            self.assertTrue(set(array).issubset(set(patterns)),
                            f"path array {index} is missing from the parsed inventory")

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

    def test_every_tracked_file_is_licensed(self):
        """The licensing gate runs over the tracked set, not over a literal path list."""
        tracked = tracked_files()
        # Non-vacuity: an empty enumeration would make every assertion below pass for free.
        self.assertGreater(len(tracked), 2000, "git ls-files enumerated no meaningful tree")
        unlicensed = unlicensed_paths(spdx_annotated_paths(), tracked)
        self.assertEqual(
            sorted(UNLICENSED_EXEMPTIONS), unlicensed,
            "tracked files carry neither an in-file SPDX identifier nor a REUSE annotation; "
            "add an annotation to REUSE.toml or an in-file header, or review the exemption list",
        )

    def test_indexed_matcher_agrees_with_the_pattern_rule(self):
        """The fast index must mean exactly what `covers` says, so the gate cannot drift."""
        patterns = spdx_annotated_paths()
        index = pattern_index(patterns)
        tracked = tracked_files()
        sample = tracked[::97] + ["LICENSES", "docs/upstream/oaif-2.0.0/x.md", "docs/governance"]
        self.assertGreater(len(sample), 20, "sample too small to compare anything")
        for path in sample:
            with self.subTest(path=path):
                self.assertEqual(any(covers(p, path) for p in patterns), covered(path, index))

    def test_exemptions_are_only_licence_corpus_texts(self):
        """The reviewed exemptions stay the licence/notice texts they were chosen for."""
        for exemption in UNLICENSED_EXEMPTIONS:
            with self.subTest(path=exemption):
                self.assertTrue((ROOT / exemption).is_file(), f"{exemption} does not exist")
                self.assertFalse(has_spdx_header(exemption),
                                 f"{exemption} now carries a header; drop it from the exemptions")
                top = exemption.split("/")[0]
                self.assertTrue(top in {"LICENSE", "LICENSE-MIT", "LICENSES", "NOTICE"},
                                f"{exemption} is not a licence corpus file")


if __name__ == "__main__":
    unittest.main()
