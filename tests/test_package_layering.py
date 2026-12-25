# SPDX-License-Identifier: Apache-2.0
"""Negative and positive cases for the package layering gate against the committed model."""
import ast
import functools
import itertools
import json
from pathlib import Path
import re
import tempfile
import unittest

from engineering.tooling.architecture import package_layering as gate

ROOT = Path(__file__).resolve().parents[1]


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def fixture(root, edges):
    """Build a src/engineering tree whose cross-package imports are exactly `edges`.

    Each entry is an (importing package, imported module) pair and gets one file, so the measured
    census equals the number of pairs listed for that direction.
    """
    src = Path(root) / "src/engineering"
    write(src / "__init__.py", "")
    for package in sorted({p.split(".")[0] for pair in edges for p in pair}):
        write(src / package / "__init__.py", "")
    for index, (source, target) in enumerate(edges):
        write(src / source.split(".")[0] / f"m{index}.py",
              f"from engineering.{target} import thing\n")
    return src


def admit(model, *pairs):
    """Record a decision that admits mutual pairs as debt, the way a reviewed record carries one.

    `build_model` may state measured reciprocity on its own; it may not state that anyone accepted
    it. A test that needs a settled record says so here instead of relying on the generator to
    invent the acknowledgement.
    """
    wanted = ({tuple(sorted(p)) for p in pairs} or
              {tuple(sorted(entry["packages"])) for entry in model["mutual_pairs"]})
    for entry in model["mutual_pairs"]:
        if tuple(sorted(entry["packages"])) in wanted:
            a, b = entry["packages"]
            entry["status"] = gate.ACKNOWLEDGED_DEBT
            for key in (gate.edge_key(a, b), gate.edge_key(b, a)):
                model["edges"][key]["role"] = gate.MUTUAL_DEBT
    return model


def checkout(root, src_edges):
    """Materialise a mini repository whose documented model matches `src_edges`."""
    src = fixture(root, src_edges)
    counts = gate.package_census(src)
    model = admit(gate.build_model(counts, gate.package_names(src), "fixture"))
    write(Path(root, *gate.MODEL_REL.split("/")), json.dumps(model, indent=2, sort_keys=True))
    doc = Path(root, *gate.DOC_REL.split("/"))
    write(doc, "# Layering model\n\n## 1. Measured model\n\n%s\n\n## 2. Notes\n"
          % "\n".join([gate.MARK_BEGIN, gate.MARK_END]))
    write(doc, gate.render_document(doc, counts, model))
    return src, model, doc


@functools.lru_cache(maxsize=None)
def real_tree():
    return gate.check(ROOT)


class CensusTests(unittest.TestCase):
    def test_counts_match_controlled_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture(tmp, [("alpha", "beta"), ("alpha", "beta"), ("beta", "gamma"),
                          ("gamma", "beta")])
            self.assertEqual(gate.package_census(Path(tmp) / "src/engineering"),
                             {"alpha->beta": 2, "beta->gamma": 1, "gamma->beta": 1})

    def test_same_package_relative_and_foreign_imports_are_not_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fixture(tmp, [("alpha", "beta")])
            write(src / "alpha" / "extra.py",
                  "from . import sibling\nfrom .deep import thing\nimport json\n"
                  "from pathlib import Path\nimport engineering\n")
            self.assertEqual(gate.package_census(src), {"alpha->beta": 1})

    def test_cross_package_relative_imports_are_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fixture(tmp, [("alpha", "beta"), ("beta", "gamma")])
            write(src / "gamma" / "nested" / "example.py",
                  "from ... import alpha\nfrom ...alpha.child import value\n"
                  "from engineering import beta, unknown\nfrom .. import local\n")
            counts = gate.package_census(src)
            self.assertEqual(counts, {"alpha->beta": 1, "beta->gamma": 1,
                                      "gamma->alpha": 2, "gamma->beta": 1})

    def test_files_outside_packages_own_no_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fixture(tmp, [("alpha", "beta")])
            write(src / "top_level.py", "from engineering.beta import thing\n")
            self.assertEqual(gate.package_census(src), {"alpha->beta": 1})

    def test_mutual_pairs_are_derived_from_both_directions(self):
        self.assertEqual(gate.mutual_pairs({"a->b": 3, "b->a": 1, "b->c": 2, "c->d": 1}),
                         [("a", "b")])


