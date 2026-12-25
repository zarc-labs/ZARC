# SPDX-License-Identifier: Apache-2.0
"""Check tool inventory and the unified command routing without running campaigns."""
import ast
import collections
import importlib
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest
from unittest.mock import patch

from engineering import cli
from engineering.tooling import (DEFAULT_PROCESS_TIMEOUT_SECONDS, output_bounded, run_bounded)
from engineering.tooling.catalog import ALIASES, TOOLS

ROOT = Path(__file__).resolve().parents[1]

# Cached view of the one subprocess-site walk `BoundedProcessTests.process_census` performs.
# The walk parses every module under `src/engineering`, and four tests in that class read
# different views of it, so the result is held for the life of the process. The tree does not
# move underneath a test session; each reader gets its own copy of the counters.
_PROCESS_CENSUS = {}


class ToolingLayoutTests(unittest.TestCase):
    def test_inventory(self):
        names = {path.stem for path in (ROOT / "src/engineering/tooling").glob("*/*.py")
                 if path.name != "__init__.py"}
        names.update(path.stem for path in (ROOT / "src/engineering/pipeline").glob("*.py")
                     if path.name != "__init__.py")
        # The public command name may differ from its implementation module.
        # Inventory physical modules, including explicitly registered helpers,
        # rather than assuming command keys are filenames.
        modules = {tool.module.rsplit(".", 1)[-1] for tool in TOOLS.values()}
        helpers = {"generate_implementation_register"}
        self.assertEqual(names, modules | helpers)
        self.assertTrue(helpers.isdisjoint(modules))
        self.assertEqual(TOOLS["generate_implementation_register"].module,
                         "engineering.pipeline.implementation_register_cli")
        self.assertEqual(len({tool.module for tool in TOOLS.values()}), len(TOOLS))
        self.assertFalse((ROOT / "tools").exists(), "Standalone tools directory must not return")
        for tool in TOOLS.values():
            path = ROOT / "src" / (tool.module.replace(".", "/") + ".py")
            self.assertTrue(path.is_file(), path)
            self.assertNotIn("Compatibility entry point", path.read_text(encoding="utf-8"))
        for (domain, _), name in ALIASES.items():
            self.assertEqual(TOOLS[name].domain, domain)
            self.assertTrue(TOOLS[name].executable)

    def test_current_ci_modules_import(self):
        for name in ("dependency_review", "collect_vhl_evidence", "verify_binary_identity",
                     "generate_build_manifest", "trace_vhl_verification",
                     "validate_vhl_inventory", "vhl_orchestrator",
                     "check_oaif_consumer_review", "check_oaif_governed_history",
                     "check_oaif_numeric", "oaif_governed_history", "oaif_provider_graph_native"):
            with self.subTest(name=name):
                self.assertEqual(importlib.import_module(TOOLS[name].module).__name__,
                                 TOOLS[name].module)

    def test_no_legacy_imports_or_script_references(self):
        retired_names = set(TOOLS)
        retired_literals = {f"tools.{name}" for name in retired_names}
        retired_literals.update(f"tools/{name}.py" for name in retired_names)
        violations = []
        for directory in ("src", "tests", "simulation", "docs"):
            for path in (ROOT / directory).rglob("*.py"):
                source = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
                for node in ast.walk(source):
                    modules = []
                    if isinstance(node, ast.Import):
                        modules = [alias.name for alias in node.names]
                    elif isinstance(node, ast.ImportFrom) and node.level == 0:
                        modules = [node.module or ""]
                    for module in modules:
                        if module == "tools" or module.startswith("tools.") or module in retired_names:
                            violations.append(f"{path.relative_to(ROOT)}:{node.lineno}: {module}")
                    if isinstance(node, ast.Constant) and isinstance(node.value, str):
                        if node.value in retired_literals:
                            violations.append(f"{path.relative_to(ROOT)}:{node.lineno}: {node.value}")
        self.assertEqual(violations, [], "Legacy tool import or executable path found")

    def test_command_routes_and_exit_code(self):
        with patch.object(cli, "_execute", return_value=7) as execute:
            self.assertEqual(cli.main(["dependencies", "audit", "--help"]), 7)
            execute.assert_called_once_with(
                ["-m", "engineering.tooling.dependencies.dependency_review"], ["--help"])
        with patch.object(cli, "_execute", return_value=3) as execute:
            self.assertEqual(cli.main(["requirements", "verify"]), 3)
            execute.assert_called_once_with([str(ROOT / "docs/verify_requirements.py")], [])
        with patch.object(cli, "_execute", return_value=0) as execute:
            self.assertEqual(cli.main(["verification", "check-oaif-consumer-review", "--help"]), 0)
            execute.assert_called_once_with(
                ["-m", "engineering.tooling.verification.check_oaif_consumer_review"], ["--help"])
        with patch.object(cli, "_execute", return_value=0) as execute:
            self.assertEqual(cli.main(["verification", "migration-references", "--help"]), 0)
            execute.assert_called_once_with(
                ["-m", "engineering.tooling.verification.migration_references"], ["--help"])
        with patch.object(cli, "_execute") as execute:
            self.assertEqual(cli.main(["verification", "oaif-governed-history"]), 2)
            self.assertEqual(cli.main(["verification", "oaif-provider-graph-native"]), 2)
            self.assertEqual(cli.main(["verification", "acceptance-verdict"]), 2)
            self.assertEqual(cli.main(["bogus", "run"]), 2)
            execute.assert_not_called()



