# SPDX-License-Identifier: MIT
"""Check selected pathlib signatures against declared and CI-tested Python floors."""
import ast
from pathlib import Path
import re
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
SCAN_ROOTS = ("src", "tests", "simulation", "docs")

PYTHON_VERSION = re.compile(r"""python-version:\s*["']?(\d+)\.(\d+)""")

# Keyword arguments that pathlib only accepts from a later CPython minor release. A developer on
# a newer interpreter accepts these silently, so the failure is only visible on the CI floor.
KEYWORD_SINCE = {
    "read_text": {"newline": (3, 13)},
    "write_text": {"newline": (3, 10)},
}


def workflow_python_versions(path):
    """Every CPython major.minor a workflow file advertises."""
    return {tuple(int(part) for part in match)
            for match in PYTHON_VERSION.findall(Path(path).read_text(encoding="utf-8"))}


def verified_floor(workflow_dir=None):
    """The lowest literal interpreter version currently declared in CI workflows."""
    directory = Path(workflow_dir) if workflow_dir else WORKFLOWS
    versions = set()
    for workflow in sorted((*directory.glob("*.yml"), *directory.glob("*.yaml"))):
        versions.update(workflow_python_versions(workflow))
    if not versions:
        raise AssertionError(f"no python-version advertised under {directory}; the floor gate is blind")
    return min(versions)


def declared_floor(root=ROOT):
    """Read the explicit minimum from the project metadata; reject an unknown policy."""
    match = re.search(r'(?m)^requires-python\s*=\s*"\s*>=\s*(\d+)\.(\d+)\s*"\s*$',
                      (root / "pyproject.toml").read_text(encoding="utf-8"))
    if not match:
        raise AssertionError("requires-python must declare an explicit minimum; review compatibility policy")
    return tuple(map(int, match.groups()))


def scan_source(text, name="<source>"):
    """Yield (name, lineno, required_version, description) per versioned signature used."""
    tree = ast.parse(text, filename=name)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        for keyword in node.keywords:
            required = KEYWORD_SINCE.get(node.func.attr, {}).get(keyword.arg)
            if required is not None:
                yield (name, node.lineno, required, f"{node.func.attr}({keyword.arg}=...)")


def scan_tree(root=ROOT, dirs=SCAN_ROOTS):
    findings = []
    for directory in dirs:
        for path in sorted((root / directory).rglob("*.py")):
            findings.extend(scan_source(path.read_text(encoding="utf-8-sig"),
                                         path.relative_to(root).as_posix()))
    return findings


class VerifiedFloorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, name, *lines):
        (self.dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def test_ci_floor_is_not_below_the_declared_package_floor(self):
        self.assertGreaterEqual(verified_floor(), declared_floor())

    def test_quoted_and_unquoted_versions_are_both_read(self):
        self.write("a.yml", 'uses: actions/setup-python@v5', 'with:', '  python-version: "3.11"')
        self.write("b.yml", 'uses: actions/setup-python@v5', 'with:', "  python-version: 3.12")
        self.assertEqual(workflow_python_versions(self.dir / "a.yml"), {(3, 11)})
        self.assertEqual(workflow_python_versions(self.dir / "b.yml"), {(3, 12)})
        self.assertEqual(verified_floor(self.dir), (3, 11))

    def test_lowest_advertised_version_decides_the_contract(self):
        for name, version in (("a.yml", "3.12"), ("b.yml", "3.10"), ("c.yml", "3.11")):
            self.write(name, f"python-version: {version}")
        self.assertEqual(verified_floor(self.dir), (3, 10))

    def test_a_workflow_directory_without_versions_fails_loud(self):
        self.write("blank.yml", "name: No Python")
        with self.assertRaisesRegex(AssertionError, "gate is blind"):
            verified_floor(self.dir)


class DetectorTests(unittest.TestCase):
    """The gate must genuinely catch each surface rather than pass by matching nothing."""

    def required(self, source):
        return [found[2:] for found in scan_source(source, "fixture.py")]

    def assert_single(self, source, description, version):
        self.assertEqual(self.required(source), [(version, description)], source)

    def test_read_text_newline_requires_313(self):
        self.assert_single('p.read_text(encoding="utf-8", newline="")\n',
                           "read_text(newline=...)", (3, 13))

    def test_read_text_without_newline_is_unbounded(self):
        self.assertEqual(self.required('p.read_text(encoding="utf-8")\n'), [])

    def test_write_text_newline_is_310(self):
        self.assert_single('p.write_text(body, encoding="utf-8", newline="\\n")\n',
                           "write_text(newline=...)", (3, 10))

    def test_arguments_split_across_lines_are_still_detected(self):
        self.assert_single('p.read_text(\n    encoding="utf-8",\n    newline="",\n)\n',
                           "read_text(newline=...)", (3, 13))

    def test_chained_path_expression_is_still_detected(self):
        self.assert_single('(root / name).read_text(encoding="utf-8", newline="")\n',
                           "read_text(newline=...)", (3, 13))

    def test_newline_on_an_unrelated_callable_is_not_flagged(self):
        for source in ('open(p, newline="")\n', 'csv.writer(handle, newline="")\n',
                       'p.write(newline="")\n', 'p.read_text(**opts)\n'):
            with self.subTest(source=source):
                self.assertEqual(self.required(source), [])

    def test_reported_line_number_points_at_the_call(self):
        findings = list(scan_source('x = 1\n\np.read_text(newline="")\n', "fixture.py"))
        self.assertEqual([(found[0], found[1]) for found in findings], [("fixture.py", 3)])

    def test_unparsable_source_raises_instead_of_being_skipped(self):
        # scan_source is a generator, so the parse only happens once the result is consumed.
        with self.assertRaises(SyntaxError):
            list(scan_source("def broken(:\n", "bad.py"))


class RepositorySurfaceTests(unittest.TestCase):
    def test_repository_uses_no_signature_newer_than_the_verified_floor(self):
        floor = min(verified_floor(), declared_floor())
        offenders = [found for found in scan_tree() if found[2] > floor]
        self.assertEqual(
            offenders, [],
            f"source calls signatures needing more than the declared/CI Python "
            f"{floor[0]}.{floor[1]}; newer local interpreters hide these failures")

    def test_scanned_roots_hold_the_expected_surface(self):
        files = sum(len(list((ROOT / directory).rglob("*.py"))) for directory in SCAN_ROOTS)
        self.assertGreater(files, 900, "the scanned Python surface unexpectedly vanished")

    def test_tree_scan_reports_a_reintroduced_defect(self):
        # Guards the suite above against passing vacuously because the walker found nothing.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        broken = root / "src" / "module.py"
        broken.parent.mkdir(parents=True)
        broken.write_text('def load(p):\n    return p.read_text(encoding="utf-8", newline="")\n',
                          encoding="utf-8")
        findings = scan_tree(root, ("src",))
        self.assertEqual([(found[0], found[2], found[3]) for found in findings],
                         [("src/module.py", (3, 13), "read_text(newline=...)")])
        clean = root / "src" / "fixed.py"
        clean.write_text('def load(p):\n    with open(p, encoding="utf-8", newline="") as s:\n'
                         '        return s.read()\n', encoding="utf-8")
        broken.unlink()
        self.assertEqual(scan_tree(root, ("src",)), [])

    def test_scan_tolerates_a_utf8_byte_order_mark(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "src").mkdir()
        (root / "src" / "bom.py").write_bytes("p.write_text('x', encoding='utf-8')\n".encode("utf-8-sig"))
        self.assertEqual(scan_tree(root, ("src",)), [])


if __name__ == "__main__":
    unittest.main()
,
                      (root / "pyproject.toml").read_text(encoding="utf-8"))
    if not match:
        raise AssertionError("requires-python must declare an explicit minimum; review compatibility policy")
    return tuple(map(int, match.groups()))


def scan_source(text, name="<source>"):
    """Yield (name, lineno, required_version, description) per versioned signature used."""
    tree = ast.parse(text, filename=name)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        for keyword in node.keywords:
            required = KEYWORD_SINCE.get(node.func.attr, {}).get(keyword.arg)
            if required is not None:
                yield (name, node.lineno, required, f"{node.func.attr}({keyword.arg}=...)")


def scan_tree(root=ROOT, dirs=SCAN_ROOTS):
    findings = []
    for directory in dirs:
        for path in sorted((root / directory).rglob("*.py")):
            findings.extend(scan_source(path.read_text(encoding="utf-8-sig"),
                                         path.relative_to(root).as_posix()))
    return findings


class VerifiedFloorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, name, *lines):
        (self.dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def test_ci_floor_is_not_below_the_declared_package_floor(self):
        self.assertGreaterEqual(verified_floor(), declared_floor())

    def test_quoted_and_unquoted_versions_are_both_read(self):
        self.write("a.yml", 'uses: actions/setup-python@v5', 'with:', '  python-version: "3.11"')
        self.write("b.yml", 'uses: actions/setup-python@v5', 'with:', "  python-version: 3.12")
        self.assertEqual(workflow_python_versions(self.dir / "a.yml"), {(3, 11)})
        self.assertEqual(workflow_python_versions(self.dir / "b.yml"), {(3, 12)})
        self.assertEqual(verified_floor(self.dir), (3, 11))

    def test_lowest_advertised_version_decides_the_contract(self):
        for name, version in (("a.yml", "3.12"), ("b.yml", "3.10"), ("c.yml", "3.11")):
            self.write(name, f"python-version: {version}")
        self.assertEqual(verified_floor(self.dir), (3, 10))

    def test_a_workflow_directory_without_versions_fails_loud(self):
        self.write("blank.yml", "name: No Python")
        with self.assertRaisesRegex(AssertionError, "gate is blind"):
            verified_floor(self.dir)


class DetectorTests(unittest.TestCase):
    """The gate must genuinely catch each surface rather than pass by matching nothing."""

    def required(self, source):
        return [found[2:] for found in scan_source(source, "fixture.py")]

    def assert_single(self, source, description, version):
        self.assertEqual(self.required(source), [(version, description)], source)

    def test_read_text_newline_requires_313(self):
        self.assert_single('p.read_text(encoding="utf-8", newline="")\n',
                           "read_text(newline=...)", (3, 13))

    def test_read_text_without_newline_is_unbounded(self):
        self.assertEqual(self.required('p.read_text(encoding="utf-8")\n'), [])

    def test_write_text_newline_is_310(self):
        self.assert_single('p.write_text(body, encoding="utf-8", newline="\\n")\n',
                           "write_text(newline=...)", (3, 10))

    def test_arguments_split_across_lines_are_still_detected(self):
        self.assert_single('p.read_text(\n    encoding="utf-8",\n    newline="",\n)\n',
                           "read_text(newline=...)", (3, 13))

    def test_chained_path_expression_is_still_detected(self):
        self.assert_single('(root / name).read_text(encoding="utf-8", newline="")\n',
                           "read_text(newline=...)", (3, 13))

    def test_newline_on_an_unrelated_callable_is_not_flagged(self):
        for source in ('open(p, newline="")\n', 'csv.writer(handle, newline="")\n',
                       'p.write(newline="")\n', 'p.read_text(**opts)\n'):
            with self.subTest(source=source):
                self.assertEqual(self.required(source), [])

    def test_reported_line_number_points_at_the_call(self):
        findings = list(scan_source('x = 1\n\np.read_text(newline="")\n', "fixture.py"))
        self.assertEqual([(found[0], found[1]) for found in findings], [("fixture.py", 3)])

    def test_unparsable_source_raises_instead_of_being_skipped(self):
        # scan_source is a generator, so the parse only happens once the result is consumed.
        with self.assertRaises(SyntaxError):
            list(scan_source("def broken(:\n", "bad.py"))


class RepositorySurfaceTests(unittest.TestCase):
    def test_repository_uses_no_signature_newer_than_the_verified_floor(self):
        floor = verified_floor()
        offenders = [found for found in scan_tree() if found[2] > floor]
        self.assertEqual(
            offenders, [],
            f"source calls signatures needing more than the CI-verified Python "
            f"{floor[0]}.{floor[1]}; newer local interpreters hide these failures")

    def test_scanned_roots_hold_the_expected_surface(self):
        files = sum(len(list((ROOT / directory).rglob("*.py"))) for directory in SCAN_ROOTS)
        self.assertGreater(files, 900, "the scanned Python surface unexpectedly vanished")

    def test_tree_scan_reports_a_reintroduced_defect(self):
        # Guards the suite above against passing vacuously because the walker found nothing.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        broken = root / "src" / "module.py"
        broken.parent.mkdir(parents=True)
        broken.write_text('def load(p):\n    return p.read_text(encoding="utf-8", newline="")\n',
                          encoding="utf-8")
        findings = scan_tree(root, ("src",))
        self.assertEqual([(found[0], found[2], found[3]) for found in findings],
                         [("src/module.py", (3, 13), "read_text(newline=...)")])
        clean = root / "src" / "fixed.py"
        clean.write_text('def load(p):\n    with open(p, encoding="utf-8", newline="") as s:\n'
                         '        return s.read()\n', encoding="utf-8")
        broken.unlink()
        self.assertEqual(scan_tree(root, ("src",)), [])

    def test_scan_tolerates_a_utf8_byte_order_mark(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "src").mkdir()
        (root / "src" / "bom.py").write_bytes("p.write_text('x', encoding='utf-8')\n".encode("utf-8-sig"))
        self.assertEqual(scan_tree(root, ("src",)), [])


if __name__ == "__main__":
    unittest.main()