class ModelTests(unittest.TestCase):
    def base(self, tmp, edges):
        src = fixture(tmp, edges)
        packages = gate.package_names(src)
        counts = gate.package_census(src, packages)
        return counts, gate.build_model(counts, packages, "deadbeef")

    def test_declared_model_agrees_with_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            counts, model = self.base(tmp, [("alpha", "beta"), ("beta", "gamma")])
            self.assertEqual(gate.compare(counts, model, []), [])
            self.assertEqual({k: v["role"] for k, v in model["edges"].items()},
                             {"alpha->beta": gate.DOWNWARD, "beta->gamma": gate.DOWNWARD})
            self.assertEqual(model["mutual_pairs"], [])

    def test_forbidden_cross_package_edge_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            counts, model = self.base(tmp, [("alpha", "beta"), ("beta", "gamma")])
            counts["gamma->alpha"] = 1
            self.assertEqual(
                gate.compare(counts, model, []),
                ["undeclared import edge gamma->alpha (1 statement(s)): the documented model "
                 "does not permit `gamma` to import `alpha`"])

    def test_absent_declared_edge_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            counts, model = self.base(tmp, [("alpha", "beta"), ("beta", "gamma")])
            del counts["beta->gamma"]
            errors = gate.compare(counts, model, [])
            self.assertIn("declared import edge beta->gamma is absent from the tree: the "
                          "documented model claims a relationship that no longer exists", errors)
            self.assertIn("documented package `gamma` has no measured import relationship", errors)

    def test_count_drift_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            counts, model = self.base(tmp, [("alpha", "beta"), ("alpha", "beta")])
            counts["alpha->beta"] = 1
            self.assertEqual(gate.compare(counts, model, []),
                             ["count drift on alpha->beta: documented 2, measured 1"])

    def test_new_mutual_pair_is_rejected_as_undeclared_debt(self):
        with tempfile.TemporaryDirectory() as tmp:
            counts, model = self.base(tmp, [("alpha", "beta")])
            counts["beta->alpha"] = 4
            errors = gate.compare(counts, model, [])
            self.assertIn("undeclared import edge beta->alpha (4 statement(s)): the documented "
                          "model does not permit `beta` to import `alpha`", errors)
            self.assertIn("new mutual pair alpha <-> beta: reciprocal package imports are "
                          "acknowledged debt and must be declared before they are permitted",
                          errors)

    def test_declared_mutual_pair_that_stops_being_mutual_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            counts, model = self.base(tmp, [("alpha", "beta"), ("beta", "alpha")])
            del counts["beta->alpha"]
            errors = gate.compare(counts, model, [])
            self.assertTrue(any("declared mutual pair alpha <-> beta is no longer reciprocal" in e
                                for e in errors), errors)

    def test_mutual_pair_counts_are_recorded_not_inferred(self):
        with tempfile.TemporaryDirectory() as tmp:
            counts, model = self.base(tmp, [("alpha", "beta"), ("beta", "alpha"),
                                            ("beta", "alpha")])
            self.assertEqual(model["mutual_pairs"], [{"packages": ["alpha", "beta"],
                                                     "counts": [1, 2],
                                                     "status": gate.UNACKNOWLEDGED}])
            self.assertEqual({v["role"] for v in model["edges"].values()},
                             {gate.MUTUAL_UNACKNOWLEDGED})
            self.assertEqual(admit(model)["mutual_pairs"],
                             [{"packages": ["alpha", "beta"], "counts": [1, 2],
                               "status": "acknowledged_debt"}])
            self.assertEqual({v["role"] for v in model["edges"].values()}, {gate.MUTUAL_DEBT})
            counts["beta->alpha"] = 9
            errors = gate.compare(counts, model, [])
            self.assertTrue(any("mutual pair alpha <-> beta counts: documented [1, 2], "
                                "measured [1, 9]" in e for e in errors), errors)

    def test_module_cycle_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fixture(tmp, [("alpha", "beta.loop")])
            write(src / "beta" / "loop.py", "from engineering.alpha.m0 import thing\n")
            cycles = gate.module_cycles(gate.module_graph(src))
            self.assertEqual(cycles, [("engineering.alpha.m0", "engineering.beta.loop")], cycles)
            packages = gate.package_names(src)
            counts = gate.package_census(src, packages)
            model = admit(gate.build_model(counts, packages, "x"))
            self.assertEqual(gate.compare(counts, model, []), [])
            self.assertEqual(gate.compare(counts, model, cycles),
                             ["module-level import cycle among engineering.alpha.m0, "
                              "engineering.beta.loop: the documented model states module-level "
                              "imports are acyclic"])

    def test_package_reciprocity_is_not_reported_as_module_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fixture(tmp, [("alpha", "beta"), ("beta", "alpha")])
            self.assertEqual(gate.module_cycles(gate.module_graph(src)), [])

    def test_deferred_relative_module_cycle_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fixture(tmp, [("alpha", "beta.loop")])
            write(src / "beta" / "loop.py", "def use_it():\n    from ..alpha.m0 import thing\n")
            self.assertEqual(gate.module_cycles(gate.module_graph(src)),
                             [("engineering.alpha.m0", "engineering.beta.loop")])

    def test_acyclic_module_graph_reports_no_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fixture(tmp, [("alpha", "beta"), ("beta", "gamma"), ("alpha", "gamma")])
            self.assertEqual(gate.module_cycles(gate.module_graph(src)), [])


class EndToEndTests(unittest.TestCase):
    def test_fixture_checkout_passes_the_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            checkout(tmp, [("alpha", "beta"), ("beta", "alpha"), ("beta", "gamma")])
            errors, counts, model = gate.check(tmp)
            self.assertEqual(errors, [], errors)
            self.assertEqual(gate.main(["--check"], repo_root=tmp), 0)
            self.assertEqual(sorted(model["edges"]), sorted(counts))

    def test_added_edge_in_a_checkout_is_rejected_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, _, _ = checkout(tmp, [("alpha", "beta"), ("beta", "gamma")])
            write(src / "gamma" / "up.py", "from engineering.alpha import thing\n")
            errors, _, _ = gate.check(tmp)
            self.assertTrue(any("undeclared import edge gamma->alpha" in e for e in errors), errors)
            self.assertEqual(gate.main(["--check"], repo_root=tmp), 1)

    def test_removed_edge_in_a_checkout_is_rejected_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, _, _ = checkout(tmp, [("alpha", "beta"), ("beta", "gamma")])
            (src / "beta" / "m1.py").unlink()
            errors, _, _ = gate.check(tmp)
            self.assertTrue(any("declared import edge beta->gamma is absent" in e
                                for e in errors), errors)

    def test_update_rewrites_model_and_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, _, _ = checkout(tmp, [("alpha", "beta")])
            write(src / "gamma" / "__init__.py", "")
            write(src / "alpha" / "added.py", "from engineering.gamma import thing\n")
            self.assertTrue(gate.check(tmp)[0])
            model = gate.update(tmp, "abc123")
            self.assertEqual(model["measured_at_revision"], "abc123")
            self.assertIn("alpha->gamma", model["edges"])
            self.assertEqual(gate.main(["--check"], repo_root=tmp), 0)

    def test_stale_documentation_block_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, doc = checkout(tmp, [("alpha", "beta"), ("beta", "gamma")])
            doc.write_text(doc.read_text(encoding="utf-8").replace(
                "| `beta` | `gamma` | 1 | `downward` |", "| `beta` | `gamma` | 7 | `downward` |",
                1), encoding="utf-8", newline="\n")
            errors, _, _ = gate.check(tmp)
            self.assertIn(f"{gate.DOC_REL} census block disagrees with the measured census; run "
                          "package-layering --update", errors)

    def test_missing_files_and_markers_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            checkout(tmp, [("alpha", "beta")])
            base = Path(tmp)
            model_path, doc_path = (Path(base, *gate.MODEL_REL.split("/")),
                                    Path(base, *gate.DOC_REL.split("/")))
            doc_path.unlink()
            self.assertEqual(gate.check(base)[0], [f"missing layering documentation: {gate.DOC_REL}"])
            write(doc_path, "# No generated block here\n")
            self.assertEqual(gate.check(base)[0],
                             [f"{gate.DOC_REL} has no generated census block between the "
                              f"{gate.MARK_BEGIN}/{gate.MARK_END} markers"])
            model_path.unlink()
            self.assertEqual(gate.check(base)[0], [f"missing layering model: {gate.MODEL_REL}"])
            write(model_path, json.dumps({"schema": "other/0"}))
            self.assertEqual(gate.check(base)[0],
                             [f"model schema mismatch: expected {gate.SCHEMA}, found other/0"])

    def test_missing_source_scope_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(gate.check(tmp)[0], [f"missing source scope: {gate.SRC}"])


