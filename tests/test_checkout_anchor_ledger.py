# SPDX-License-Identifier: Apache-2.0
"""Pin the checkout-anchor population and the one place that answers for it [Z1-006].

The register row is that the installed wheel hardcodes the checkout layout: a module that writes
``Path(__file__).resolve().parents[3]`` is asserting where *it* sits, not where the repository is,
and README.md advertises the installed path. The audit counted 19 such sites; at this base
``grep -rn "parents\\[3\\]" src/engineering --include=*.py`` measures **20**, and they split into two
different claims the row merges:

* 15 are repository anchors - at ``src/engineering/<package>[/<sub>]/module.py`` depth, that index is
  the repository root, and the value feeds ``pyproject.toml``, ``interfaces/schemas``,
  ``docs/governance``, ``simulation/vehicle`` and ``website/vendor`` reads.
* 2 are import bootstraps inside ``if not __package__:`` blocks in ``tooling/verification/``, where
  the same index is the ``src`` directory rather than the root. They exist to make ``import
  engineering`` work when the file runs as a plain script - *before* the package is importable - so
  they cannot import a helper from that package. They stay, and they are not the defect the row
  describes. Three more of the original five went with the 2.0.0-era surfaces they belonged to
  (``check_oaif2_contract.py``, ``check_oaif2_pin.py``, ``oaif200_pin_vectors.py``), and the 5.0.0
  replacements created in their place - ``check_oaif_contract.py``, ``check_oaif_authority.py``,
  ``oaif6_vendor.py`` - were written at that same ``parents[3]`` index while naming their variable
  ``REPO`` and then reading ``REPO / "src"``, which resolves to ``src/src``. Those are repository
  anchors wearing a bootstrap's arithmetic; they now read the correct depth, so they leave the
  census instead of needing an exemption in it.

The 17 anchors now resolve through :func:`engineering.output_policy.checkout_root` /
:func:`engineering.output_policy.require_checkout` (14 and 3, counted with
``len(CONVERTED)`` below; the prose read 15 until the Genesis zonal reference scenario was routed on
2026-12-31, which was already one short of the ledger it describes), which is where the
``CHECKOUT_ROOT`` override and the ``CheckoutRequiredError`` diagnostic live. The helper is in that
root module rather than a new ``engineering/checkout.py`` because
``tests/test_package_layering.py::RootModuleEdgeTests`` pins the set of root modules and their import
inventory, and this lane does not own that file or ``docs/architecture/package-layering.md`` - adding
a root module is an owner's edit, not this lane's.

What this gate refuses, in order:

1. a literal repository-depth expression reappearing in the anchor population, or a new file joining
   it (the ledger is exact, so it only ever moves down);
2. an anchor module computing a root by *any* layout arithmetic (``parents[2]`` / ``parents[4]``
   re-entering a converted module would silently undo the fix);
3. a disagreement between the routed answer and the literal answer inside a checkout - the
   conversions must be behaviour-preserving, not merely census-preserving;
4. the helper drifting from the dispatcher's own checkout markers, which would let the two surfaces
   disagree about what "a checkout" means.
"""
from pathlib import Path
import ast
import os
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engineering import output_policy as helper  # noqa: E402

HELPER = "src/engineering/output_policy.py"

