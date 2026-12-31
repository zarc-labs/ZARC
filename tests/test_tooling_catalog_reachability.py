# SPDX-License-Identifier: Apache-2.0
"""Prove the catalog's executable flags match reality and the dispatcher reaches them.

Two defects this file exists to keep closed:

* `check_campaign_pins` was registered `executable=False` while its module
  carries a real `if __name__ == "__main__":` guard, so `zarc
  dependencies check-campaign-pins` answered "Unknown ZARC command" while CI ran
  the same gate by raw module path. `tests/test_tooling_layout.py` compared the
  catalog's shape but never compared the flag against the guard.
* the dispatcher refused every command when it was not standing in a source
  checkout, which is exactly the state an installed `zarc` console script is in.

Nothing here runs a campaign. Dispatch is proven by patching the subprocess call
and asserting the target the dispatcher asked for, so the gate is fast, offline
and side-effect free.
"""
from __future__ import annotations

import ast
from contextlib import contextmanager, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import textwrap
import unittest
from unittest.mock import patch

from engineering import cli
from engineering.tooling.catalog import ALIASES, TOOLS
from engineering.tooling.quality import check_tooling_surface as gate

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def capturing_call(return_value: int = 0):
    """Intercept the process spawn so dispatch can be proven without running it."""
    calls = []

    def fake(command, **kwargs):
        calls.append((command, kwargs))
        return return_value

    with patch.object(cli.subprocess, "call", side_effect=fake):
        yield calls


class CatalogFlagReconciliationTests(unittest.TestCase):
    """`executable` must mean "this module has a guard", in both directions."""

    def test_flag_matches_the_guard_for_every_registered_entry(self):
        for name, tool in sorted(TOOLS.items()):
            path = ROOT / "src" / (tool.module.replace(".", "/") + ".py")
            with self.subTest(entry=name):
                self.assertTrue(path.is_file(), path)
                self.assertEqual(
                    tool.executable, gate.has_main_guard(path),
                    f"{name} declares executable={tool.executable} but "
                    f"{tool.module} has a __main__ guard of "
                    f"{gate.has_main_guard(path)}")

    def test_guard_detection_reads_the_guard_not_the_filename(self):
        # Positive control on the scanner itself: a guard at module scope is
        # found, a nested `if` and a bare mention are not.
        with TemporaryDirectory() as tmp:
            real = Path(tmp) / "real.py"
            real.write_text('import sys\nif __name__ == "__main__":\n    raise SystemExit(0)\n',
                            encoding="utf-8")
            nested = Path(tmp) / "nested.py"
            nested.write_text("def main():\n    if __name__ == '__main__':\n        return 1\n",
                              encoding="utf-8")
            mentioned = Path(tmp) / "mentioned.py"
            mentioned.write_text('"""Discussion of __name__ == __main__ only."""\n',
                                 encoding="utf-8")
            self.assertTrue(gate.has_main_guard(real))
            self.assertFalse(gate.has_main_guard(nested),
                             "a guard that cannot run the module must not count")
            self.assertFalse(gate.has_main_guard(mentioned),
                             "prose must not count as an entry point")

    def test_executable_count_tracks_the_guard_census(self):
        census = gate.summary(ROOT)
        self.assertEqual(census["catalog_executable"], census["guarded_and_catalogued"],
                         "a catalogued command without a guard, or a guard without a "
                         "command, slipped past the flag reconciliation")
        self.assertGreater(census["catalog_entries"], 0)
        self.assertGreater(census["guarded_modules"], census["catalog_executable"])