class CommittedModelTests(unittest.TestCase):
    def test_real_tree_agrees_with_committed_model(self):
        errors, counts, model = real_tree()
        self.assertEqual(errors, [], errors)
        self.assertTrue(counts and model["edges"])

    def test_model_is_an_exhaustive_allowlist_without_wildcards(self):
        errors, counts, model = real_tree()
        self.assertEqual(errors, [], errors)
        self.assertFalse(model["module_cycles_permitted"])
        dumped = json.dumps(model)
        self.assertNotIn("*", dumped)
        self.assertEqual(sorted(model["edges"]), sorted(counts))
        for entry in model["edges"].values():
            self.assertIn(entry["role"], gate.DIRECTION_CLASSES)
            # The published record carries only reciprocity a decision has admitted: an
            # `mutual_unacknowledged` row would mean a re-publish was merged without a review.
            self.assertNotEqual(entry["role"], gate.MUTUAL_UNACKNOWLEDGED)

    def test_allowlist_is_not_a_blanket_permission(self):
        _, counts, model = real_tree()
        declared = set(model["edges"])
        packages = model["packages"]
        self.assertLess(len(declared), len(packages) * (len(packages) - 1),
                        "the allowlist must not permit every ordered package pair")
        self.assertNotIn(gate.edge_key("pipeline", "services"), declared)
        errors = gate.compare(dict(counts, **{gate.edge_key("pipeline", "services"): 1}), model, [])
        self.assertIn("undeclared import edge pipeline->services (1 statement(s)): the documented "
                      "model does not permit `pipeline` to import `services`", errors)

    def test_mutual_pairs_are_all_acknowledged_debt(self):
        _, counts, model = real_tree()
        self.assertEqual(model["mutual_pairs"], [
            {"packages": [a, b],
             "counts": [counts[gate.edge_key(a, b)], counts[gate.edge_key(b, a)]],
             "status": "acknowledged_debt"}
            for a, b in gate.mutual_pairs(counts)])

    def test_documentation_block_matches_generated_census(self):
        errors, counts, model = real_tree()
        self.assertEqual(errors, [], errors)
        text = (ROOT / gate.DOC_REL).read_text(encoding="utf-8")
        self.assertEqual(gate.extract_block(text), gate.render_census_table(counts, model))

    def test_absolute_module_import_graph_has_no_cycle(self):
        self.assertEqual(gate.module_cycles(gate.module_graph(ROOT / gate.SRC)), [])

    def test_restated_documentation_keeps_the_historical_claim_visible(self):
        architecture = (ROOT / "docs/architecture/05-system-architecture.md").read_text(
            encoding="utf-8")
        self.assertNotIn("The layering is enforced by dependency direction", architecture)
        self.assertIn("package layering model", architecture)
        layering = (ROOT / gate.DOC_REL).read_text(encoding="utf-8")
        self.assertIn("The layering is enforced by dependency direction", layering)
        self.assertIn("ARCH-REV-000005", layering)


class ReproducibilityTests(unittest.TestCase):
    """The committed artifacts must follow from the tree, whatever revision is checked out.

    The CI gate used to run `--update` and then require a clean `git diff`. `--update` stamps
    `measured_at_revision` with HEAD, so the regenerated file differed from the committed one on
    every commit that is not the stamped revision, which includes every merge commit. The gate
    therefore failed on work it existed to permit.
    """
    def model(self, tmp):
        return Path(tmp, *gate.MODEL_REL.split("/"))

    def test_the_measurement_revision_is_not_part_of_the_artifact_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            checkout(tmp, [("alpha", "beta"), ("beta", "gamma")])
            self.assertEqual(gate.reproducibility_findings(tmp), [])
            gate.update(tmp, "revision-before-merge")
            self.assertEqual(gate.reproducibility_findings(tmp), [])
            gate.update(tmp, "revision-after-merge")
            self.assertEqual(gate.reproducibility_findings(tmp), [])
            stamped = [json.loads(gate.render_artifacts(tmp, revision)[gate.MODEL_REL])
                       [gate.PROVENANCE] for revision in ("first", "second")]
            self.assertEqual(stamped, ["first", "second"], "the provenance field must stay visible")

    def test_a_hand_edited_edge_count_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            checkout(tmp, [("alpha", "beta")])
            document = json.loads(self.model(tmp).read_text(encoding="utf-8"))
            document["edges"]["alpha->beta"]["count"] = 9
            write(self.model(tmp), json.dumps(document, indent=2, sort_keys=True) + "\n")
            self.assertEqual(gate.reproducibility_findings(tmp),
                             [f"{gate.MODEL_REL}: committed model disagrees with the measured "
                              "census; run `package-layering --update`"])

    def test_the_provenance_exclusion_does_not_widen_to_other_fields(self):
        # `scope` sits beside `measured_at_revision`. Excluding one key must not excuse the rest
        # of the document, or the gate would prove nothing about the committed model.
        with tempfile.TemporaryDirectory() as tmp:
            checkout(tmp, [("alpha", "beta")])
            document = json.loads(self.model(tmp).read_text(encoding="utf-8"))
            document["scope"] = "a claim about some other tree"
            write(self.model(tmp), json.dumps(document, indent=2, sort_keys=True) + "\n")
            self.assertTrue(gate.reproducibility_findings(tmp))

    def test_a_stale_generated_block_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, doc = checkout(tmp, [("alpha", "beta")])
            doc.write_text(doc.read_text(encoding="utf-8").replace("beta", "gamma", 1),
                           encoding="utf-8", newline="\n")
            self.assertEqual(gate.reproducibility_findings(tmp),
                             [f"{gate.DOC_REL}: generated block disagrees with the measured "
                              "census; run `package-layering --update`"])

    def test_a_missing_generated_block_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, doc = checkout(tmp, [("alpha", "beta")])
            doc.unlink()
            self.assertEqual(gate.reproducibility_findings(tmp),
                             [f"{gate.DOC_REL}: committed artifact is missing"])

    def test_existing_document_with_invalid_markers_is_reported(self):
        for text in ("# no markers", gate.MARK_END + "\n" + gate.MARK_BEGIN,
                     gate.MARK_BEGIN + "\n" + gate.MARK_BEGIN + "\n" + gate.MARK_END):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as tmp:
                _, _, doc = checkout(tmp, [("alpha", "beta")])
                doc.write_text(text, encoding="utf-8")
                self.assertTrue(any("marker" in item for item in gate.reproducibility_findings(tmp)))

    def test_missing_provenance_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            checkout(tmp, [("alpha", "beta")])
            document = json.loads(self.model(tmp).read_text(encoding="utf-8"))
            document.pop(gate.PROVENANCE)
            write(self.model(tmp), json.dumps(document, indent=2, sort_keys=True) + "\n")
            self.assertTrue(any(gate.PROVENANCE in item for item in gate.reproducibility_findings(tmp)))

    def test_an_unreadable_committed_model_is_reported_rather_than_raising(self):
        with tempfile.TemporaryDirectory() as tmp:
            checkout(tmp, [("alpha", "beta")])
            write(self.model(tmp), "{not json")
            findings = gate.reproducibility_findings(tmp)
            self.assertEqual(len(findings), 1, findings)
            self.assertIn("committed model is unreadable", findings[0])

    def test_the_repository_checkout_satisfies_the_replacement_gate(self):
        self.assertEqual(gate.reproducibility_findings(ROOT), [])
        self.assertEqual(gate.main(["--verify-reproducible"], repo_root=ROOT), 0)