# Modules that read repository content from a root, with the routed function each now uses.
CONVERTED = {
    "src/engineering/integration/e06_lifecycle_campaign.py": "checkout_root",
    "src/engineering/integration/e07_reference_host.py": "checkout_root",
    "src/engineering/integration/oaif/authority.py": "checkout_root",
    # Joined the census with the wave-3 implementation merge (c906e4ac added the module with a
    # `PACKAGE_ROOT.parents[3]` anchor), which is the exact regression item 1 and 2 of the record
    # above refuse; it was routed rather than exempted, so BOOTSTRAP still holds only the two
    # script-entry-point import bootstraps.
    "src/engineering/integration/oaif/edition6_interop_ledger.py": "checkout_root",
    "src/engineering/local_exchange/__init__.py": "checkout_root",
    "src/engineering/local_exchange/cli.py": "checkout_root",
    "src/engineering/local_exchange/one_to_many.py": "checkout_root",
    "src/engineering/local_exchange/registry.py": "require_checkout",
    "src/engineering/local_exchange/studio_project.py": "checkout_root",
    "src/engineering/local_exchange/studio_protocol.py": "checkout_root",
    "src/engineering/pipeline/generate_independent_review_pack.py": "checkout_root",
    "src/engineering/pipeline/reconcile_completion.py": "require_checkout",
    "src/engineering/platform/sdv_classes.py": "checkout_root",
    # Joined the census with the Genesis zonal reference scenario (0d0367d7f added the module with two
    # `parents[3]` anchors, in `requirement_statuses` and as the `--studio-snapshot` default). Routed,
    # not exempted, on the same terms as `oaif/authority.py` above: the ledger is exact and only moves
    # down, so the two sites now ask the helper and BOOTSTRAP still holds only the two script-entry
    # import bootstraps.
    "src/engineering/simulation/genesis_reference_scenario.py": "checkout_root",
    "src/engineering/simulation/reference_host_campaign.py": "checkout_root",
    "src/engineering/simulation/reference_studio.py": "require_checkout",
    "src/engineering/simulation/reference_target_campaign.py": "checkout_root",
}

# Import bootstraps, not repository anchors: at this depth the index is `src`, and the line runs
# before `engineering` is importable, so no helper can be imported there. Recorded so that a change
# here is a decision rather than an accident.
BOOTSTRAP = {
    "src/engineering/tooling/verification/check_oaif_consumer_review.py",
    "src/engineering/tooling/verification/check_oaif_governed_history.py",
}

ROUTED = ("checkout_root", "require_checkout")


def tracked_engineering():
    out = subprocess.run(["git", "ls-files", "src/engineering"], capture_output=True, text=True,
                         check=True, cwd=ROOT).stdout.split()
    return sorted(rel.replace("\\", "/") for rel in out if rel.endswith(".py"))


def parents_subscripts(rel):
    """Constant-index ``.parents[n]`` expressions in a source file, as ints.

    AST rather than grep so the census counts arithmetic and not prose: the helper documents the old
    literal at length, and a gate that flinched at that would be trained to add an exemption.
    """
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"), filename=rel)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) \
                and node.value.attr == "parents":
            if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, int):
                found.append(node.slice.value)
    return found


def layout_sites():
    """Every remaining literal repository-depth expression in tracked source, as rel -> [depths]."""
    found = {}
    for rel in tracked_engineering():
        hits = [d for d in parents_subscripts(rel) if d == 3]
        if hits:
            found[rel] = hits
    return found


