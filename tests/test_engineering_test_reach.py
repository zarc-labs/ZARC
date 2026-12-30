# SPDX-License-Identifier: Apache-2.0
"""Reach gate: refuse a tracked src/engineering module that no test can reach.

Why this gate exists (measured at b9269c6a261, 2026-12-30): an AST-plus-textual census
over the tracked tree found 575 regular modules under `src/engineering/**/*.py` (plus
20 package `__init__.py` initializers) against 713 tracked test files, and exactly two
of the 575 were reached by no test at all under any predicate -- neither imported nor
mentioned by module stem nor invoked by `-m <module>` string. Both have their own test
modules now; this file is the ratchet that keeps that state, in the ledger style of
`tests/test_tooling_layout.py` and `tests/test_module_size_ledger.py`: the measured
figures are asserted here so the next untested addition fails by *name*.

The predicate (deliberately the permissive union, so the gate cannot be satisfied by
renaming imports): a module `src/engineering/a/b.py` is *reached* when any tracked test
file (basename starting with `test`, `.py`)
  * imports it -- `import engineering.a.b`, or `from engineering.a import b` resolving
    `pkg.name` against the real module set (AST-checked, level-0 only; a relative
    import inside the tests tree can never land in `src/engineering`, so nothing is
    lost), or
  * contains the module stem as a bare word token -- which is what counts the
    `-m <module>` subprocess invocations and the fixture path strings that name it.

Honesty rule enforced below: this gate file is excluded from the text corpus, because
its own docstring names would otherwise make modules textually "reached" by the very
file that measures reach -- that would be theatre, not coverage. Exemptions are data,
each one re-proved structurally on every run, not trusted from the comment.
"""
from pathlib import Path
import ast
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
SELF = Path(__file__).resolve()
SRC_PREFIX = "src/engineering/"
WORD_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# Exemptions: tracked entry-point shims that define no importable surface. Each is
# re-proved on every run by test_exemptions_are_pure_entry_shims -- the file must have
# no def/class statements, must import exactly the package's own `cli.main` relative,
# and its delegation target must itself be reached. Widening this dict can therefore
# only hide a two-line `python -m` stub, never a module with logic.
EXEMPTIONS = {
    "src/engineering/__main__.py": (
        "python -m engineering shim: body is `from .cli import main` plus "
        "`raise SystemExit(main())` under the `__main__` guard; it defines no "
        "function or class and the delegated engineering.cli is reached by tests"),
    "src/engineering/local_exchange/__main__.py": (
        "python -m engineering.local_exchange shim: same two-statement body delegating "
        "to engineering.local_exchange.cli, which is reached by tests"),
}

# Package initializers are excluded by rule, and the rule is asserted: only files
# named `__init__.py` may be skipped this way. Any import of a submodule in a package
# executes its initializer, so an initializer is never independently unreachable, and
# a stem-text predicate on "__init__" would trivially self-satisfy across the tree.

# Measured floors (2026-12-30, this tree). Floors, not equalities: they must never be
# lowered, and a module count that shrinks by deleting sources must be reviewed here.
MEASURED_MODULE_FLOOR = 573       # 575 regular modules minus the 2 shim exemptions
MEASURED_TEST_FILE_FLOOR = 715    # tracked test files minus this gate file itself

_CENSUS = {}


def census():
    """Compute the whole reach census once per process (cheap: git + parse, ~2 s warm)."""
    if _CENSUS:
        return _CENSUS
    tracked = subprocess.run(["git", "ls-files"], cwd=str(ROOT), capture_output=True,
                             text=True, timeout=120, check=True).stdout.splitlines()
    tracked_set = set(tracked)
    module_paths = sorted(
        t for t in tracked_set
        if t.startswith(SRC_PREFIX) and t.endswith(".py")
        and Path(t).name != "__init__.py" and t not in EXEMPTIONS)
    dotted = {p[len("src/"):-3].replace("/", "."): p for p in module_paths}
    test_paths = sorted(
        t for t in tracked_set
        if t.endswith(".py") and Path(t).name.startswith("test")
        and (ROOT / t).resolve() != SELF)
    words, imported, broken = set(), set(), []
    for test in test_paths:
        text = (ROOT / test).read_text(encoding="utf-8", errors="replace")
        words.update(WORD_TOKEN.findall(text))
        try:
            tree = ast.parse(text, filename=test)
        except SyntaxError:
            broken.append(test)
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in dotted:
                        imported.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                if node.module in dotted:
                    imported.add(node.module)
                for alias in node.names:
                    if f"{node.module}.{alias.name}" in dotted:
                        imported.add(f"{node.module}.{alias.name}")
    reached = imported | {m for m in dotted if m.rsplit(".", 1)[-1] in words}
    _CENSUS.update(tracked=tracked_set, dotted=dotted, imported=imported,
                   unreached=sorted(set(dotted) - reached), broken=broken,
                   module_count=len(dotted), test_count=len(test_paths))
    return _CENSUS