class DispatcherReachabilityTests(unittest.TestCase):
    """Every genuinely executable entry is reachable through the dispatcher."""

    @staticmethod
    def command_for(name: str) -> str:
        return name.replace("_", "-")

    def test_every_executable_entry_dispatches_to_its_module(self):
        executable = {name: tool for name, tool in TOOLS.items() if tool.executable}
        self.assertTrue(executable)
        for name, tool in sorted(executable.items()):
            with self.subTest(entry=name):
                with capturing_call(0) as calls:
                    code = cli.main([tool.domain, self.command_for(name), "--dispatch-probe"])
                self.assertEqual(code, 0, f"dispatcher refused {tool.domain} {name}")
                self.assertEqual(len(calls), 1, f"{name} spawned {len(calls)} processes")
                command, kwargs = calls[0]
                self.assertEqual(command[:3], [sys.executable, "-m", tool.module])
                self.assertEqual(command[3:], ["--dispatch-probe"])
                self.assertIn("cwd", kwargs, "the dispatcher dropped the working directory")

    def test_library_entries_stay_unreachable(self):
        for name, tool in sorted(TOOLS.items()):
            if tool.executable:
                continue
            with self.subTest(entry=name):
                with capturing_call(0) as calls:
                    code = cli.main([tool.domain, self.command_for(name), "--dispatch-probe"])
                self.assertEqual(code, 2, f"{tool.module} has no guard and must not dispatch")
                self.assertEqual(calls, [])

    def test_aliases_dispatch_to_their_registered_target(self):
        for (domain, command), name in sorted(ALIASES.items()):
            with self.subTest(alias=f"{domain} {command}"):
                self.assertTrue(TOOLS[name].executable,
                                f"alias {domain} {command} points at a non-executable entry")
                with capturing_call(0) as calls:
                    code = cli.main([domain, command, "--dispatch-probe"])
                self.assertEqual(code, 0)
                self.assertEqual(calls[0][0][:3],
                                 [sys.executable, "-m", TOOLS[name].module])

    def test_the_campaign_pin_gate_is_reachable_by_the_command_line(self):
        # The reported defect, named directly: CI runs this module by path, so
        # `zarc dependencies check-campaign-pins` must reach the same thing.
        with capturing_call(0) as calls:
            code = cli.main(["dependencies", "check-campaign-pins", "--dispatch-probe"])
        self.assertEqual(code, 0, "the dispatcher still refuses check_campaign_pins")
        self.assertEqual(
            calls[0][0][:3],
            [sys.executable, "-m",
             "engineering.tooling.dependencies.check_campaign_pins"])

    def test_unregistered_command_is_still_refused(self):
        with capturing_call(0) as calls:
            self.assertEqual(cli.main(["dependencies", "not-a-real-tool", "--x"]), 2)
            self.assertEqual(cli.main(["nonsense-domain", "anything", "--x"]), 2)
        self.assertEqual(calls, [])


