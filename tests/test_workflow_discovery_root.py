# SPDX-License-Identifier: Apache-2.0
"""Keep test discovery resolving module names from the repository root.

Every entry point that can execute a discovery is scanned: the workflow YAML under
`.github/workflows`, and the shell entry points under `.github`, `docker` and `simulation`
that run the same commands. Enforcing the rule over the workflows alone left it unenforced
where the commands are actually executed.

Supported command syntax is a single shell line, optionally continued with a backslash, in which
`unittest discover` is followed by flags or by a positional start directory. Quoted values are
read. Substituted text a runner resolves at execution time (`${{ ... }}`, `$(...)`) is deliberately
not resolved: such a value cannot be compared with the repository layout here, so it is reported as
an unusable declaration rather than silently accepted or ignored.
"""
import argparse
import ast
import itertools
import posixpath
import re
import shlex
import sys
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
# Executable entry points outside the workflow YAML that declare the same discovery
# commands: the campaign scripts CI invokes and the container entrypoint that runs them
# locally. Scanning only the workflows leaves the rule unenforced everywhere else.
SCRIPT_DIRS = (ROOT / ".github", ROOT / "docker", ROOT / "simulation")

DISCOVERY = re.compile(r"unittest\s+discover\b([^\n]*?)(?=unittest\s+discover\b|$)")
UNRESOLVED = re.compile(r"\$\{{.*?\}\}|\$\([^)]*\)")
UNRESOLVED_VALUE = "<unresolved runner value>"


class DiscoveryParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def discovery_options(argument_text):
    """Return (start_dir, top_level_dir) for one discover invocation."""
    # Substitutions can contain spaces; keep them as one opaque token.
    normalized = UNRESOLVED.sub("ZARC_UNRESOLVED_VALUE", argument_text)
    try:
        lexer = shlex.shlex(normalized, posix=True, punctuation_chars=";&|<>")
        lexer.whitespace_split = True
        arguments = []
        for token in lexer:
            if token and all(char in ";&|<>" for char in token):
                # Redirection can carry an adjacent file-descriptor operand.
                if token[0] in "<>" and arguments and arguments[-1].isdigit():
                    arguments.pop()
                break
            arguments.append(token)
        parser = DiscoveryParser(add_help=False, allow_abbrev=False)
        parser.add_argument("-s", "--start-directory", dest="start")
        parser.add_argument("-p", "--pattern", dest="pattern")
        parser.add_argument("-t", "--top-level-directory", dest="top")
        parser.add_argument("-v", "--verbose", "-q", "--quiet", "-f", "--failfast",
                            "-c", "--catch", "-b", "--buffer", action="store_true")
        parser.add_argument("-k", action="append")
        for name in ("start", "pattern", "top"):
            parser.add_argument(name, nargs="?", default=argparse.SUPPRESS)
        options = parser.parse_args(arguments)
    except (ValueError, argparse.ArgumentError):
        return (UNRESOLVED_VALUE, UNRESOLVED_VALUE)

    def directory(value):
        if value is None:
            return None
        if not value or "$" in value or "`" in value or "ZARC_UNRESOLVED_VALUE" in value:
            return UNRESOLVED_VALUE
        return posixpath.normpath(value)

    return directory(options.start), directory(options.top)


def logical_lines(text):
    """Yield (lineno, command) with backslash continuations folded into one command."""
    command, first = "", 0
    for number, line in enumerate(text.splitlines(), 1):
        body = line.rstrip()
        if not body.strip():
            continue
        continued = body.rstrip().endswith("\\")
        piece = body.rstrip()[:-1] if continued else body
        if not command:
            first = number
        command = f"{command} {piece.strip()}".strip()
        if not continued:
            yield (first, command)
            command = ""
    if command:
        yield (first, command)


