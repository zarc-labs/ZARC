# SPDX-License-Identifier: Apache-2.0
"""Refuse standard-library signatures newer than the declared Python floor, and prove CI checks it.

The contract is `requires-python` in `pyproject.toml`. CI interpreters are evidence about that
contract, not the contract itself, so a pin newer than the floor does not licence newer APIs and a
floor nobody runs is an unverified claim. The detector covers the named standard-library surfaces
listed below by call and attribute name; it is deliberately narrow and is not a general Python
compatibility checker.
"""
import ast
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
PYPROJECT = ROOT / "pyproject.toml"
SCAN_ROOTS = ("src", "tests", "simulation", "docs")

PYTHON_VERSION = re.compile(r"""python-version:\s*["']?(\d+)\.(\d+)""")
REQUIRES_PYTHON = re.compile(r"""requires-python\s*=\s*["']>=\s*(\d+)\.(\d+)""")
# A version supplied by an expression or a matrix cannot be read as a literal, and a gate that
# quietly ignored it would report a floor it never measured.
DYNAMIC_VERSION = re.compile(r"""python-version:\s*["']?\$\{\{""")

# Keyword arguments and named surfaces that CPython only accepts from a later minor release. A
# developer on a newer interpreter accepts these silently, so the failure is only visible on the
# declared floor. Receiver identity is not resolved: a project symbol named `walk` would be
# reported here, which is the safe direction for a gate.
KEYWORD_SINCE = {
    "read_text": {"newline": (3, 13)},
    "write_text": {"newline": (3, 10)},
}
MODULE_SINCE = {"tomllib": (3, 11)}
# Names imported from a standard-library module, as {module: {name: version}}.
IMPORTED_SINCE = {
    "enum": {"StrEnum": (3, 11)},
    "asyncio": {"TaskGroup": (3, 11)},
    "hashlib": {"file_digest": (3, 11)},
    "typing": {"Self": (3, 11), "LiteralString": (3, 11), "Required": (3, 11),
               "NotRequired": (3, 11), "override": (3, 12)},
}
ATTRIBUTE_SINCE = {"add_note": (3, 11), "file_digest": (3, 11), "batched": (3, 12),
                   "walk": (3, 12)}
# `walk` is the method name of `ast`, `os` and `pkgutil` traversals too, and those are old. Only a
# path-like receiver means `pathlib.Path.walk`, which arrived in 3.12.
WALK_MODULES = {"ast", "os", "pkgutil"}


def receiver_name(node):
    """The module or object a dotted call or attribute was reached through, when it is a plain name."""
    owner = node.func.value if isinstance(node, ast.Call) else node.value
    if isinstance(owner, ast.Name):
        return owner.id
    if isinstance(owner, ast.Attribute):
        return owner.attr
    return None


def guarded_lines(tree):
    """Import statements written inside `try`, which is the declared optional-dependency idiom."""
    lines = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            for statement in node.body:
                lines.update(child.lineno for child in ast.walk(statement)
                             if isinstance(child, (ast.Import, ast.ImportFrom)))
    return lines


def _record_imports(found, node, optional):
    """Add versioned standard-library imports to `found`; guarded imports are the optional idiom."""
    if node.lineno in optional:
        return
    if isinstance(node, ast.Import):
        for alias in node.names:
            top = alias.name.split(".")[0]
            if top in MODULE_SINCE:
                found[(node.lineno, node.col_offset, top)] = MODULE_SINCE[top], f"import {top}"
        return
    if node.level:
        return
    for alias in node.names:
        required = IMPORTED_SINCE.get(node.module or "", {}).get(alias.name)
        if required is not None:
            key = f"{node.module}.{alias.name}"
            found[(node.lineno, node.col_offset, key)] = required, key