class InstalledSurfaceTests(unittest.TestCase):
    """The `zarc` console script must do something coherent outside a checkout."""

    @staticmethod
    def _fake_installed_root(tmp: str) -> Path:
        # Mirrors <prefix>/lib/python3.x/site-packages/engineering/cli.py: the
        # layout-derived parent exists but is not a repository.
        site = Path(tmp) / "lib" / "python3" / "site-packages" / "engineering"
        site.mkdir(parents=True)
        return site

    def test_checkout_detection_requires_both_markers(self):
        self.assertEqual(cli._resolve_root(), ("checkout", cli.ROOT))
        with TemporaryDirectory() as tmp:
            bare = Path(tmp)
            self.assertFalse(cli._is_checkout(bare), "an empty directory is not a checkout")
            (bare / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
            self.assertFalse(cli._is_checkout(bare),
                             "pyproject.toml alone must not read as the ZARC checkout")

    def test_module_commands_still_dispatch_when_installed(self):
        with TemporaryDirectory() as tmp:
            site = self._fake_installed_root(tmp)
            workspace = Path(tmp) / "workspace"
            workspace.mkdir()
            previous = os.getcwd()
            try:
                os.chdir(workspace)
                with patch.object(cli, "ROOT", site):
                    self.assertEqual(cli._resolve_root(), ("installed", workspace.resolve()))
                    with capturing_call(0) as calls:
                        code = cli.main(["dependencies", "audit", "--help"])
            finally:
                os.chdir(previous)
        self.assertEqual(code, 0, "the installed dispatcher refused a module command")
        command, kwargs = calls[0]
        self.assertEqual(command[:3], [sys.executable, "-m",
                                       "engineering.tooling.dependencies.dependency_review"])
        self.assertEqual(kwargs["cwd"], workspace)
        self.assertEqual(kwargs["env"], dict(os.environ),
                         "the installed surface must pass the ambient environment "
                         "through, not a checkout PYTHONPATH it invented")

    def test_repository_file_command_fails_with_an_actionable_message(self):
        # `requirements verify` runs a repository script no wheel ships. Outside a
        # checkout it must say what is missing and what to do, and must not spawn.
        with TemporaryDirectory() as tmp:
            site = self._fake_installed_root(tmp)
            workspace = Path(tmp) / "workspace"
            workspace.mkdir()
            previous = os.getcwd()
            try:
                os.chdir(workspace)
                with patch.object(cli, "ROOT", site):
                    with capturing_call(0) as calls:
                        with patch.object(sys, "stderr", new_callable=io.StringIO) as err:
                            code = cli.main(["requirements", "verify"])
            finally:
                os.chdir(previous)
        message = err.getvalue()
        self.assertEqual(code, 2)
        self.assertEqual(calls, [], "a missing repository file must not be spawned anyway")
        self.assertIn("needs a source checkout", message)
        self.assertIn("verify_requirements.py", message)
        self.assertIn("python -m engineering", message)

    def test_installed_checkout_only_module_refuses_without_spawning(self):
        for command in (["architecture", "verify"], ["architecture", "trace"],
                        ["publication", "verify-deployed"]):
            with self.subTest(command=command), patch.object(cli, "_resolve_root",
                    return_value=("installed", Path.cwd())), capturing_call(0) as calls:
                with patch.object(sys, "stderr", new_callable=io.StringIO) as err:
                    self.assertEqual(cli.main(command), 2)
                self.assertEqual(calls, [])
                self.assertIn("needs a source checkout", err.getvalue())

    def test_installed_catalogue_distinguishes_measured_and_checkout_only(self):
        with patch.object(cli, "_resolve_root", return_value=("installed", Path.cwd())):
            stream = io.StringIO()
            with redirect_stdout(stream):
                self.assertEqual(cli.main(["list"]), 0)
        self.assertIn("authority [installed surface measured]", stream.getvalue())
        self.assertIn("trace [source checkout required]", stream.getvalue())
        self.assertIn("audit [installed surface not verified]", stream.getvalue())

    def test_installed_version_never_attributes_unrelated_working_directory(self):
        with patch.object(cli, "_resolve_root", return_value=("installed", Path.cwd())), \
                patch.object(cli, "_product_version", return_value="6.0.0"), \
                patch.object(cli, "_source_commit") as commit:
            report = cli.version_report()
        commit.assert_not_called()
        self.assertEqual(report["source_commit"], cli.NOT_RECORDED)
        self.assertEqual(report["requirements_revision"], cli.NOT_RECORDED)

    def test_installed_surface_reaches_the_campaign_pin_gate_too(self):
        with TemporaryDirectory() as tmp:
            site = self._fake_installed_root(tmp)
            workspace = Path(tmp) / "workspace"
            workspace.mkdir()
            previous = os.getcwd()
            try:
                os.chdir(workspace)
                with patch.object(cli, "ROOT", site):
                    with capturing_call(0) as calls:
                        code = cli.main(["dependencies", "check-campaign-pins", "--dispatch-probe"])
            finally:
                os.chdir(previous)
        self.assertEqual(code, 0)
        self.assertEqual(calls[0][0][:3],
                         [sys.executable, "-m",
                          "engineering.tooling.dependencies.check_campaign_pins"])


class HelpRequestRoutingTests(unittest.TestCase):
    """A help request must never be handed to a module that parses no arguments.

    The dispatcher used to intercept `-h`/`--help` only at domain level and for three
    hard-coded command names, so the remaining executable commands whose modules build no
    `argparse` parser consumed the flag as an ordinary argument and ran the real gate: asking
    for usage could return a PASS or HOLD exit code nobody requested. Routing is now decided
    by what the target module actually declares, so a module with a parser keeps its own
    richer usage text and a module without one is answered by the dispatcher.
    """

    def test_the_population_under_this_rule_is_not_empty(self):
        # Positive control for the measurement below: without parserless commands the
        # assertion in the next test would be vacuously true.
        parserless = [name for name, tool in TOOLS.items()
                      if tool.executable and not cli._declares_argument_parser(tool.module)]
        self.assertTrue(parserless, "every catalogued module now declares a parser; "
                                    "this rule and its test should be revisited")
        self.assertNotIn("check_campaign_pins", parserless,
                         "PRD-062 gave the campaign-pin gate a real parser")

    def test_no_parserless_command_spawns_on_help(self):
        for name, tool in sorted(TOOLS.items()):
            if not tool.executable or cli._declares_argument_parser(tool.module):
                continue
            with self.subTest(command=f"{tool.domain} {name}"):
                with capturing_call(0) as calls:
                    code = cli.main([tool.domain, name.replace("_", "-"), "--help"])
                self.assertEqual([], calls, "a help request spawned the gate process")
                self.assertEqual(0, code, "a help request must not carry a gate verdict")

    def test_parserless_help_names_the_command_and_says_why(self):
        with capturing_call(0) as calls:
            stream = io.StringIO()
            with redirect_stdout(stream):
                code = cli.main(["architecture", "verify-clause-review", "-h"])
        self.assertEqual(0, code)
        self.assertEqual([], calls)
        text = stream.getvalue()
        self.assertIn("Usage: python -m engineering architecture verify-clause-review", text)
        self.assertIn("no option parser", text)

    def test_module_with_a_parser_still_answers_its_own_help(self):
        # Dropping the parser-aware branch would print dispatcher text for every command and
        # hide the real option lists; this pins the forwarding half of the rule.
        module = "engineering.tooling.verification.aggregate_verification"
        self.assertTrue(cli._declares_argument_parser(module))
        with capturing_call(0) as calls:
            code = cli.main(["verification", "aggregate-verification", "--help"])
        self.assertEqual(0, code)
        self.assertEqual([sys.executable, "-m", module, "--help"], calls[0][0][:4])

    def test_help_token_after_a_double_dash_is_data(self):
        # `-- --help` is an argument for the command, not a usage request: the dispatcher must
        # still dispatch, otherwise this rule would swallow values the gate is meant to read.
        with capturing_call(0) as calls:
            cli.main(["architecture", "verify-clause-review", "--", "--help"])
        self.assertEqual(1, len(calls), "the separator must end help interception")


class ImportTimePathPurityTests(unittest.TestCase):
    """Importing an installed module must not rewrite the consumer's ``sys.path``.

    Six catalog tools used to run a ``sys.path.insert`` unconditionally at module
    scope, so importing them from an installed wheel prepended checkout-shaped
    paths -- ``parents[4]`` of a ``site-packages`` file -- to the importer's search
    order. The repository already carries the correct shape for the same need (the
    ``check_oaif*`` tools): the mutation belongs under a script-mode guard, so it
    runs for the documented ``python src/engineering/...py`` route and never on an
    import. See audit PRD-191.
    """

    # The installed surface, read from pyproject rather than hardcoded: the same
    # include list the wheel builds from (docs/guides/python-packaging-boundary.md).
    @staticmethod
    def _installed_roots():
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        block = re.search(r"^\[tool\.setuptools\.packages\.find\]\n(.*?)(?=^\[|\Z)",
                          text, re.M | re.S)
        assert block is not None, "pyproject.toml lost its package discovery table"
        patterns = ast.literal_eval(re.search(r"include = (\[.*?\])", block.group(1),
                                              re.S).group(1))
        roots = []
        for pattern in patterns:
            name = pattern.rstrip("*")
            if (ROOT / "src" / name).is_dir():
                roots.append(f"src/{name}")
        assert roots, "the include list resolved to no source root"
        return roots

    @classmethod
    def _mutations(cls):
        """Every module-level ``sys.path`` mutation in the installed surface.

        Returns ``(path, line, guarded)`` triples. A statement inside a function or
        class body is not import-time behaviour and is skipped; a statement under a
        module-level condition naming ``__package__`` or ``__name__`` runs only on
        the script route, so it is recorded as guarded.
        """
        tracked = subprocess.run(["git", "ls-files", "--", *cls._installed_roots()],
                                 cwd=ROOT, check=True, capture_output=True,
                                 text=True).stdout
        found = []

        def path_call(node):
            func = getattr(node, "func", None)
            return (isinstance(node, ast.Call) and isinstance(func, ast.Attribute)
                    and func.attr in ("insert", "append") and isinstance(func.value, ast.Attribute)
                    and isinstance(func.value.value, ast.Name)
                    and func.value.value.id == "sys" and func.value.attr == "path")

        def walk(node, guarded):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                if isinstance(child, ast.If):
                    test = ast.unparse(child.test)
                    walk(child, guarded or "__package__" in test or "__name__" in test)
                    continue
                if path_call(child):
                    found.append((child, guarded))
                walk(child, guarded)

        results = []
        for name in sorted(line for line in tracked.splitlines() if line.endswith(".py")):
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
            found.clear()
            walk(tree, False)
            results.extend((name, node.lineno, guarded) for node, guarded in found)
        return results

    def test_installed_surface_has_no_unguarded_sys_path_mutation(self):
        breaches = sorted(f"{name}:{line}"
                          for name, line, guarded in self._mutations() if not guarded)
        self.assertEqual(breaches, [],
                         "these installed modules mutate the importer's sys.path at import "
                         "time: " + ", ".join(breaches))

    def test_mutating_modules_keep_a_script_route_fallback(self):
        """The repair moved the mutation behind a guard; it did not delete the script route."""
        mutating = {name for name, _, guarded in self._mutations() if guarded}
        self.assertTrue(mutating, "no installed module may reach the direct-script route")
        for name in sorted(mutating):
            with self.subTest(module=name):
                self.assertTrue((ROOT / name).is_file())
                source = (ROOT / name).read_text(encoding="utf-8")
                self.assertTrue(re.search(r'if\s+__name__\s*==\s*["\']__main__["\']', source),
                                f"{name} carries a script-mode sys.path guard but no __main__ "
                                "guard, so the fallback branch is unreachable")

    def test_importing_the_mutating_modules_leaves_sys_path_untouched(self):
        """Fresh interpreter, ambient PYTHONPATH cleared, one import per module."""
        mutating = sorted({name.replace("/", ".")[:-3]
                           for name, _, _ in self._mutations()})
        self.assertTrue(mutating)
        child = textwrap.dedent(
            """
            import importlib, json, sys
            report = []
            for name in json.loads(sys.argv[1]):
                before = list(sys.path)
                try:
                    importlib.import_module(name)
                    status = "imported"
                except Exception as error:  # reported, never swallowed
                    status = f"{type(error).__name__}: {error}"
                report.append([name, status,
                               [entry for entry in sys.path if entry not in before]])
            print(json.dumps(report))
            """)
        environment = dict(os.environ)
        environment.pop("PYTHONPATH", None)
        environment["PYTHONPATH"] = str(ROOT / "src")
        run = subprocess.run([sys.executable, "-c", child, json.dumps(mutating)],
                             cwd=ROOT, env=environment, check=True,
                             capture_output=True, text=True)
        rows = json.loads(run.stdout)
        self.assertEqual(len(rows), len(mutating), "a module was skipped by the child")
        for name, status, added in rows:
            with self.subTest(module=name):
                self.assertEqual(status, "imported",
                                 f"{name} does not import as a package module")
                self.assertEqual(added, [],
                                 f"importing {name} inserted {added} into sys.path")


class GateModuleIsSelfConsistentTests(unittest.TestCase):
    """The gates added with this change are themselves catalogued and attributed."""

    def test_quality_package_modules_are_registered_and_attributed(self):
        for name in ("check_tooling_surface", "measure_coverage"):
            with self.subTest(entry=name):
                self.assertIn(name, TOOLS)
                self.assertTrue(TOOLS[name].executable)
                path = ROOT / "src" / (TOOLS[name].module.replace(".", "/") + ".py")
                self.assertTrue(path.is_file())
                lines = path.read_text(encoding="utf-8").splitlines()
                self.assertEqual(lines[0], "# SPDX-License-Identifier: Apache-2.0")
                tree = ast.parse("\n".join(lines))
                self.assertIsInstance(tree.body[0], ast.Expr,
                                      "a gate module must open with a docstring")
                self.assertTrue(ast.get_docstring(tree).strip())
                self.assertTrue(gate.has_main_guard(path))


class DocumentedCommandCurrencyTests(unittest.TestCase):
    """A command a tracked file tells a human to run must actually run, or be retired on record.

    This file already proves the catalog is internally consistent: flags match guards, aliases
    reach their targets. It never checked the other direction -- that the commands *written down*
    in docs, guides, workflows and module docstrings are the commands the catalog serves. That
    gap is how `zarc architecture zonal-deployment-record` could tell an operator its own next
    step while the dispatcher refused it, and how a 2026-12-19 governance record could still
    publish a `check_command` for a tool deleted at `e93bdceb` with every gate green.

    Resolution goes through `cli.main`, not a re-derived copy of its lookup rule, because a test
    that reimplements the dispatcher drifts from it. The first draft of this gate did exactly
    that and reported two false findings: it missed the `requirements verify` special case and it
    truncated every verb at the first underscore, turning `oaif automotive_stack` into a
    nonexistent `oaif automotive`.
    """

    SCAN_SUFFIXES = (".py", ".md", ".yml", ".yaml", ".json", ".sh", ".txt", ".mjs")
    # tests/fixtures/** is excluded on purpose: a fixture's provenance fields are data under test,
    # and the register names each fixture-side dead citation in its scope note instead of skipping
    # it silently.
    VERB_RE = re.compile(r"python3? -m engineering ([a-z_]+) ([a-z][a-z0-9_-]+)")
    # The installed console script reaches the same dispatcher (`zarc = engineering.cli:main` in
    # pyproject.toml), yet this gate only ever looked at the `python -m` spelling. A command
    # advertised *only* as `zarc <domain> <verb>` was therefore invisible: retiring its tool would
    # have left an unretired dead citation on the page with every check green.
    # Two deliberate constraints, both measured rather than assumed:
    #   * the domain group is the live domain set, not `[a-z]+`. A permissive group harvests prose:
    #     docs/governance/oaif-single-contract-era-purge-zarc-2026-12-27.md:14 contains the quoted
    #     goal "make zarc and zarc studio working with latest OAIF main", in which a loose pattern
    #     reads the two words after the second "zarc" as a domain and a verb. That is not a command
    #     and must not become a finding, so this pattern cannot be widened to an open domain class.
    #   * the citation must be delimited as a command: inside a Markdown code span, or at the start
    #     of a `run:`/shell-prompt line. Every console citation in this tree today is backtick- or
    #     run:-delimited; the prose occurrence above is the one that is not, and it is the one the
    #     constraint exists to exclude. Command text left in ordinary prose is still unserved by
    #     this gate and is a known limit of the register, not a pass.
    CONSOLE_DOMAINS = "|".join(sorted({tool.domain for tool in TOOLS.values()}))
    CONSOLE_RE = re.compile(
        rf"(?:(?<=`)|^\s*(?:-\s+)?run:\s+|^\s*\$\s+)zarc ({CONSOLE_DOMAINS}) ([a-z][a-z0-9_-]+)",
        re.MULTILINE)
    MODULE_RE = re.compile(r"python3? -m (engineering(?:\.[a-z_][a-z0-9_]*)+)")
    SELF_KEYS = ("generated_by", "instrument")

    @classmethod
    def setUpClass(cls):
        listing = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                                 text=True, encoding="utf-8")
        assert listing.returncode == 0, "git ls-files failed; the scan below would pass on nothing"
        cls.sources = {}
        for name in listing.stdout.split("\n"):
            if not name or not name.endswith(cls.SCAN_SUFFIXES):
                continue
            if name.startswith("tests/fixtures/"):
                continue
            try:
                cls.sources[name] = (ROOT / name).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
        cls.verbs = {}
        cls.modules = {}
        for name, text in cls.sources.items():
            if name == "docs/governance/retired-tooling-citations.json":
                continue  # the register must not certify itself
            for match in cls.VERB_RE.finditer(text):
                cls.verbs.setdefault(match.group(0), set()).add(name)
            for match in cls.CONSOLE_RE.finditer(text):
                # Normalised to the module spelling, so resolution, the retirement key form and the
                # register's found_in comparison keep exactly one spelling per command and a page
                # that shows both forms does not count as two citations.
                citation = f"python -m engineering {match.group(1)} {match.group(2)}"
                cls.verbs.setdefault(citation, set()).add(name)
            for match in cls.MODULE_RE.finditer(text):
                cls.modules.setdefault(match.group(1), set()).add(name)
        cls.retired = json.loads(
            (ROOT / "docs/governance/retired-tooling-citations.json").read_text(encoding="utf-8"))
        cls.entries = {row["citation"]: row for row in cls.retired["entries"]}
        assert len(cls.verbs) >= 40, f"verb scan collapsed to {len(cls.verbs)}; not a real scan"
        assert cls.entries, "the retirement register is empty"

    def _resolve_verb(self, citation):
        match = self.VERB_RE.fullmatch(citation)
        self.assertIsNotNone(match, f"not a recognized command form: {citation!r}")
        domain, verb = match.group(1), match.group(2)
        with patch.object(cli.subprocess, "call", side_effect=lambda *a, **k: 0):
            with patch.object(sys, "stderr", new_callable=io.StringIO):
                return cli.main([domain, verb, "--dispatch-probe"]) == 0

    def _resolve_module(self, module):
        # `src/` is the import root, so the leading `engineering` package is part of the path.
        # Dropping it here once made every live module look dead, which is the difference between
        # a gate and a noise machine.
        base = ROOT / "src" / Path(*module.split("."))
        return base.with_suffix(".py").is_file() or (base / "__init__.py").is_file()

    def test_documented_verbs_resolve_or_are_retired_on_record(self):
        unexplained = []
        for citation, files in sorted(self.verbs.items()):
            if self._resolve_verb(citation):
                continue
            entry = self.entries.get(self._verb_key(citation))
            if entry is None or entry["kind"] != "verb" or files != set(entry["found_in"]):
                unexplained.append((citation, sorted(files)))
        self.assertEqual(unexplained, [],
                         f"documented commands no one can run: {unexplained}")

    def test_documented_module_targets_exist_or_are_retired_on_record(self):
        unexplained = []
        for module, files in sorted(self.modules.items()):
            if self._resolve_module(module):
                continue
            entry = self.entries.get(module)
            if entry is None or entry["kind"] != "module" or files != set(entry["found_in"]):
                unexplained.append((module, sorted(files)))
        self.assertEqual(unexplained, [],
                         f"`python -m` citations naming a module that is not on disk: {unexplained}")

    def test_self_describing_record_paths_resolve_or_are_retired(self):
        unexplained = []
        for name, text in self.sources.items():
            if not name.startswith("docs/") or not name.endswith(".json"):
                continue
            try:
                record = json.loads(text)
            except json.JSONDecodeError:
                continue
            if not isinstance(record, dict):
                continue
            for key in self.SELF_KEYS:
                value = record.get(key)
                if not (isinstance(value, str) and value.startswith("src/")
                        and value.endswith(".py")):
                    continue
                if (ROOT / value).is_file():
                    continue
                entry = self.entries.get(value)
                if entry is None or entry["kind"] != "path" or name not in entry["found_in"]:
                    unexplained.append((name, key, value))
        self.assertEqual(unexplained, [],
                         f"records attributing themselves to a deleted file: {unexplained}")

    def _verb_key(self, citation):
        match = self.VERB_RE.fullmatch(citation)
        return f"{match.group(1)} {match.group(2)}"

    def test_register_holds_no_entry_that_no_longer_describes_a_citation(self):
        stale = []
        for citation, entry in sorted(self.entries.items()):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry["recorded"]):
                stale.append((citation, "recorded is not an ISO date"))
            if not re.fullmatch(r"[0-9a-f]{8,40}", entry["retired_at_commit"]):
                stale.append((citation, "retired_at_commit is not a commit id"))
            if not entry.get("does_not_re_establish"):
                stale.append((citation, "an entry must say what it does NOT re-establish"))
            if not entry["found_in"]:
                stale.append((citation, "found_in is empty"))
            for name in entry["found_in"]:
                text = self.sources.get(name)
                if text is None:
                    stale.append((citation, f"{name} is not a scanned tracked file"))
                    continue
                needle = citation if entry["kind"] in ("module", "path") else self._needle(citation)
                if needle not in text:
                    stale.append((citation, f"{name} no longer carries the citation"))
        self.assertEqual(stale, [], f"retirement entries that outlived their subject: {stale}")

    def _needle(self, verb_key):
        domain, verb = verb_key.split(" ", 1)
        return f"engineering {domain} {verb}"

    def test_a_declared_successor_itself_resolves(self):
        broken = []
        for citation, entry in sorted(self.entries.items()):
            successor = entry.get("successor")
            if successor is None:
                continue
            if successor.startswith("engineering."):
                ok = self._resolve_module(successor)
            else:
                ok = self._resolve_verb(f"python -m engineering {successor}")
            if not ok:
                broken.append((citation, successor))
        self.assertEqual(broken, [], f"retirement entries vouching for a dead successor: {broken}")

    def test_the_gate_refuses_an_unretired_dead_command(self):
        # Mutation case: prove the scan can go red. A verb nobody documented and nobody retired
        # must be reported, otherwise the checks above are grading an empty set.
        # Assembled at runtime on purpose: writing the literal command form in this file would
        # make this test file itself a documented citation the gate then refuses, which the first
        # run of this class did to itself.
        citation = "python -m engineering " + " ".join(("verification", "no-such-verb-9f2"))
        self.assertFalse(self._resolve_verb(citation),
                         "the dispatcher accepted a verb that does not exist")
        self.assertNotIn("verification no-such-verb-9f2", self.entries)
        self.assertFalse(self._resolve_module("engineering.tooling.verification.no_such_module_9f2"))
        # The console arm gets the same proof, or widening the scan would be an untested claim.
        # Assembled at runtime for the reason this file already states: a literal delimited command
        # here would make this test file a dead citation that the very check below then refuses.
        console = "`zarc " + " ".join(("verification", "no-such-verb-9f3")) + "`"
        found = self.CONSOLE_RE.search(console)
        self.assertIsNotNone(found, "the delimited console form is no longer recognised")
        normalised = f"python -m engineering {found.group(1)} {found.group(2)}"
        self.assertFalse(self._resolve_verb(normalised),
                         "the dispatcher accepted a console-form verb that does not exist")
        self.assertNotIn("verification no-such-verb-9f3", self.entries)

    def test_the_zonal_deployment_record_verb_reaches_its_tool(self):
        # The defect this change closed, named directly: the module docstring, both refusal strings
        # and docs/architecture/zonal/README.md all print this verb as the operator's next step.
        with capturing_call(0) as calls:
            code = cli.main(["architecture", "zonal-deployment-record", "--dispatch-probe"])
        self.assertEqual(code, 0, "the documented verb is still refused by the dispatcher")
        self.assertEqual(calls[0][0][:3],
                         [sys.executable, "-m",
                          "engineering.tooling.architecture.export_zonal_deployment"])


if __name__ == "__main__":
    unittest.main()