class WebsiteCyclePairTests(unittest.TestCase):
    """The declared `engineering` <-> `website` pair is measured, not merely stated (PRD-176).

    `docs/architecture/package-layering.md` section 1.1 records the reciprocal pair (5 imports
    `engineering` -> `website`, 4 imports `website` -> `engineering`), both roots shipping in the
    same `zarc-engineering` distribution, and says plainly that "the cycle is not machine-gated,
    because the census and the module-cycle gate both stop at the `src/engineering/` boundary".
    Nothing re-measured those numbers, so the declaration could drift silently. This class reads
    the published table and re-counts the tree, in both directions, so the pair is held to the
    same standard as the counted pairs in section 1.
    """

    DOC = ROOT / "docs" / "architecture" / "package-layering.md"
    ROW = re.compile(r"^\|\s*`([a-z_]+)`\s*->\s*`([a-z_]+)`\s*\|\s*(\d+)\s*\|\s*([^|]+)\|")

    def absolute_imports(self, root, prefix):
        """(path, line, module) for each absolute import of `prefix` under `root`."""
        found = []
        for path in sorted((ROOT / root).rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    if not node.level and (node.module or "").split(".")[0] == prefix:
                        found.append((path, node.lineno, node.module))
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.split(".")[0] == prefix:
                            found.append((path, node.lineno, alias.name))
        return found

    def measured(self):
        return {("engineering", "website"): self.absolute_imports("src/engineering", "website"),
                ("website", "engineering"): self.absolute_imports("src/website", "engineering")}

    def published(self):
        """{(source, target): (count, sorted file basenames)} from the section 1.1 table."""
        section = self.DOC.read_text(encoding="utf-8").split("### 1.1", 1)[1].split("\n## 2", 1)[0]
        rows = {}
        for line in section.splitlines():
            match = self.ROW.match(line)
            if match:
                names = sorted(part.strip().strip("`,").split("/")[-1]
                               for part in match.group(4).split(",") if part.strip())
                rows[(match.group(1), match.group(2))] = (int(match.group(3)), names)
        return rows

    def test_the_table_declares_both_directions_of_the_pair(self):
        self.assertEqual(sorted(self.published()), [("engineering", "website"),
                                                    ("website", "engineering")])

    def test_the_published_import_counts_equal_the_measured_tree(self):
        measured, published = self.measured(), self.published()
        for pair, (count, _) in published.items():
            self.assertIn(pair, measured, f"{pair} is declared but this gate does not measure it")
            self.assertEqual(len(measured[pair]), count,
                             f"{pair[0]}->{pair[1]}: the table publishes {count} imports, the tree "
                             f"holds {len(measured[pair])}: "
                             f"{[f'{p.name}:{n}' for p, n, _ in measured[pair]]}")

    def test_the_published_file_lists_equal_the_measured_tree(self):
        measured, published = self.measured(), self.published()
        for pair, (_, files) in published.items():
            self.assertEqual(sorted({path.name for path, _, _ in measured[pair]}), files,
                             f"{pair[0]}->{pair[1]}: the files carrying the edge moved")

    def test_the_pair_is_reciprocal_so_no_downward_claim_covers_it(self):
        measured = self.measured()
        self.assertTrue(measured[("engineering", "website")])
        self.assertTrue(measured[("website", "engineering")])
        model = json.loads((ROOT / "docs" / "architecture" / "package-layering.json")
                           .read_text(encoding="utf-8"))
        self.assertNotIn("website", model["packages"],
                         "the committed census now covers website; fold this pair into the model "
                         "and retire this class instead of leaving two sources of truth")
        self.assertNotIn("website", json.dumps(model["edges"]),
                         "the model carries a website edge that section 1.1 duplicates")

    def test_the_measurer_notices_an_added_edge(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "src" / "website" / "addition.py"
            target.parent.mkdir(parents=True)
            target.write_text("import engineering.tooling.catalog\n", encoding="utf-8")
            found = []
            for path in sorted((root / "src").rglob("*.py")):
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                    if isinstance(node, ast.Import) and node.names[0].name.split(".")[0] == "engineering":
                        found.append((path, node.lineno, node.names[0].name))
            self.assertEqual(found, [(target, 1, "engineering.tooling.catalog")])


class RootModuleEdgeTests(unittest.TestCase):
    """The §1.2 exemption for files directly under `src/engineering/`, held to its table.

    `package_census` ignores those files by design -- that is what
    `CensusTests.test_files_outside_packages_own_no_edges` fixes -- so nothing in the generated
    census can notice a root module starting to import a new package. The only thing standing
    between the root dispatcher and an unlisted edge is the list in
    `docs/architecture/package-layering.md` §1.2, so these legs measure the tree and require that
    section to carry exactly what the tree does.
    """

    SRC = ROOT / "src" / "engineering"
    DOCUMENT = ROOT / "docs" / "architecture" / "package-layering.md"
    # Every import statement in every root-level module, measured at this revision:
    # (file, line, resolved dotted target). Stdlib targets are listed because the point of the
    # section is that the root surface is *small*; dropping a line here is a new edge.
    # The `cli.py` 94 entry is a function-deferred import (PRD-198 reports the product version
    # through its single authority) and `output_policy.py` arrived with PRD-202; both are counted
    # because the shipped resolver walks into function bodies, which §3 states as the rule.
    ROOT_IMPORTS = [
        ("__main__.py", 3, "engineering.cli"),
        ("cli.py", 7, "__future__"),
        ("cli.py", 9, "ast"),
        ("cli.py", 10, "json"),
        ("cli.py", 11, "os"),
        ("cli.py", 12, "pathlib"),
        ("cli.py", 13, "re"),
        ("cli.py", 14, "subprocess"),
        ("cli.py", 15, "sys"),
        ("cli.py", 17, "engineering.tooling.catalog"),
        ("cli.py", 94, "engineering.local_exchange"),
        ("output_policy.py", 35, "__future__"),
        ("output_policy.py", 37, "argparse"),
        ("output_policy.py", 38, "functools"),
        ("output_policy.py", 39, "pathlib"),
        ("output_policy.py", 40, "subprocess"),
    ]
    # The root -> package edges that follow from it, as §1.2 publishes them.
    ROOT_PACKAGE_EDGES = [("cli.py", 17, "tooling"), ("cli.py", 94, "local_exchange")]

    def measured_root_imports(self):
        """(file, line, dotted target) for every import in a file under src/engineering/*.py.

        Relative imports resolve against the `engineering` package the same way the shipped
        resolver does, which `test_the_shipped_resolver_sees_the_same_targets` checks.
        """
        found = []
        for path in sorted(self.SRC.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    if node.level == 1:
                        dotted = f"engineering.{module}" if module else "engineering"
                    else:
                        dotted = module
                    found.append((path.name, node.lineno, dotted))
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        found.append((path.name, node.lineno, alias.name))
        return sorted(found)

    def root_package_edges(self):
        """The (file, line, package) triples that would be census edges if root files were counted."""
        packages = set(gate.package_names(self.SRC))
        edges = []
        for name, line, dotted in self.measured_root_imports():
            parts = dotted.split(".")
            if len(parts) >= 2 and parts[0] == "engineering" and parts[1] in packages:
                edges.append((name, line, parts[1]))
        return sorted(edges)

    def test_only_the_documented_root_modules_exist(self):
        self.assertEqual(sorted(path.name for path in self.SRC.glob("*.py")),
                         ["__init__.py", "__main__.py", "cli.py", "output_policy.py"],
                         "a new module appeared directly under src/engineering/; §1.2 of "
                         "docs/architecture/package-layering.md has to state its edges too")

    def test_the_root_import_inventory_matches_the_documentation(self):
        self.assertEqual(self.measured_root_imports(), sorted(self.ROOT_IMPORTS),
                         "the root modules' import statements stopped matching the inventory "
                         "behind §1.2; update the table and this list together")

    def test_the_root_package_edge_set_is_the_documented_set(self):
        self.assertEqual(self.root_package_edges(), sorted(self.ROOT_PACKAGE_EDGES),
                         "a root module gained (or lost) a dependency on a package; §1.2 publishes "
                         "the root surface's package edges as exactly `tooling` and "
                         "`local_exchange`, so an undocumented one is a finding")

    def test_the_shipped_resolver_sees_the_same_targets(self):
        """The measurement must not be this test's private reading of AST semantics."""
        for path in sorted(self.SRC.glob("*.py")):
            with self.subTest(module=path.name):
                self.assertEqual(
                    sorted(t for t in gate.import_targets(path, "engineering")
                           if t.startswith("engineering")),
                    sorted(dotted for name, _, dotted in self.measured_root_imports()
                           if name == path.name and dotted.startswith("engineering")),
                    "this test and package_layering.import_targets disagree about what a root "
                    "module imports")

    def test_the_census_still_excludes_them(self):
        """§1.2 is an exemption, not a claim the census measures root files."""
        counts = gate.package_census(self.SRC)
        self.assertFalse([key for key in counts
                          if "cli" in key or "__main__" in key or "__init__" in key],
                         "root files started contributing census edges; §1.2 must be withdrawn "
                         "and the generated table regenerated")

    def test_the_document_carries_the_measured_table(self):
        section = self.DOCUMENT.read_text(encoding="utf-8")
        self.assertIn("### 1.2 Root modules outside the census", section,
                      "§1.2 was removed while the census still exempts root files")
        block = section.split("### 1.2", 1)[1].split("## 2.", 1)[0]
        for name, line, dotted in sorted(self.ROOT_IMPORTS):
            if not dotted.startswith("engineering"):
                continue
            with self.subTest(module=name, line=line):
                self.assertIn(name, block)
                self.assertIn(str(line), block)
                self.assertIn(dotted.split("engineering.", 1)[1], block)
        for name, line, package in sorted(self.ROOT_PACKAGE_EDGES):
            self.assertIn(f"`{package}`", block,
                          f"the root->`{package}` edge is no longer named in §1.2")

    def test_a_second_root_edge_is_reported_not_tolerated(self):
        """Negative control: the check must fail if a root module reaches an undocumented package."""
        documented = {package for _, _, package in self.ROOT_PACKAGE_EDGES}
        packages = [name for name in gate.package_names(self.SRC) if name not in documented]
        self.assertTrue(packages, "every package became a documented root edge; the control is vacuous")
        forged = self.ROOT_PACKAGE_EDGES + [("cli.py", 999, packages[0])]
        self.assertNotEqual(sorted(forged), sorted(self.ROOT_PACKAGE_EDGES))
        drifted = sorted(self.ROOT_IMPORTS) + [("cli.py", 999, f"engineering.{packages[0]}.x")]
        self.assertEqual(
            sorted((name, line, dotted.split(".")[1])
                   for name, line, dotted in drifted
                   if dotted.startswith("engineering")
                   and dotted.split(".")[1] in set(gate.package_names(self.SRC))),
            sorted(forged),
            "a synthetic second root edge was not distinguishable from the documented one")


class ReciprocitySemanticsTests(unittest.TestCase):
    """LEAD-048: measured reciprocity and admitted debt are two different facts.

    `build_model` used to derive an edge's direction class from the census alone, so when a retired
    direction re-formed, the next `--update` wrote `mutual_debt` for both edges and stamped the pair
    `acknowledged_debt`. The write path manufactured the decision it was supposed to wait for, and
    `--check` then passed because it compares the tree against the record that same call rewrote.
    These legs hold the split: the census may state `mutual_unacknowledged`, only a prior committed
    record may state `mutual_debt`, and re-publishing an unadmitted pair still fails the gate.
    """

    def test_reciprocity_without_a_recorded_decision_is_not_labelled_debt(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fixture(tmp, [("alpha", "beta"), ("beta", "alpha")])
            counts = gate.package_census(src)
            model = gate.build_model(counts, gate.package_names(src), "fixture")
            self.assertEqual(
                {k: v["role"] for k, v in model["edges"].items()},
                {"alpha->beta": gate.MUTUAL_UNACKNOWLEDGED,
                 "beta->alpha": gate.MUTUAL_UNACKNOWLEDGED})
            self.assertEqual([p["status"] for p in model["mutual_pairs"]], [gate.UNACKNOWLEDGED])

    def test_a_pair_the_prior_record_admits_keeps_the_debt_class(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fixture(tmp, [("alpha", "beta"), ("beta", "alpha")])
            counts = gate.package_census(src)
            packages = gate.package_names(src)
            prior = admit(gate.build_model(counts, packages, "fixture"))
            rebuilt = gate.build_model(counts, packages, "fixture", prior)
            self.assertEqual(rebuilt, prior)
            self.assertEqual({v["role"] for v in rebuilt["edges"].values()}, {gate.MUTUAL_DEBT})
            self.assertEqual([p["status"] for p in rebuilt["mutual_pairs"]],
                             [gate.ACKNOWLEDGED_DEBT])

    def test_republishing_an_unadmitted_pair_still_fails_the_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, _, _ = checkout(tmp, [("beta", "alpha")])
            self.assertEqual(gate.main(["--check"], repo_root=tmp), 0)
            write(src / "alpha" / "back.py", "from engineering.beta import thing\n")
            self.assertTrue(any("new mutual pair" in e for e in gate.check(tmp)[0]))
            model = gate.update(tmp, "abc123")
            self.assertEqual({model["edges"][key]["role"] for key in model["edges"]},
                             {gate.MUTUAL_UNACKNOWLEDGED})
            self.assertEqual([p["status"] for p in model["mutual_pairs"]], [gate.UNACKNOWLEDGED])
            errors = gate.check(tmp)[0]
            self.assertTrue(any("no decision admits it" in e for e in errors), errors)
            self.assertEqual(gate.main(["--check"], repo_root=tmp), 1,
                             "the write path must not clear its own finding")
            self.assertEqual([p["status"] for p in gate.update(tmp, "abc124")["mutual_pairs"]],
                             [gate.UNACKNOWLEDGED], "a second re-publish may not promote the pair")
            admitted = admit(gate.load_model(Path(tmp, *gate.MODEL_REL.split("/"))))
            write(Path(tmp, *gate.MODEL_REL.split("/")),
                  json.dumps(admitted, indent=2, sort_keys=True) + "\n")
            # A recorded decision is the only promotion path; re-publishing then honours it.
            self.assertEqual([p["status"] for p in
                              gate.update(tmp, "abc125")["mutual_pairs"]],
                             [gate.ACKNOWLEDGED_DEBT])
            self.assertEqual(gate.main(["--check"], repo_root=tmp), 0,
                             "the decision has to be recorded in the committed record")

    def test_a_debt_class_without_an_admission_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fixture(tmp, [("alpha", "beta"), ("beta", "alpha")])
            counts = gate.package_census(src)
            model = gate.build_model(counts, gate.package_names(src), "fixture")
            model["edges"]["alpha->beta"]["role"] = gate.MUTUAL_DEBT
            errors = gate.compare(counts, model, [])
            self.assertTrue(any("alpha->beta" in e and gate.MUTUAL_DEBT in e for e in errors),
                            errors)

    def test_republishing_this_checkout_admits_nothing_new(self):
        committed = gate.load_model(ROOT / gate.MODEL_REL)
        rendered_text = gate.render_artifacts(ROOT, "provenance-excluded")[gate.MODEL_REL]
        self.assertEqual(
            gate._without_provenance(json.dumps(committed, indent=2, sort_keys=True) + "\n"),
            gate._without_provenance(rendered_text),
            "the repair must not move a single row of the governed record")
        rendered = json.loads(rendered_text)
        self.assertEqual({k: v["role"] for k, v in rendered["edges"].items()},
                         {k: v["role"] for k, v in committed["edges"].items()})
        self.assertEqual(sorted(p["status"] for p in rendered["mutual_pairs"]),
                         sorted(p["status"] for p in committed["mutual_pairs"]))
        # 12 until 2026-12-25, when `services` -> `simulation` stopped being reciprocal: one pair
        # leaves the census, and a pair is two directional edges, so 12 -> 10 with `downward` 8 -> 10.
        # 10 -> 8 the same day, when `platform` -> `simulation` went the same way with 4 statements
        # against 6 (row Z1-001), leaving `simulation` -> `platform` `downward` and 11 `downward` rows.
        # Read from the same render the identity assertions above use, not from the prose.
        self.assertEqual(sum(1 for v in rendered["edges"].values()
                             if v["role"] == gate.MUTUAL_DEBT), 8)
        self.assertEqual(sum(1 for v in rendered["edges"].values()
                             if v["role"] == gate.MUTUAL_UNACKNOWLEDGED), 0)


class RetiredPairTests(unittest.TestCase):
    """PRD-063: the `local_exchange` -> `platform` direction is retired and must stay retired.

    The pair used to be reciprocal -- 2 measured imports `local_exchange` -> `platform` against 17
    the other way -- and the census recorded it as `mutual_debt`. Both statements imported the one
    symbol `engineering.platform.oci_layout.json_object`; the exchange readers now compose the same
    refusal contract from their own package's canonical duplicate-key helper
    (`engineering.local_exchange.serialization.strict_json_object`), so the direction is gone,
    `platform` -> `local_exchange` became `downward`, and no public symbol moved.

    Why this leg exists separately from the census: `build_model` labelled every reciprocal pair it
    measured as `mutual_debt`, so re-running `package-layering --update` re-admitted a re-formed
    edge without anyone deciding to. That was the property PRD-063 reported, and it is repaired in
    `ReciprocitySemanticsTests`: the generator now writes `mutual_unacknowledged` for reciprocity no
    record admits, and `--check` refuses it. These assertions therefore fail against a tree that
    re-forms the direction, and the last one shows the re-publish cannot launder its own finding.

    A second pair retired on 2026-12-25, `services` -> `simulation`, in `RetiredServicesToSimulationTests`
    below; it moved the band figures this class pins, and those are recorded at each leg rather than here,
    so this paragraph stays the account of the pair it names.
    """

    RETIRED = gate.edge_key("local_exchange", "platform")
    MUTUAL_BAND = ("local_exchange", "platform", "services", "simulation")
    # Measured after the retirements: 20 package-level cycles of length <=4 over the four packages
    # became 15 when `local_exchange` -> `platform` went, 11 on 2026-12-25 when `services` ->
    # `simulation` went with the Renode provider family moving to
    # src/engineering/simulation/renode_provider.py, and 8 the same day when `platform` ->
    # `simulation` went (row Z1-001) with the ELF, bounded-integer, conversion-mapping and
    # runtime-memory laws moving down into src/engineering/platform/. Re-measured here rather than
    # carried: the same census over this tree returns 8. Lowered with each retirement, which is the
    # permitted direction: the debt this ceiling counts is the debt that was actually removed. The
    # register's number was 20 and any new reciprocal edge anywhere in this band pushes it back up.
    CYCLE_CEILING = 8

    @classmethod
    def cycles(cls, counts):
        """Package-level directed cycles of length <= 4 inside the MUTUAL_BAND."""
        edges = {gate.edge_endpoints(key) for key in counts}
        nodes = sorted({package for pair in edges for package in pair} & set(cls.MUTUAL_BAND))
        outgoing = {node: {target for source, target in edges if source == node} for node in nodes}
        found = set()
        for start in nodes:
            for length in (2, 3, 4):
                for tail in itertools.permutations([n for n in nodes if n != start], length - 1):
                    ring = (start,) + tail
                    if all(ring[index + 1] in outgoing[ring[index]]
                           for index in range(len(ring) - 1)):
                        if start in outgoing[ring[-1]]:
                            found.add(min(ring[index:] + ring[:index]
                                          for index in range(len(ring))))
        return found

    def test_the_retired_direction_is_absent_from_the_tree(self):
        counts = gate.package_census(ROOT / gate.SRC)
        self.assertEqual(counts.get(self.RETIRED, 0), 0,
                         "a new `local_exchange` -> `platform` import statement appeared: "
                         + ", ".join(sorted(counts)))

    def test_the_documented_model_no_longer_declares_the_pair_as_debt(self):
        model = gate.load_model(ROOT / gate.MODEL_REL)
        self.assertNotIn(self.RETIRED, model["edges"])
        self.assertNotIn(["local_exchange", "platform"],
                         [sorted(pair["packages"]) for pair in model["mutual_pairs"]])
        self.assertEqual(model["edges"][gate.edge_key("platform", "local_exchange")]["role"],
                         gate.DOWNWARD)

    def test_the_generated_census_block_documents_the_retirement(self):
        _, counts, model = gate.check(ROOT)
        block = "\n".join(gate.extract_block((ROOT / gate.DOC_REL).read_text(encoding="utf-8")))
        self.assertEqual(block, "\n".join(gate.render_census_table(counts, model)))
        self.assertNotIn("| `local_exchange` | `platform` |", block)
        rows = [line for line in block.splitlines()
                if line.startswith("| `platform` | `local_exchange` |")]
        self.assertEqual(len(rows), 1, rows)
        self.assertTrue(rows[0].endswith("| `downward` |"),
                        f"the remaining direction is no longer one-directional: {rows[0]}")
        self.assertNotIn("`local_exchange` <-> `platform`", block)

    def test_the_band_cycle_count_sits_at_its_recorded_ceiling(self):
        counts = gate.package_census(ROOT / gate.SRC)
        measured = self.cycles(counts)
        self.assertLessEqual(len(measured), self.CYCLE_CEILING,
                             f"package-level cycles of length <=4 over {self.MUTUAL_BAND} grew to "
                             f"{len(measured)}; the retired pair is re-forming")
        self.assertLess(len(measured), 20,
                        "the census is back at the pre-retirement count of 20")
        # 20 until 2026-12-25, when the second retirement removed four rings of its own; the third
        # retirement (`platform` -> `simulation`, row Z1-001) removed three more and left 8. Re-adding
        # THIS retired edge over the current tree restores two rings and lands on 10 -- the count is
        # read from the graph that exists now, because the retired edge's contribution depends on
        # which other directions survive -- and the leg still refuses a census that cannot see it.
        self.assertEqual(len(self.cycles(dict(counts, **{self.RETIRED: 1}))), 10,
                         "the negative control no longer distinguishes the retired edge: the "
                         "cycle census measures nothing")

    def test_module_level_graph_remains_acyclic(self):
        self.assertEqual(gate.module_cycles(gate.module_graph(ROOT / gate.SRC)), [])

    def test_a_re_formed_edge_is_a_finding_before_it_is_a_republished_pair(self):
        counts = gate.package_census(ROOT / gate.SRC)
        model = gate.load_model(ROOT / gate.MODEL_REL)
        forged = dict(counts, **{self.RETIRED: 1})
        errors = gate.compare(forged, model, [])
        self.assertIn(f"undeclared import edge {self.RETIRED} (1 statement(s)): the documented "
                      "model does not permit `local_exchange` to import `platform`", errors)
        self.assertIn(("local_exchange", "platform"), gate.mutual_pairs(forged))
        # The retired direction may not come back as tolerated debt just because a census ran.
        rebuilt = gate.build_model(forged, gate.package_names(ROOT / gate.SRC), "fixture", model)
        self.assertEqual(rebuilt["edges"][self.RETIRED]["role"], gate.MUTUAL_UNACKNOWLEDGED)
        self.assertEqual(rebuilt["edges"][gate.edge_key("platform", "local_exchange")]["role"],
                         gate.MUTUAL_UNACKNOWLEDGED)
        self.assertEqual([pair["status"] for pair in rebuilt["mutual_pairs"]
                          if pair["packages"] == ["local_exchange", "platform"]],
                         [gate.UNACKNOWLEDGED])
        self.assertTrue(any("no decision admits it" in e
                            for e in gate.compare(forged, rebuilt, [])),
                        "the re-published record must still refuse the re-formed pair")
        self.assertNotEqual(rebuilt, model)


class RetiredPlatformToSimulationTests(unittest.TestCase):
    """Z1-001: the `platform` -> `simulation` direction is retired and must stay retired.

    The pair was reciprocal -- 4 measured imports `platform` -> `simulation` against 6 the other
    way, recorded as `mutual debt` -- and the four statements were two ELF program-header reads, one
    conversion-mapping probe and one runtime-memory summary call. All four laws now live in
    `engineering.platform` (`elf_load_ranges`, `bounded_values`, `signal_conversion_contract`,
    `runtime_memory_summary`) and `engineering.simulation` re-exports them, so the direction measures
    zero, `simulation` -> `platform` is `downward`, and no import path or public symbol moved.

    This class is the leg that refuses the cycle's return. The census gate alone would not: it
    permits any edge the committed model declares, and the model declared this one as debt for as
    long as the pair was reciprocal. These assertions pin the retired direction at zero statements,
    show the generator cannot launder it back into acknowledged debt, and pin that the simulation
    paths the move preserved still resolve to the same objects -- so neither re-adding an import nor
    deleting a re-export passes quietly.

    `RetiredPairTests` holds the band's cycle census; its `cycles` helper and `MUTUAL_BAND` are
    reused here rather than restated, and its ceiling was lowered to 8 with this retirement.
    """

    RETIRED = gate.edge_key("platform", "simulation")
    SURVIVING = gate.edge_key("simulation", "platform")
    # Measured with RetiredPairTests.cycles over {local_exchange, platform, services, simulation}:
    # 8 package-level cycles of length <= 4 remain (they were 11 with this direction present), and
    # re-adding the retired edge restores three rings, landing on 11. Both numbers are re-measured
    # here rather than carried, and the ceiling moves only downward as debt is retired.
    CYCLE_CEILING = 8
    REFORMED_CYCLE_COUNT = 11

    def test_the_retired_direction_is_absent_from_the_tree(self):
        counts = gate.package_census(ROOT / gate.SRC)
        self.assertEqual(counts.get(self.RETIRED, 0), 0,
                         "a new `platform` -> `simulation` import statement appeared: "
                         + ", ".join(sorted(counts)))

    def test_the_documented_model_no_longer_declares_the_pair_as_debt(self):
        model = gate.load_model(ROOT / gate.MODEL_REL)
        self.assertNotIn(self.RETIRED, model["edges"])
        self.assertNotIn(["platform", "simulation"],
                         [sorted(pair["packages"]) for pair in model["mutual_pairs"]])
        self.assertEqual(model["edges"][self.SURVIVING]["role"], gate.DOWNWARD)

    def test_the_generated_census_block_documents_the_retirement(self):
        _, counts, model = gate.check(ROOT)
        block = "\n".join(gate.extract_block((ROOT / gate.DOC_REL).read_text(encoding="utf-8")))
        self.assertEqual(block, "\n".join(gate.render_census_table(counts, model)))
        self.assertNotIn("| `platform` | `simulation` |", block)
        rows = [line for line in block.splitlines()
                if line.startswith("| `simulation` | `platform` |")]
        self.assertEqual(len(rows), 1, rows)
        self.assertTrue(rows[0].endswith("| `downward` |"),
                        f"the remaining direction is no longer one-directional: {rows[0]}")
        self.assertNotIn("`platform` <-> `simulation`", block)

    def test_the_band_cycle_count_sits_at_its_recorded_ceiling(self):
        counts = gate.package_census(ROOT / gate.SRC)
        measured = RetiredPairTests.cycles(counts)
        self.assertEqual(len(measured), self.CYCLE_CEILING,
                         f"package-level cycles of length <=4 over {RetiredPairTests.MUTUAL_BAND} "
                         f"measured {len(measured)}, not the recorded {self.CYCLE_CEILING}")
        self.assertEqual(
            len(RetiredPairTests.cycles(dict(counts, **{self.RETIRED: 1}))),
            self.REFORMED_CYCLE_COUNT,
            "the negative control no longer distinguishes the retired edge: the cycle census "
            "measures nothing")

    def test_module_level_graph_remains_acyclic(self):
        self.assertEqual(gate.module_cycles(gate.module_graph(ROOT / gate.SRC)), [])

    def test_the_preserved_simulation_paths_resolve_to_the_moved_objects(self):
        """The retirement moved definitions, not names: each historic path still imports."""
        from engineering.platform import (bounded_values, elf_load_ranges,
                                          runtime_memory_summary, signal_conversion_contract)
        from engineering.simulation import _utilities, ecu_resources, runtime_memory
        from engineering.simulation import signal_conversion

        for name in ("ADDRESS_LIMIT", "HEADER", "MAX_ELF", "PROGRAM", "measure_elf", "union_size"):
            self.assertIs(getattr(ecu_resources, name), getattr(elf_load_ranges, name),
                          f"simulation.ecu_resources.{name} is no longer the platform object")
        self.assertIs(_utilities.require_bounded_integer,
                      bounded_values.require_bounded_integer)
        self.assertIs(runtime_memory.summarize_runtime_memory,
                      runtime_memory_summary.summarize_runtime_memory)
        self.assertIs(signal_conversion.MIN_I32, signal_conversion_contract.MIN_I32)
        self.assertIs(signal_conversion.MAX_I32, signal_conversion_contract.MAX_I32)
        self.assertIs(signal_conversion.validate_conversion_mapping,
                      signal_conversion_contract.validate_conversion_mapping)

    def test_a_re_formed_edge_is_a_finding_before_it_is_a_republished_pair(self):
        counts = gate.package_census(ROOT / gate.SRC)
        model = gate.load_model(ROOT / gate.MODEL_REL)
        forged = dict(counts, **{self.RETIRED: 1})
        errors = gate.compare(forged, model, [])
        self.assertIn(f"undeclared import edge {self.RETIRED} (1 statement(s)): the documented "
                      "model does not permit `platform` to import `simulation`", errors)
        self.assertIn(("platform", "simulation"), gate.mutual_pairs(forged))
        # The retired direction may not come back as tolerated debt just because a census ran.
        rebuilt = gate.build_model(forged, gate.package_names(ROOT / gate.SRC), "fixture", model)
        self.assertEqual(rebuilt["edges"][self.RETIRED]["role"], gate.MUTUAL_UNACKNOWLEDGED)
        self.assertEqual(rebuilt["edges"][self.SURVIVING]["role"], gate.MUTUAL_UNACKNOWLEDGED)
        self.assertEqual([pair["status"] for pair in rebuilt["mutual_pairs"]
                          if pair["packages"] == ["platform", "simulation"]],
                         [gate.UNACKNOWLEDGED])
        self.assertTrue(any("no decision admits it" in e
                            for e in gate.compare(forged, rebuilt, [])),
                        "the re-published record must still refuse the re-formed pair")
        self.assertNotEqual(rebuilt, model)


if __name__ == "__main__":
    unittest.main()