def scan_source(text, name="<source>"):
    """Yield (name, lineno, required_version, description) per versioned surface used."""
    tree = ast.parse(text, filename=name)
    optional = guarded_lines(tree)
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            _record_imports(found, node, optional)
            continue
        call = isinstance(node, ast.Call)
        target = node.func if call else node
        if not isinstance(target, ast.Attribute):
            continue
        attribute = target.attr
        if call:
            for keyword in node.keywords:
                required = KEYWORD_SINCE.get(attribute, {}).get(keyword.arg)
                if required is not None:
                    description = f"{attribute}({keyword.arg}=...)"
                    found[(node.lineno, node.col_offset, description)] = required, description
        required = ATTRIBUTE_SINCE.get(attribute)
        if required is None:
            continue
        if attribute == "walk" and receiver_name(target) in WALK_MODULES:
            continue
        found[(node.lineno, node.col_offset, attribute)] = required, f"{attribute}()"
    for (lineno, column, _), (required, description) in sorted(found.items()):
        yield (name, lineno, required, description)


def workflow_files(directory):
    """Every workflow file, whichever extension the host directory happens to use."""
    return sorted((*Path(directory).glob("*.yml"), *Path(directory).glob("*.yaml")))


def workflow_python_versions(path):
    """Every CPython major.minor a workflow file advertises."""
    return {tuple(int(part) for part in match)
            for match in PYTHON_VERSION.findall(Path(path).read_text(encoding="utf-8"))}


def declared_floor(path=PYPROJECT):
    """The supported interpreter the project itself promises, read from its packaging metadata."""
    match = REQUIRES_PYTHON.search(path.read_text(encoding="utf-8"))
    if not match:
        raise AssertionError(f"{path.name} declares no `requires-python >= X.Y`; the floor gate "
                             "has no contract to enforce")
    return (int(match.group(1)), int(match.group(2)))


def verified_floor(workflow_dir=None):
    """The lowest interpreter CI actually proves against."""
    directory = Path(workflow_dir) if workflow_dir else WORKFLOWS
    versions = set()
    for workflow in workflow_files(directory):
        text = workflow.read_text(encoding="utf-8")
        if DYNAMIC_VERSION.search(text):
            raise AssertionError(f"{workflow.name} selects a python-version from an expression; "
                                 "readable literals are required or the floor gate is blind")
        versions.update(workflow_python_versions(workflow))
    if not versions:
        raise AssertionError(f"no python-version advertised under {directory}; the floor gate is blind")
    return min(versions)


def advertised_versions(workflow_dir=None):
    directory = Path(workflow_dir) if workflow_dir else WORKFLOWS
    versions = set()
    for workflow in workflow_files(directory):
        versions.update(workflow_python_versions(workflow))
    return versions


def tracked_python(root=ROOT, dirs=SCAN_ROOTS):
    """The revision's own Python surface, from the index rather than from a directory walk."""
    completed = subprocess.run(("git", "ls-files", "-z", "--", *[f"{directory}/*.py"
                                                                  for directory in dirs]),
                               cwd=str(root), capture_output=True, text=True, check=False)
    return sorted(Path(root) / name for name in completed.stdout.split("\0") if name)


def scan_tree(root=ROOT, dirs=SCAN_ROOTS):
    paths = tracked_python(root, dirs) or sorted(
        path for directory in dirs for path in (Path(root) / directory).rglob("*.py"))
    findings = []
    for path in paths:
        findings.extend(scan_source(path.read_text(encoding="utf-8-sig"),
                                     path.relative_to(root).as_posix()))
    return findings