def routed_calls(rel):
    """The checkout-helper names a module imports from the root policy module, or calls."""
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"), filename=rel)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("output_policy"):
            imported.update(alias.name for alias in node.names)
    called = {n.func.id for n in ast.walk(tree)
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    return sorted((imported | called) & set(ROUTED))


class CheckoutAnchorLedgerTests(unittest.TestCase):
    def test_the_layout_census_only_shrinks(self):
        sites = layout_sites()
        self.assertEqual(sorted(sites), sorted(BOOTSTRAP),
                         "a module outside the recorded import-bootstrap set computes a repository "
                         "root from its own depth again; call engineering.output_policy.checkout_root "
                         "or require_checkout instead. Measured: "
                         + ", ".join(f"{k}:{v}" for k, v in sorted(sites.items())))
        self.assertEqual({k: len(v) for k, v in sites.items()},
                         {k: 1 for k in BOOTSTRAP},
                         "the import-bootstrap population grew; each of those is a script entry "
                         "point that must stay a single line")

    def test_the_grep_the_register_measures_agrees_with_the_ast(self):
        """Both measurements of the same census, so the reported numbers are reproducible."""
        out = subprocess.run(["git", "grep", "-n", "-F", "-e", "parents[3]", "--", "src/engineering"],
                             capture_output=True, text=True, cwd=ROOT)
        if out.returncode not in (0, 1):  # 1 means no match
            self.skipTest("git grep unavailable: " + out.stderr.strip())
        hits = {}
        prose_only = []
        for line in out.stdout.splitlines():
            # `git grep -n` emits path:N:text. Splitting on the first colon only left the line
            # number glued to the source text, so the comment filter below never saw a "#", and
            # without -F the pattern is a BRE bracket expression that matches "parents3" and
            # reports zero hits — a silent pass. Both readings are literal-aware now.
            parts = line.split(":", 2)
            if len(parts) < 3:
                continue
            rel, rest = parts[0].replace("\\", "/"), parts[2]
            if "parents[3]" not in rest or rest.lstrip().startswith("#"):
                continue
            # Same population as the structural reading, for the reason that reading states:
            # `parents_subscripts` walks AST "so the census counts arithmetic and not prose", and
            # `tracked_engineering` restricts to `.py`. The textual side had no such restriction, so
            # it began to disagree the moment `src/engineering/tooling/quality/skip-budget.json`
            # recorded a skip condition quoting this very grep command — prose in a generated register,
            # not a repository-depth expression. Counting it would have made the gate flinch at a
            # sentence, which is the failure mode this file already documents. The excluded matches are
            # reported below rather than dropped silently, so a real site in a non-Python file stays
            # visible instead of becoming an exemption.
            if not rel.endswith(".py"):
                prose_only.append(rel)
                continue
            hits.setdefault(rel, []).append(rest)
        self.assertTrue(hits, "the textual reading found no layout site at all: it has stopped measuring")
        self.assertFalse(set(hits) - set(tracked_engineering()),
                         "the textual reading counted a file the structural reading never walks, "
                         "so the two populations have drifted apart again")
        self.assertEqual({k: len(v) for k, v in hits.items()},
                         {k: len(v) for k, v in layout_sites().items()},
                         "the textual and structural readings of the layout census disagree")
        if prose_only:
            # Listed, not hidden: an exclusion a reader cannot see is an exemption.
            print("\nprose matches excluded from the layout census (not repository-depth expressions): "
                  + ", ".join(sorted(set(prose_only))))

    def test_every_converted_module_routes_through_the_helper(self):
        for rel, name in sorted(CONVERTED.items()):
            with self.subTest(module=rel):
                self.assertIn(name, routed_calls(rel), "this module no longer asks the shared helper "
                                                       "where the checkout is")
                self.assertEqual(parents_subscripts(rel), [],
                                 "a layout-depth expression reappeared in a converted anchor module")

    def test_the_ledger_covers_every_anchor_the_census_can_see(self):
        """A routed anchor in a module this list does not name is an unreviewed conversion."""
        users = {rel for rel in tracked_engineering() if rel != HELPER and routed_calls(rel)}
        self.assertEqual(users, set(CONVERTED),
                         "modules asking the helper for a checkout root drifted from the ledger: "
                         + ", ".join(sorted(users ^ set(CONVERTED))))

    def test_the_routed_answer_is_the_literal_answer_inside_a_checkout(self):
        """Behaviour preservation, measured rather than argued: root == parents[3] here."""
        self.assertTrue(helper.is_checkout(ROOT))
        for rel, name in sorted(CONVERTED.items()):
            with self.subTest(module=rel):
                self.assertEqual(helper.checkout_root(str(ROOT / rel)), ROOT)

    def test_the_default_depth_is_the_layout_the_anchors_used(self):
        self.assertEqual(helper.CHECKOUT_LAYOUT_DEPTH, 3)
        self.assertEqual(helper.checkout_root(ROOT / "src/engineering/simulation/x.py"), ROOT)

    def test_the_override_is_honoured_and_a_bad_override_is_refused(self):
        saved = helper.CHECKOUT_ROOT
        try:
            helper.CHECKOUT_ROOT = ROOT
            self.assertEqual(helper.checkout_root("C:/detached/site-packages/engineering/x/y.py"),
                             ROOT)
            self.assertEqual(helper.require_checkout(
                "C:/detached/site-packages/engineering/x/y.py"), ROOT)
            helper.CHECKOUT_ROOT = ROOT / "src"
            self.assertIsNone(
                helper._resolved_checkout("C:/detached/site-packages/engineering/x/y.py", False),
                "an override that is not a checkout was accepted as one")
            with self.assertRaises(helper.CheckoutRequiredError) as caught:
                helper.require_checkout("C:/detached/site-packages/engineering/x/y.py")
            self.assertIn("CHECKOUT_ROOT", str(caught.exception))
        finally:
            helper.CHECKOUT_ROOT = saved

    def test_an_import_time_anchor_never_borrows_the_working_directory(self):
        """A wheel installed elsewhere must not read the documents of whatever cwd it lands in."""
        saved = helper.CHECKOUT_ROOT
        previous = os.getcwd()
        try:
            helper.CHECKOUT_ROOT = None
            os.chdir(ROOT)
            detached = str(Path(sys.prefix) / "site-packages" / "engineering" / "x" / "y.py")
            self.assertNotEqual(helper.checkout_root(detached), ROOT,
                                "checkout_root consulted the working directory, so an installed "
                                "wheel would read an unrelated checkout")
            self.assertEqual(helper.require_checkout(detached), ROOT,
                             "require_checkout stopped answering for a command run from a checkout")
        finally:
            os.chdir(previous)
            helper.CHECKOUT_ROOT = saved

    def test_the_refusal_names_the_caller_action(self):
        saved = helper.CHECKOUT_ROOT
        previous = os.getcwd()
        try:
            helper.CHECKOUT_ROOT = None
            os.chdir(Path(os.environ.get("TEMP", "/tmp")))
            with self.assertRaises(helper.CheckoutRequiredError) as caught:
                helper.require_checkout("C:/detached/site-packages/engineering/x/y.py")
            message = str(caught.exception)
            for fragment in ("zarc checkout required", "README.md", "CHECKOUT_ROOT"):
                self.assertIn(fragment, message)
            self.assertIsInstance(caught.exception, FileNotFoundError)
        except FileNotFoundError:
            self.skipTest("no writable non-checkout directory on this host")
        finally:
            os.chdir(previous)
            helper.CHECKOUT_ROOT = saved

    def test_the_depth_arithmetic_now_lives_in_exactly_one_place(self):
        """The helper holds the layout assumption once, as the recorded depth and nothing else."""
        tree = ast.parse((ROOT / HELPER).read_text(encoding="utf-8"), filename=HELPER)
        subscripts = [n for n in ast.walk(tree) if isinstance(n, ast.Subscript)
                      and isinstance(n.value, ast.Attribute) and n.value.attr == "parents"]
        self.assertEqual(len(subscripts), 1, "the helper grew a second depth expression")
        self.assertIsInstance(subscripts[0].slice, ast.Name,
                              "the one remaining depth expression must read the recorded constant")
        self.assertEqual([d for d in parents_subscripts(HELPER)], [])

    def test_the_helper_agrees_with_the_dispatcher_markers(self):
        """Two surfaces must not hold different definitions of "this is a checkout"."""
        from engineering import cli
        self.assertTrue(helper.is_checkout(ROOT))
        self.assertTrue(cli._is_checkout(ROOT))
        self.assertFalse(helper.is_checkout(ROOT / "src"))
        self.assertFalse(cli._is_checkout(ROOT / "src"))
        self.assertIn("pyproject.toml", helper.CHECKOUT_MARKERS)
        self.assertIn("docs/requirements", cli.CHECKOUT_MARKER_DIRS)
        self.assertTrue((ROOT / "docs/requirements").is_dir())

    def test_the_helper_stays_outside_the_package_layering_census(self):
        """A root module is outside `package_census`, so routing the anchors there is census-free.

        This is why the conversions were possible at all: `tests/test_package_layering.py` pins exact
        per-edge counts in docs/architecture/package-layering.json, which this lane does not own.
        """
        from engineering.tooling.architecture import package_layering as layering
        src = ROOT / "src" / "engineering"
        self.assertNotIn("output_policy", layering.package_names(src))
        edges = layering.package_census(src)
        self.assertFalse([key for key in edges if "output_policy" in key],
                         "a package edge through the checkout helper appeared: "
                         + ", ".join(k for k in edges if "output_policy" in k))


if __name__ == "__main__":
    unittest.main()