class EngineeringTestReachTests(unittest.TestCase):
    def test_every_tracked_test_file_parses(self):
        # An unparsable test file silently drops every import it carried from the
        # census; the predicate is only sound if the corpus is AST-readable.
        self.assertEqual(census()["broken"], [], "unparsable tracked test file")

    def test_zero_engineering_modules_are_reached_by_no_test(self):
        unreached = census()["unreached"]
        names = [census()["dotted"][m] for m in unreached]
        self.assertEqual(names, [],
                         f"{len(names)} src/engineering module(s) reached by no test: "
                         f"{names} -- add a test module (or, with a structural proof, "
                         f"an exemption entry and see the docstring honesty rules)")

    def test_measured_census_floors_hold(self):
        figures = census()
        self.assertGreaterEqual(figures["module_count"], MEASURED_MODULE_FLOOR,
                                "engineering module census shrank: a deletion must be "
                                "reviewed against this floor, never absorbed silently")
        self.assertGreaterEqual(figures["test_count"], MEASURED_TEST_FILE_FLOOR,
                                "test corpus shrank below the measured floor")

    def test_the_two_measured_holes_are_closed_by_imports_not_mentions(self):
        # The historical holes (module_forward, replay_schema -- named here only via
        # the import predicate, and this file is excluded from the text corpus, so a
        # future deletion of their test modules turns this red by name).
        for module in ("engineering.tooling.module_forward",
                       "engineering.local_exchange.replay_schema"):
            with self.subTest(module=module):
                self.assertIn(module, census()["imported"],
                              f"{module} is no longer imported by any tracked test file")

    def test_exemptions_are_pure_entry_shims_delegating_to_reached_code(self):
        figures = census()
        for path, reason in EXEMPTIONS.items():
            with self.subTest(path=path):
                self.assertTrue(reason)
                self.assertIn(path, figures["tracked"], f"{path} is no longer tracked")
                self.assertTrue(path.endswith("__main__.py"),
                                "only python -m entry shims may be exempt")
                tree = ast.parse((ROOT / path).read_text(encoding="utf-8"), filename=path)
                defs = [n for n in ast.walk(tree)
                        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef,
                                          ast.ClassDef, ast.Lambda))]
                self.assertEqual(defs, [],
                                 f"{path} gained a def/class: an entry shim with logic "
                                 f"is an independently testable surface -- remove the exemption")
                imports = [n for n in tree.body if isinstance(n, ast.ImportFrom)]
                self.assertEqual([(n.level, n.module) for n in imports], [(1, "cli")],
                                 f"{path} must stay a pure relative delegate to .cli")
                guards = [n for n in tree.body if isinstance(n, ast.If)]
                self.assertEqual(len(guards), 1,
                                 f"{path} must carry exactly the __main__ guard")
                parent = ".".join(path[: -len("/__main__.py")].split("/")[1:])
                unreached_here = set(figures["unreached"])
                self.assertNotIn(f"{parent}.cli", unreached_here,
                                 f"{path} delegates to {parent}.cli, which is itself "
                                 f"reached by no test -- the shim cannot launder a hole")

    # Measured 2026-12-30: exactly these package initializers carry callables, i.e.
    # real logic rather than re-exports. They stay outside the per-module census (any
    # import of their package executes them, and their packages' submodule census is
    # fully reached -- asserted below), but the set is pinned so a third initializer
    # cannot quietly acquire logic under the cover of the rule.
    LOGIC_INITIALIZERS = {
        "src/engineering/tooling/__init__.py":
            "run_bounded/output_bounded process helpers, exercised by "
            "tests/test_tooling_layout.py::BoundedProcessTests",
        "src/engineering/local_exchange/__init__.py":
            "package facade functions, executed by every tracked test that imports any "
            "engineering.local_exchange submodule (tests/local_exchange/test_*.py)",
    }

    def test_only_init_files_are_skipped_by_the_initializer_rule(self):
        figures = census()
        skipped = [t for t in figures["tracked"]
                   if t.startswith(SRC_PREFIX) and t.endswith(".py")
                   and Path(t).name == "__init__.py"]
        self.assertTrue(all(Path(p).name == "__init__.py" for p in skipped))
        # Positive control: the rule really sees the package initializers, and none of
        # them hides new logic behind the skip.
        self.assertGreaterEqual(len(skipped), 20, "package initializer census shrank")
        with_callables = set()
        for path in skipped:
            tree = ast.parse((ROOT / path).read_text(encoding="utf-8"), filename=path)
            if any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                   for n in tree.body):
                with_callables.add(path)
        self.assertEqual(with_callables, set(self.LOGIC_INITIALIZERS),
                         "the set of initializers defining callables moved: re-measure "
                         "and re-justify, do not widen the skip silently")
        for path in sorted(with_callables):
            package = path[len("src/"):-len("/__init__.py")].replace("/", ".")
            own = [m for m in figures["dotted"] if m.startswith(package + ".")]
            self.assertTrue(own, f"{path} has no sibling modules to execute it through")
            self.assertFalse([m for m in own if m in figures["unreached"]],
                             f"{path} is reached only via unreachable siblings")


if __name__ == "__main__":
    unittest.main()