class FloorPolicyTests(unittest.TestCase):
    """`requires-python` is the contract; CI versions are evidence about it, never the contract."""

    def test_ci_proves_exactly_the_declared_floor(self):
        self.assertEqual(verified_floor(), declared_floor(),
                         "the lowest interpreter CI advertises must be the declared support floor, "
                         "so the promise is verified instead of assumed")

    def test_no_workflow_verifies_an_interpreter_outside_the_contract(self):
        floor = declared_floor()
        newer = {version for version in advertised_versions() if version > floor}
        older = sorted(version for version in advertised_versions() if version < floor)
        self.assertEqual(older, [], f"CI advertises {older}, which the package metadata excludes")
        self.assertTrue(newer, "CI only ever runs the floor; newer interpreters go unverified")

    def test_the_packaging_declaration_is_read_not_hardcoded(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "pyproject.toml"
        path.write_text('[project]\nname = "x"\nrequires-python = ">=3.11"\n', encoding="utf-8")
        self.assertEqual(declared_floor(path), (3, 11))

    def test_a_missing_declaration_fails_loud(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "pyproject.toml"
        path.write_text('[project]\nname = "x"\n', encoding="utf-8")
        with self.assertRaisesRegex(AssertionError, "no contract to enforce"):
            declared_floor(path)

    def test_the_documented_floor_matches_the_declared_one(self):
        # The support statement is published in the developer guide and in the approved design
        # record DD-008; a changed contract has to change those claims in the same revision.
        floor = f"{declared_floor()[0]}.{declared_floor()[1]}"
        guide = (ROOT / "docs/guides/getting-started.md").read_text(encoding="utf-8")
        design = (ROOT / "docs/design/local-engineering/DD-008-development-environment.md").read_text(
            encoding="utf-8")
        self.assertIn(f"Python {floor}+", guide, "the developer guide states a different floor")
        self.assertIn(f"{floor} or newer", design, "DD-008 states a different floor")


class VerifiedFloorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, name, *lines):
        (self.dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")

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

    def test_a_matrix_expression_is_refused_instead_of_blinding_the_gate(self):
        self.write("a.yml", "python-version: ${{ matrix.python }}")
        with self.assertRaisesRegex(AssertionError, "expression"):
            verified_floor(self.dir)

    def test_a_workflow_directory_without_versions_fails_loud(self):
        self.write("blank.yml", "name: No Python")
        with self.assertRaisesRegex(AssertionError, "gate is blind"):
            verified_floor(self.dir)

    def test_a_yaml_workflow_is_not_skipped_by_the_floor_scan(self):
        # GitHub accepts either extension, so reading only one side would report a floor
        # that omits the interpreter a `.yaml` job actually proves against.
        self.write("old.yml", "python-version: 3.11")
        self.write("floor.yaml", "python-version: 3.10")
        self.assertEqual(verified_floor(self.dir), (3, 10))
        self.assertEqual(advertised_versions(self.dir), {(3, 10), (3, 11)})

    def test_an_expression_in_a_yaml_workflow_is_also_refused(self):
        self.write("floor.yaml", "python-version: ${{ matrix.python }}")
        with self.assertRaisesRegex(AssertionError, "expression"):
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

    def test_hashlib_file_digest_requires_311(self):
        self.assert_single('hashlib.file_digest(stream, "sha256").hexdigest()\n',
                           "file_digest()", (3, 11))

    def test_file_digest_imported_by_name_is_also_detected(self):
        self.assert_single('from hashlib import file_digest\n', "hashlib.file_digest", (3, 11))

    def test_an_unguarded_optional_module_requires_its_version(self):
        self.assert_single('import tomllib\n', "import tomllib", (3, 11))

    def test_a_guarded_optional_import_is_not_reported(self):
        self.assertEqual(self.required('try:\n    import tomllib\nexcept ImportError:\n'
                                       '    tomllib = None\n'), [])

    def test_a_relative_import_of_a_local_name_is_not_a_stdlib_surface(self):
        self.assertEqual(self.required('from .batched import thing\n'
                                       'from .typing import StrEnum\n'), [])

    def test_path_walk_requires_312_while_other_walk_traversals_are_universal(self):
        self.assert_single('root.walk()\n', "walk()", (3, 12))
        self.assertEqual(self.required('ast.walk(tree)\nos.walk(directory)\n'
                                       'pkgutil.walk_packages(path)\n'), [])

    def test_named_typing_and_enum_imports_require_their_versions(self):
        self.assert_single('from typing import Self\n', "typing.Self", (3, 11))
        self.assert_single('from enum import StrEnum\n', "enum.StrEnum", (3, 11))

    def test_one_call_is_reported_once(self):
        # The call node and its attribute node describe the same surface; duplicating them would
        # make the finding count drift without any change in the source.
        self.assertEqual(self.required('payload.add_note("why")\n'), [((3, 11), "add_note()")])

    def test_reported_line_number_points_at_the_call(self):
        findings = list(scan_source('x = 1\n\np.read_text(newline="")\n', "fixture.py"))
        self.assertEqual([(found[0], found[1]) for found in findings], [("fixture.py", 3)])

    def test_unparsable_source_raises_instead_of_being_skipped(self):
        # scan_source is a generator, so the parse only happens once the result is consumed.
        with self.assertRaises(SyntaxError):
            list(scan_source("def broken(:\n", "bad.py"))


class RepositorySurfaceTests(unittest.TestCase):
    def test_repository_uses_no_signature_newer_than_the_declared_floor(self):
        floor = declared_floor()
        offenders = [found for found in scan_tree() if found[2] > floor]
        self.assertEqual(
            offenders, [],
            f"source calls signatures needing more than the declared Python "
            f"{floor[0]}.{floor[1]}; newer local interpreters hide these failures")

    def test_the_inventory_is_the_tracked_surface(self):
        tracked = {path.relative_to(ROOT).as_posix() for path in tracked_python()}
        self.assertGreater(len(tracked), 900, "the scanned Python surface unexpectedly vanished")
        for directory in SCAN_ROOTS:
            self.assertTrue(any(name.startswith(directory + "/") for name in tracked), directory)
        self.assertIn("src/engineering/tooling/simulation/simulation_evidence_claims.py", tracked)
        self.assertFalse(any(name.startswith("build/") for name in tracked),
                         "host-generated trees are not part of the revision surface")

    def test_untracked_source_is_not_scanned_as_revision_surface(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        subprocess.run(("git", "init", "-q"), cwd=str(root), check=True)
        (root / "src").mkdir()
        (root / "src" / "tracked.py").write_text("value = 1\n", encoding="utf-8")
        subprocess.run(("git", "add", "src/tracked.py"), cwd=str(root), check=True)
        (root / "src" / "scratch.py").write_text("p.read_text(newline='')\n", encoding="utf-8")
        self.assertEqual([path.name for path in tracked_python(root)], ["tracked.py"])
        self.assertEqual([found[0] for found in scan_tree(root)], [])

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


class EvidenceReadTests(unittest.TestCase):
    """Byte-preserving reads, because the evidence gate digests the text it returns."""

    def read(self, raw):
        from engineering.tooling.simulation.simulation_evidence_claims import _text
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "evidence.md"
        path.write_bytes(raw)
        return _text(path)

    def test_lf_endings_survive(self):
        self.assertEqual(self.read(b"run 1\nrun 2\n"), "run 1\nrun 2\n")

    def test_crlf_endings_survive(self):
        self.assertEqual(self.read(b"run 1\r\nrun 2\r\n"), "run 1\r\nrun 2\r\n")

    def test_mixed_endings_and_a_byte_order_mark_survive(self):
        self.assertEqual(self.read(b"\xef\xbb\xbfa\r\nb\nc"), "\ufeffa\r\nb\nc")

    def test_no_trailing_newline_is_invented(self):
        self.assertEqual(self.read(b"last line"), "last line")

    def test_the_read_needs_no_newer_pathlib_signature(self):
        # The helper exists because `read_text(newline=...)` is 3.13-only; reintroducing it here
        # would make the evidence gate itself the thing that fails on the floor.
        source = (ROOT / "src/engineering/tooling/simulation/simulation_evidence_claims.py")
        self.assertEqual([found for found in scan_source(source.read_text(encoding="utf-8-sig"),
                                                        "simulation_evidence_claims.py")
                          if found[2] > declared_floor()], [])


if __name__ == "__main__":
    unittest.main()