class BoundedProcessTests(unittest.TestCase):
    """Every external process a gate starts has to be bounded [PRD-333].

    `engineering.tooling.run_bounded` / `output_bounded` supply a positive default timeout and
    refuse `timeout=None`; the two tooling files the finding names use them
    (`tooling/governance/baseline_approval.py` 6 sites, `tooling/verification/oaif_vendor.py` 4).
    The two simulation files carry the same bound at their own call site
    (`simulation/ecu_coverage.py` 4, `simulation/ecu_resources.py` 4) because
    `docs/architecture/package-layering.json` admits no `simulation -> tooling` edge while
    `tooling -> simulation` exists: importing the helper there would create a mutual pair the
    model has not acknowledged, so the wrapper is not available to that package. 18 sites total.
    The remaining direct sites are recorded below as measured debt: the ledger is asserted to
    be *exactly* the unguarded set, so a new direct `subprocess.run/check_output/check_call/
    call` without a timeout fails here, and so does quietly closing one without removing its
    row. `tooling/__init__.py` is excluded because it is the wrapper that injects the keyword.

    Census, measured by the single AST walk in `process_census` over src/engineering (the same
    keyword test as below, and the only source any figure in this paragraph comes from):
    at `origin/main` 27994bcd the package has 160 `run/Popen/check_output/check_call` sites of
    which 102 pass no timeout — the figures the finding quotes reproduce exactly. That pair is a
    citation at another revision and cannot be re-derived from this tree, so it stays prose and is
    not pinned below. Top unguarded files there are baseline_approval 6, ecu_coverage 4,
    ecu_resources 4, oaif_vendor 4, matching the named set.
    Census at this revision: 141 `run`-family sites, 67 bounded, 74 unguarded in 49 files.

    `Popen` takes no `timeout=` keyword, so a started child is bounded at its teardown instead.
    The `STREAMING` ledger enumerates those 9 `Popen` sites exactly, for the same reason: a new
    long-lived child must be reviewed here. Each row's bound was read at the call site.

    The current-tree figures above are no longer restatements.
    `test_the_prose_census_matches_the_walk` reads them back out of this docstring and compares
    each one to the same walk the two ledgers are asserted against, so a sentence that stops
    describing the tree fails instead of reading true. Reproduce with
    `PYTHONPATH=src:. python -m unittest tests.test_tooling_layout.BoundedProcessTests`.
    """

    CALLS = {"run", "check_output", "check_call", "call"}
    WRAPPER = "tooling/__init__.py"
    MIGRATED = (
        "tooling/governance/baseline_approval.py",
        "tooling/verification/oaif_vendor.py",
        # Bounded at the merge of fixw/zarc.mixed: its three read-only git probes now go
        # through engineering.tooling.run_bounded, and a timeout keeps the finding it already
        # reported rather than turning an unanswered question into a pass.
        "tooling/verification/check_verification_commit_pins.py",
        "simulation/ecu_coverage.py",
        "simulation/ecu_resources.py",
    )
    UNGUARDED = {
        "cli.py": 1,
        "local_exchange/studio_project.py": 2,
        "local_exchange/studio_review.py": 1,
        "pipeline/generate_implementation_register.py": 1,
        "pipeline/generate_independent_review_pack.py": 3,
        "pipeline/record_unit_execution.py": 2,
        "simulation/native_networks.py": 1,
        "tooling/architecture/check_detailed_design_trace.py": 3,
        "tooling/architecture/gen_architecture_traceability.py": 1,
        "tooling/architecture/package_layering.py": 1,
        "tooling/dependencies/export_native_workspace_sbom.py": 1,
        "tooling/dependencies/report_native_dependency_cycles.py": 1,
        "tooling/dependencies/report_python_dependency_cycles.py": 1,
        "tooling/dependencies/run_commonapi_qualification.py": 1,
        "tooling/evidence/collect_vhl_evidence.py": 1,
        "tooling/evidence/configuration_snapshot.py": 1,
        "tooling/evidence/execution_evidence.py": 1,
        "tooling/evidence/execution_ledger.py": 1,
        "tooling/evidence/generate_build_manifest.py": 1,
        "tooling/evidence/native_evidence.py": 1,
        "tooling/evidence/quality_measurements.py": 1,
        "tooling/evidence/verdict_surface.py": 1,
        "tooling/evidence/verify_binary_identity.py": 2,
        "tooling/governance/ownership_registry.py": 3,
        "tooling/governance/reconcile_master_task_register.py": 3,
        "tooling/governance/review_register.py": 1,
        "tooling/pipeline/assess_implementation.py": 3,
        "tooling/pipeline/merge_assessment_batches.py": 1,
        "tooling/pipeline/reconcile_assessment_identities.py": 1,
        "tooling/pipeline/reconcile_assessment_pins.py": 1,
        "tooling/pipeline/reconcile_h0.py": 3,
        "tooling/pipeline/source_discovery_inventory.py": 2,
        "tooling/pipeline/verify_assessment_pins.py": 3,
        "tooling/publication/check_terminology.py": 1,
        "tooling/publication/verify_review_inventory.py": 2,
        "tooling/requirements/generate_validation_plan.py": 2,
        "tooling/simulation/simulation_evidence_claims.py": 2,
        "tooling/simulation/vhl_orchestrator.py": 1,
        "tooling/studio/install_studio.py": 3,
        "tooling/studio/studio_portable.py": 1,
        "tooling/verification/aggregate_verification.py": 1,
        "tooling/verification/check_oaif_governed_history.py": 1,
        "tooling/verification/migration_references.py": 1,
        "tooling/verification/oaif200_cross_repo_inventory.py": 3,
        "tooling/verification/oaif200_reference_sweep.py": 1,
        "tooling/verification/oaif200_token_census.py": 1,
        "tooling/verification/oaif_format_tokens.py": 1,
        "tooling/verification/source_quality.py": 1,
        "tooling/verification/verify_source_syntax.py": 1,
    }

    # Long-lived children: `Popen` has no `timeout=` keyword, so the bound sits on the
    # teardown wait. Measured at each call site, newest debt last.
    STREAMING = {
        "integration/e07_reference_host.py": 1,        # terminate, wait(timeout=60), kill, wait(timeout=60)
        "services/planner.py": 1,                      # wait(timeout=NATIVE_STEP_TIMEOUT_SECONDS), then wait(timeout=5)
        "simulation/distributed_topology_build.py": 1,  # wait(timeout=180)
        "simulation/lockstep_native_campaign.py": 2,   # worker.wait(timeout=timeout); stop_group killpg + wait(3)/wait(5)
        "simulation/native_ecu_live.py": 1,            # terminate + wait(timeout=3), then kill
        "simulation/p01_demo.py": 1,                   # poll loop against self.timeout deadline
        "simulation/p01_project_build.py": 1,          # wait(timeout=remaining)
        "tooling/publication/check_terminology.py": 1,  # __exit__ calls wait() with NO timeout: measured debt
    }

    # The two census sentences this class states in prose, written so they can be read back out of
    # the docstring and compared to the walk. Each must stay on one line: the patterns are matched
    # against the raw docstring text, so a wrap in the middle of a figure is a finding, not a pass.
    CENSUS_SENTENCE = re.compile(
        r"Census at this revision: (\d+) `run`-family sites, (\d+) bounded, "
        r"(\d+) unguarded in (\d+) files")
    POPEN_SENTENCE = re.compile(r"enumerates those (\d+) `Popen` sites exactly")

    def process_census(self):
        """One AST walk over `src/engineering`, returning every view this class needs.

        Returns `(all_sites, bounded, unguarded, streaming)`, each a `collections.Counter` keyed
        by a path relative to `src/engineering`. A call is a subprocess site when its function is
        an attribute of a name bound to the `subprocess` module in that file, by `import
        subprocess` or `from subprocess import …`, which is the same resolution the two ledgers
        were cut with. `WRAPPER` is excluded from every view because it injects the keyword rather
        than starting a process. This is the single source of truth: `UNGUARDED` and `STREAMING`
        are asserted against it, and so are the figures in the docstring above.
        """
        if not _PROCESS_CENSUS:
            all_sites = collections.Counter()
            bounded = collections.Counter()
            unguarded = collections.Counter()
            streaming = collections.Counter()
            for path in sorted((ROOT / "src" / "engineering").rglob("*.py")):
                try:
                    tree = ast.parse(path.read_text(encoding="utf-8"))
                except SyntaxError:
                    self.fail(f"unparsable source: {path}")
                aliases = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom) and node.module == "subprocess":
                        aliases.update(alias.asname or alias.name for alias in node.names)
                    elif isinstance(node, ast.Import):
                        aliases.update((alias.asname or alias.name)
                                       for alias in node.names if alias.name == "subprocess")
                rel = path.relative_to(ROOT / "src" / "engineering").as_posix()
                if rel == self.WRAPPER:
                    continue
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                        continue
                    call = node.func
                    if not (isinstance(call.value, ast.Name) and call.value.id in aliases):
                        continue
                    if call.attr == "Popen":
                        streaming[rel] += 1
                    elif call.attr in self.CALLS:
                        all_sites[rel] += 1
                        if any(keyword.arg == "timeout" for keyword in node.keywords):
                            bounded[rel] += 1
                        else:
                            unguarded[rel] += 1
            _PROCESS_CENSUS.update(all_sites=all_sites, bounded=bounded, unguarded=unguarded,
                                   streaming=streaming)
        return tuple(collections.Counter(_PROCESS_CENSUS[key]) for key in
                     ("all_sites", "bounded", "unguarded", "streaming"))

    def streaming_sites(self):
        """The `Popen` view of `process_census`: the set `STREAMING` records."""
        return self.process_census()[3]

    def test_the_streaming_ledger_is_exactly_the_started_children(self):
        self.assertEqual(dict(self.STREAMING), dict(self.streaming_sites()),
                         "Popen sites moved: bound the teardown or review the ledger")

    def unguarded_sites(self):
        """The unguarded view of `process_census`: the set `UNGUARDED` records."""
        return self.process_census()[2]

    def prose_census_drift(self, text=None):
        """Every way the census sentences in a docstring drift from the walk.

        An empty list means the prose describes this tree. `text` lets the negative control hand a
        doctored docstring to the same comparison instead of editing the file to prove it works.
        """
        text = self.__doc__ if text is None else text
        all_sites, bounded, unguarded, streaming = self.process_census()
        problems = []
        match = self.CENSUS_SENTENCE.search(text)
        if match is None:
            problems.append("the docstring no longer carries the \"Census at this revision: …\" "
                            "sentence this walk pins")
        else:
            stated = tuple(int(group) for group in match.groups())
            measured = (sum(all_sites.values()), sum(bounded.values()),
                        sum(unguarded.values()), len(unguarded))
            if stated != measured:
                problems.append(f"the prose census {stated} is not what the walk measures "
                                f"{measured}")
            elif measured[0] != measured[1] + measured[2]:
                problems.append(f"the walk is not self-consistent: {measured[0]} sites != "
                                f"{measured[1]} bounded + {measured[2]} unguarded")
        popen_match = self.POPEN_SENTENCE.search(text)
        if popen_match is None:
            problems.append("the docstring no longer states how many `Popen` sites the "
                            "`STREAMING` ledger enumerates")
        elif int(popen_match.group(1)) != sum(streaming.values()):
            problems.append(f"the prose names {popen_match.group(1)} `Popen` sites; the walk "
                            f"finds {sum(streaming.values())}")
        return problems

    def test_the_prose_census_matches_the_walk(self):
        self.assertEqual(self.prose_census_drift(), [],
                         "the census figures in this class docstring stopped describing the tree; "
                         "re-run the walk and restate them from its output")

    def drift_introduced_by(self, baseline, text):
        """The findings a doctored docstring adds to the ones the real one already reports."""
        return [problem for problem in self.prose_census_drift(text) if problem not in baseline]

    def test_a_drifted_prose_census_is_reported(self):
        """Negative control: perturb a stated figure and show the comparison notices.

        Each case compares a doctored docstring against the real one, so the control stays
        meaningful whichever way the tree moves: it demands that the perturbation introduce exactly
        the finding it describes, not merely that something is wrong.
        """
        baseline = self.prose_census_drift()
        census = self.CENSUS_SENTENCE.search(self.__doc__)
        self.assertIsNotNone(census, "the docstring carries no census sentence for the walk to pin")
        stale_figures = tuple(int(value) + 1 for value in census.groups())
        stale_census = (f"Census at this revision: {stale_figures[0]} `run`-family sites, "
                        f"{stale_figures[1]} bounded, {stale_figures[2]} unguarded in "
                        f"{stale_figures[3]} files")
        self.assertNotEqual(stale_census, census.group(0), "the perturbation changed nothing")
        found = self.drift_introduced_by(
            baseline, self.__doc__.replace(census.group(0), stale_census))
        self.assertEqual(len(found), 1, found)
        self.assertIn("not what the walk measures", found[0])

        self.assertIsNotNone(self.POPEN_SENTENCE.search(self.__doc__),
                             "the docstring states no `Popen` count for the walk to pin")
        stale_popen = self.POPEN_SENTENCE.sub(
            lambda hit: f"enumerates those {int(hit.group(1)) + 1} `Popen` sites exactly",
            self.__doc__)
        found = self.drift_introduced_by(baseline, stale_popen)
        self.assertEqual(len(found), 1, found)
        self.assertIn("`Popen` sites", found[0])

        removed = self.drift_introduced_by(baseline, self.CENSUS_SENTENCE.sub("", self.__doc__))
        self.assertEqual(len(removed), 1, removed)
        self.assertIn("no longer carries", removed[0])
        silent = self.drift_introduced_by(baseline, self.POPEN_SENTENCE.sub("", self.__doc__))
        self.assertEqual(len(silent), 1, silent)
        self.assertIn("no longer states", silent[0])

    def test_the_ledger_is_exactly_the_measured_debt(self):
        self.assertEqual(dict(self.UNGUARDED), dict(self.unguarded_sites()),
                         "unbounded subprocess sites moved: bound the site or review the ledger")

    def test_a_closed_ledger_entry_is_not_left_behind(self):
        for rel, count in self.UNGUARDED.items():
            with self.subTest(path=rel):
                self.assertGreater(count, 0, f"{rel} is bounded; drop it from the ledger")
                self.assertTrue((ROOT / "src" / "engineering" / rel).is_file(), rel)

    def test_the_migrated_gate_files_are_fully_bounded(self):
        sites = self.unguarded_sites()
        for rel in self.MIGRATED:
            with self.subTest(path=rel):
                self.assertNotIn(rel, sites, f"{rel} still starts an unbounded process")

    def test_the_shared_wrapper_refuses_to_run_unbounded(self):
        with self.assertRaises(ValueError):
            run_bounded(["git", "status"], timeout=None)
        with self.assertRaises(ValueError):
            output_bounded(["git", "status"], timeout=0)
        self.assertGreater(DEFAULT_PROCESS_TIMEOUT_SECONDS, 0)