def workflow_discoveries(path=None):
    """Yield (workflow, lineno, start_dir, top_level_dir) for every discovery command."""
    files = [path] if path and Path(path).is_file() else sorted(
        (*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")))
    return _discoveries_in(files)


def script_discoveries(path=None):
    """Yield the same record for every shell entry point that can declare a discovery."""
    files = [path] if path and Path(path).is_file() else sorted(
        script for directory in SCRIPT_DIRS for script in directory.glob("**/*.sh"))
    return _discoveries_in(files)


def entry_point_discoveries(path=None):
    """Every discovery command a runner or a container can actually execute."""
    if path and Path(path).is_file():
        return workflow_discoveries(path)
    return itertools.chain(workflow_discoveries(), script_discoveries())


def _discoveries_in(files):
    for entry in files:
        for number, command in logical_lines(entry.read_text(encoding="utf-8")):
            for match in DISCOVERY.finditer(command):
                start, top = discovery_options(match.group(1))
                yield (entry.name, number, start, top)


def root_package_discoveries(discoveries):
    """Discoveries whose start directory sits inside the tests package need an explicit root."""
    offenders = []
    for workflow, number, start, top in discoveries:
        if (start == UNRESOLVED_VALUE or top == UNRESOLVED_VALUE
                or UNRESOLVED.search(start or "") or UNRESOLVED.search(top or "")):
            offenders.append((workflow, number, start, top))
            continue
        if start and (start == "tests" or start.startswith("tests/")) and top != ".":
            offenders.append((workflow, number, start, top))
    return offenders


class DiscoveryOptionParsingTests(unittest.TestCase):
    def test_reads_both_forms(self):
        self.assertEqual(discovery_options("-s tests -t . -p test_a.py -v"), ("tests", "."))
        self.assertEqual(discovery_options("-s tests/simulation -p test_a.py"),
                         ("tests/simulation", None))

    def test_accepts_long_forms(self):
        self.assertEqual(discovery_options("--start-directory tests --top-level-directory ."),
                         ("tests", "."))

    def test_accepts_long_forms_with_an_equals_sign(self):
        self.assertEqual(discovery_options("--start-directory=tests --top-level-directory=."),
                         ("tests", "."))

    def test_quoted_directories_are_read_as_directories(self):
        for source in ('-s "tests" -p "test_a.py"', "-s 'tests' -p 'test_a.py'"):
            with self.subTest(source=source):
                self.assertEqual(discovery_options(source)[0], "tests")

    def test_a_quoted_rootless_discovery_is_still_an_offender(self):
        # Leaving the quotes in the value would make `-s "tests"` compare unequal to `tests`,
        # so the quoting style alone could hide the defect this gate exists to catch.
        for source in ('-s "tests"', "-s 'tests'", "--start-directory='tests'"):
            with self.subTest(source=source):
                self.assertEqual(
                    root_package_discoveries([("w.yml", 2, *discovery_options(source))]),
                    [("w.yml", 2, "tests", None)])

    def test_positional_start_directory_is_read(self):
        self.assertEqual(discovery_options(" tests -p test_a.py"), ("tests", None))
        self.assertEqual(discovery_options(" tests/simulation"), ("tests/simulation", None))

    def test_flags_are_not_read_as_a_positional_directory(self):
        self.assertEqual(discovery_options(" -p test_a.py -v"), (None, None))

    def test_a_continued_command_is_one_discovery(self):
        lines = ["      run: |", "        python -m unittest \\",
                 "          discover -s tests -p test_a.py -v"]
        parsed = [(number, match.group(1)) for number, command in logical_lines("\n".join(lines))
                  for match in DISCOVERY.finditer(command)]
        self.assertEqual(len(parsed), 1, parsed)
        self.assertEqual(discovery_options(parsed[0][1]), ("tests", None))

    def test_an_unresolved_value_is_not_silently_accepted(self):
        # Runner substitutions cannot be measured from static workflow text. The gate must
        # classify the declaration as unusable instead of silently treating it as a safe path.
        for value in ('-s "${{ matrix.dir }}"', "-s $(ls tests)"):
            with self.subTest(value=value):
                options = discovery_options(value)
                self.assertIn(UNRESOLVED_VALUE, options)
                self.assertEqual(
                    root_package_discoveries([("w.yml", 2, *options)]),
                    [("w.yml", 2, UNRESOLVED_VALUE, None)])

    def test_shell_tail_cannot_override_discovery_options(self):
        for command, expected in (
            ("-s tests -t . && echo ok", ("tests", ".")),
            ("-s tests ; echo ok", ("tests", None)),
            ("-s tests -v 2>&1 | tee log", ("tests", None)),
            ("-s tests -t . > report.txt", ("tests", ".")),
        ):
            with self.subTest(command=command):
                self.assertEqual(discovery_options(command), expected)

    def test_relative_paths_and_positional_top_level(self):
        for command, expected in (
            ("-s ./tests -p test_a.py", ("tests", None)),
            ("-s tests/../tests/simulation", ("tests/simulation", None)),
            ("tests test_a.py .", ("tests", ".")),
            ("-p test_a.py tests", ("tests", None)),
            ("-s tests -t ./ # comment", ("tests", ".")),
            ("-stests -t.", ("tests", ".")),
        ):
            with self.subTest(command=command):
                self.assertEqual(discovery_options(command), expected)

    def test_missing_and_dynamic_directory_arguments_fail_closed(self):
        for command in (
            '-s "$GITHUB_WORKSPACE/tests"', '-s "prefix/${{ matrix.dir }}"',
            '-s `pwd`/tests', '-s ""', '-s', '-s -v', '-t', '-s tests --unknown',
        ):
            with self.subTest(command=command):
                options = discovery_options(command)
                self.assertIn(UNRESOLVED_VALUE, options)
                self.assertTrue(root_package_discoveries([("w.yml", 2, *options)]))

    def test_flags_a_missing_root(self):
        discoveries = [("w.yml", 3, "tests", None), ("w.yml", 4, "tests/simulation", None),
                       ("w.yml", 5, "tests", "."), ("w.yml", 6, "simulation/virtual-lab", None)]
        self.assertEqual(root_package_discoveries(discoveries),
                         [("w.yml", 3, "tests", None), ("w.yml", 4, "tests/simulation", None)])

    def test_directories_outside_the_tests_package_are_not_constrained(self):
        # Standalone script suites import siblings from their own directory on purpose.
        self.assertEqual(root_package_discoveries([("w.yml", 9, "simulation/virtual-lab", None)]), [])

    def test_absent_start_directory_is_reported_not_crashed(self):
        self.assertEqual(root_package_discoveries([("w.yml", 1, None, None)]), [])


class WorkflowFileParsingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, name, *lines):
        path = self.dir / name
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_a_yaml_workflow_is_scanned_like_a_yaml_free_one(self):
        for name in ("w.yml", "w.yaml"):
            with self.subTest(name=name):
                found = list(workflow_discoveries(self.write(
                    name, "jobs:", "  t:", "    steps:",
                    "      - run: python -m unittest discover -s tests -v")))
                self.assertEqual(found, [(name, 4, "tests", None)])

    def test_each_discovery_in_a_compound_command_is_checked(self):
        path = self.write("w.yml", "run: |",
                          "  python -m unittest discover -s tests -t . && python -m unittest discover -s tests/simulation")
        found = list(workflow_discoveries(path))
        self.assertEqual(found, [("w.yml", 2, "tests", "."), ("w.yml", 2, "tests/simulation", None)])
        self.assertEqual(root_package_discoveries(found), [("w.yml", 2, "tests/simulation", None)])

    def test_line_number_points_at_the_first_continued_line(self):
        path = self.write("w.yml", "run: |", "  python -m unittest discover \\",
                          "    -s tests -t . -v")
        self.assertEqual(list(workflow_discoveries(path)), [("w.yml", 2, "tests", ".")])


# A directory placed first on sys.path can hide a standard-library module behind a project
# package of the same name. `engineering.platform` is exactly such a name, and a parent process
# that already imported the real `platform` does not notice -- but `multiprocessing` spawn
# children re-import from the inherited sys.path, so only the child dies. That is the shape of
# the failure this rule prevents, and it was reached by a `sys.path.insert(0, ...)` in a test,
# not by a discovery command. The shadowable vocabulary is read from the interpreter rather than
# hand-listed, so a newly-colliding standard-library name is covered without editing this file.
STDLIB_NAMES = frozenset(sys.stdlib_module_names)


def literal_path_parts(node):
    """The trailing literal components of `expr / "a" / "b"`, unwrapped from `str(...)`."""
    while (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
           and node.func.id == "str" and len(node.args) == 1):
        node = node.args[0]
    parts = []
    while isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        right = node.right
        if isinstance(right, ast.Constant) and isinstance(right.value, str):
            parts.insert(0, right.value)
        node = node.left
    return parts


def syspath_shadow_candidates(source):
    """Yield (line, directory, shadowed names) for `sys.path.insert(0, <literal path>)`."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "insert" and len(node.args) == 2):
            continue
        index = node.args[0]
        if not (isinstance(index, ast.Constant) and index.value == 0):
            continue
        parts = literal_path_parts(node.args[1])
        if not parts:
            continue
        directory = ROOT.joinpath(*parts)
        if not directory.is_dir():
            continue
        present = {child.stem for child in directory.iterdir()}
        shadowed = sorted(present & set(STDLIB_NAMES))
        if shadowed:
            yield node.lineno, directory, shadowed


class WorkflowDiscoveryTests(unittest.TestCase):
    def test_tests_package_discoveries_run_from_the_repository_root(self):
        offenders = root_package_discoveries(list(entry_point_discoveries()))
        self.assertEqual(
            offenders, [],
            "discovering inside the tests package without -t . puts that directory on sys.path[0], "
            "where tests/platform shadows the standard library platform module")

    def test_discoveries_are_actually_observed(self):
        # Guards the assertion above against passing because the scanner matched nothing.
        found = list(entry_point_discoveries())
        self.assertGreater(len(found), 15, "no discovery commands were parsed from the entry points")

    def test_shell_entry_points_are_scanned_not_only_workflow_yaml(self):
        # The campaign script and the container entrypoint run the same commands as the
        # workflows. A rule enforced only over .github/workflows is unenforced where they
        # are actually executed.
        scripts = list(script_discoveries())
        self.assertTrue(scripts, "no shell entry point declared a discovery command")
        self.assertTrue(any(name.endswith(".sh") for name, *_ in scripts),
                        "the shell scanner matched no script")
        self.assertIn("full-python-campaign.sh", {name for name, *_ in scripts})
        self.assertIn("entrypoint.sh", {name for name, *_ in scripts})

    def test_a_reintroduced_rootless_discovery_is_found_end_to_end(self):
        # Without this, the repository assertion above could pass because the wider parsing
        # changes silently stopped matching any command at all.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "regression.yaml"
        path.write_text("jobs:\n  t:\n    steps:\n"
                        "      - run: python -m unittest discover \\\n          -s 'tests' -v\n",
                        encoding="utf-8")
        self.assertEqual(root_package_discoveries(list(workflow_discoveries(path))),
                         [("regression.yaml", 4, "tests", None)])

    def test_a_rootless_shell_discovery_is_found_end_to_end(self):
        # Same guard for the executable side: an `&&`-chained step is one discovery each.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "regression.sh"
        path.write_text("#!/usr/bin/env bash\nset -euo pipefail\n"
                        "python3 -m unittest discover -s tests -p 'test_a.py' -v &&\n"
                        "python3 -m unittest discover -s tests -t . -p 'test_b.py' -v\n",
                        encoding="utf-8")
        found = list(script_discoveries(path))
        self.assertEqual([start for _, _, start, _ in found], ["tests", "tests"])
        self.assertEqual(root_package_discoveries(found), [("regression.sh", 3, "tests", None)])

    def test_tests_is_a_package_so_root_relative_module_names_are_valid(self):
        self.assertTrue((ROOT / "tests" / "__init__.py").is_file())
        self.assertTrue((ROOT / "tests" / "platform" / "__init__.py").is_file())

    def test_stdlib_shadowing_package_would_break_a_rootless_discovery(self):
        # Documents the concrete hazard rather than an abstract preference.
        stdlib = {"platform"}
        shadowing = {path.name for path in (ROOT / "tests").iterdir() if path.is_dir()} & stdlib
        self.assertEqual(shadowing, {"platform"})

    def test_no_test_module_puts_a_stdlib_shadowing_directory_first_on_sys_path(self):
        # Only literal path components are resolved, so a computed value is not claimed to be
        # safe here; it is the quoted repository layout that can be compared with this checkout.
        offenders = []
        for path in sorted((ROOT / "tests").rglob("*.py")):
            candidates = syspath_shadow_candidates(path.read_text(encoding="utf-8"))
            for line, directory, shadowed in candidates:
                offenders.append(f"{path.relative_to(ROOT)}:{line} inserts {directory.relative_to(ROOT)}, "
                                 f"which shadows the standard library as {', '.join(shadowed)}")
        self.assertEqual(offenders, [],
                         "a spawned test child re-imports the inherited sys.path and would resolve "
                         "a project package instead of the standard library")

    def test_the_shadowing_scanner_finds_the_line_that_broke_ci_children(self):
        # Positive control: the repository assertion above must not pass because the scanner
        # stopped matching. This is the exact statement that was live in the repository.
        source = "\n".join(["from pathlib import Path", "import sys",
                            'sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "engineering"))'])
        found = list(syspath_shadow_candidates(source))
        self.assertEqual(len(found), 1, "the scanner no longer matches the hazard it was written for")
        line, directory, shadowed = found[0]
        self.assertEqual(line, 3)
        self.assertEqual(directory.relative_to(ROOT).as_posix(), "src/engineering")
        self.assertEqual(shadowed, ["platform"])

    def test_a_temporary_directory_insert_is_not_reported(self):
        # The rule is about repository layout, not about sys.path use in general: a fixture path
        # that does not shadow a standard-library name must stay silent, or the rule is noise.
        source = "\n".join(["import pathlib",
                            "sys.path.insert(0, str(pathlib.Path(tempfile.mkdtemp())))"])
        self.assertEqual(list(syspath_shadow_candidates(source)), [])


if __name__ == "__main__":
    unittest.main()