class RemovableGuardTests(unittest.TestCase):
    """PRD-326: an invariant written with `assert` is not an invariant.

    Python strips every `assert` under `python -O` / `-OO`, and the tooling here keeps
    running and keeps reporting after the strip, so the 21 statements that lived in
    5 modules checked nothing in an optimised interpreter. The repository's own
    alternative is the non-removable `require()` guard
    (engineering/tooling/governance/substitution_comparison.py:13-15), which these
    modules now use. This class is the ratchet: the census must stay empty and the
    guards must actually fire on an interpreter that removes asserts.
    """

    GUARDED_MODULES = (
        "engineering.tooling.verification.check_oaif_governed_history",
        "engineering.tooling.verification.oaif_format_tokens",
        "engineering.tooling.verification.oaif_candidate_vectors",
        "engineering.tooling.governance.reconcile_master_task_register",
    )
    PROBE = "\n".join((
        "import importlib, sys",
        "module = importlib.import_module(sys.argv[1])",
        "try:",
        "    module.require(False, 'guard fired')",
        "except AssertionError:",
        "    print('GUARD HELD')",
        "else:",
        "    print('GUARD STRIPPED')",
        "try:",
        "    assert False, 'plain assert'",
        "except AssertionError:",
        "    print('ASSERT FIRED')",
        "else:",
        "    print('ASSERT STRIPPED')",
    ))

    def assert_census(self):
        found = {}
        for path in (ROOT / "src" / "engineering").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
            count = sum(1 for node in ast.walk(tree) if isinstance(node, ast.Assert))
            if count:
                found[path.relative_to(ROOT).as_posix()] = count
        return found

    def test_no_assert_statement_remains_under_engineering(self):
        found = self.assert_census()
        self.assertEqual(found, {}, f"{sum(found.values())} removable assert statements "
                                    f"remain under src/engineering: {found}")

    def test_guarded_modules_expose_the_non_removable_guard(self):
        for name in self.GUARDED_MODULES:
            with self.subTest(module=name):
                self.assertTrue(callable(getattr(importlib.import_module(name), "require")),
                                f"{name} lost its require() guard")

    def test_guards_fire_on_an_interpreter_that_strips_asserts(self):
        for name in self.GUARDED_MODULES:
            with self.subTest(module=name):
                environment = dict(os.environ)
                environment["PYTHONPATH"] = str(ROOT / "src")
                completed = subprocess.run(
                    [sys.executable, "-O", "-c", self.PROBE, name], cwd=str(ROOT),
                    env=environment, capture_output=True, text=True, timeout=180,
                    check=False)
                self.assertEqual(completed.returncode, 0, completed.stderr[-400:])
                # ASSERT STRIPPED is the control: it proves the child really ran
                # optimised, so GUARD HELD is evidence about the guard, not about the
                # interpreter flags having been ignored.
                self.assertIn("ASSERT STRIPPED", completed.stdout,
                              f"{name}: the probe did not run optimised, so it proves nothing")
                self.assertIn("GUARD HELD", completed.stdout,
                              f"{name}: require() did not refuse under python -O")


if __name__ == "__main__":
    unittest.main()
