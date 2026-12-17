"""Packaging boundary gate for the zarc-engineering distribution.

The installed module set must equal the declared public surface: no package
inside the surface may be dropped by the build, and nothing outside it may be
installed. A missing ``__init__.py`` used to remove a whole subpackage from the
wheel silently, so this gate pins the boundary positively and proves that it
fails on a breach. See ``docs/guides/python-packaging-boundary.md``.
"""
# SPDX-License-Identifier: Apache-2.0
import ast
import atexit
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

try:  # Python 3.11 and later
    import tomllib
except ModuleNotFoundError:  # Python 3.10 ships no standard TOML reader
    tomllib = None

from setuptools import build_meta
from setuptools import find_packages

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
BUILD = ROOT / "build"

# The declared installed surface, named positively by pyproject.toml. Changing
# it is a public-surface change and needs the guide updated in the same review.
SURFACE_ROOTS = ("engineering", "website")

# Trees under src/ that are deliberately not installable Python. They are named
# in the build exclusion list too, so absence is a decision rather than a side
# effect of a missing package marker.
NOT_PACKAGED_ROOTS = ("runtime",)

# The package set the build is expected to produce at this revision.
EXPECTED_PACKAGES = frozenset({
    "engineering",
    "engineering.integration",
    "engineering.integration.oaif_consumer",
    "engineering.local_exchange",
    "engineering.pipeline",
    "engineering.platform",
    "engineering.services",
    "engineering.simulation",
    "engineering.tooling",
    "engineering.tooling.architecture",
    "engineering.tooling.dependencies",
    "engineering.tooling.evidence",
    "engineering.tooling.governance",
    "engineering.tooling.pipeline",
    "engineering.tooling.publication",
    "engineering.tooling.requirements",
    "engineering.tooling.simulation",
    "engineering.tooling.studio",
    "engineering.tooling.verification",
    "website",
    "website.locales",
})

# A source distribution is allowed to carry the checkout documents below and
# the package tree. ``tests/test*.py`` arrives through the distutils sdist
# default; the wheel, which is the install artifact, carries none of it.
# NOTICE is a root redistribution document (Apache-2.0 section 4(d) and the
# LICENSING.md dual-posture rule); setuptools carries it into the sdist like
# the LICENSE files, so it belongs in the documented allowance.
SDIST_EXTRA_ALLOWANCE = ("pyproject.toml", "README.md", "AUTHORS.md", "LICENSE", "LICENSE-MIT",
                         "NOTICE", "PKG-INFO", "setup.cfg")

ARTIFACTS = {}


def find_table(text):
    """The [tool.setuptools.packages.find] keys, parsed the way the build reads them."""
    if tomllib is not None:
        table = tomllib.loads(text).get("tool", {}).get("setuptools", {})
        found = table.get("packages", {}).get("find")
        if found is None:
            raise AssertionError("pyproject.toml declares no [tool.setuptools.packages.find]")
        return found
    block = re.search(r"^\[tool\.setuptools\.packages\.find\]\n(.*?)(?=^\[|\Z)",
                      text, re.M | re.S)
    if block is None:
        raise AssertionError("pyproject.toml has no [tool.setuptools.packages.find] table")
    found = {}
    for line in block.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not key:
            continue
        found[key] = value == "true" if key == "namespaces" else ast.literal_eval(value)
    return found


def repo_find_table():
    return find_table((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def discover(where, find):
    """The packages the configured build would install from a source root."""
    return set(find_packages(where=where, include=tuple(find.get("include", ())),
                            exclude=tuple(find.get("exclude", ()))))


def module_paths(where, packages):
    """Every module file of the named packages, relative to the source root."""
    root = Path(where)
    paths = set()
    for package in sorted(packages):
        directory = root.joinpath(*package.split("."))
        paths |= {path.relative_to(root).as_posix() for path in directory.glob("*.py")}
    return paths


def package_directories(where):
    """Directories holding a package marker, relative to the source root."""
    root = Path(where)
    return {path.parent.relative_to(root).as_posix() for path in root.rglob("__init__.py")}


def surface_directories(where):
    """Directories holding modules inside the declared surface."""
    root = Path(where)
    found = set()
    for name in SURFACE_ROOTS:
        base = root / name
        if not base.is_dir():
            continue
        found |= {path.parent.relative_to(root).as_posix()
                  for path in base.rglob("*.py")}
    return found


def wheel_modules(path):
    """Archive paths of every Python module inside a built wheel."""
    with zipfile.ZipFile(path) as archive:
        return {name for name in archive.namelist() if name.endswith(".py")}


def wheel_record(path):
    """The paths a wheel itself declares as its installed content."""
    with zipfile.ZipFile(path) as archive:
        name = next(entry for entry in archive.namelist() if entry.endswith(".dist-info/RECORD"))
        record = archive.read(name).decode("utf-8")
    return {line.split(",")[0] for line in record.splitlines() if line.strip()}


def wheel_text(path, suffix):
    with zipfile.ZipFile(path) as archive:
        return archive.read(next(entry for entry in archive.namelist()
                                 if entry.endswith(suffix))).decode("utf-8")


def sdist_members(path):
    """Paths inside a built source distribution, relative to its project root."""
    with tarfile.open(path) as archive:
        files = [member.name for member in archive.getmembers() if member.isfile()]
    prefix = files[0].split("/")[0]
    return {name[len(prefix) + 1:] for name in files}


@contextmanager
def working_directory(path):
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def snapshot_scratch():
    """Repository build side effects that must be removed again afterwards.

    Only entries this gate creates are deleted; a checkout may already hold
    unrelated output under ``build/``.
    """
    existing = sorted(os.listdir(BUILD)) if BUILD.is_dir() else None
    egg_info = {str(path) for path in list(ROOT.glob("*/*.egg-info")) + list(ROOT.glob("*.egg-info"))}
    return existing, egg_info


def clean_scratch(before):
    existing, egg_info = before
    if BUILD.is_dir():
        if existing is None:
            shutil.rmtree(BUILD)
        else:
            for name in sorted(set(os.listdir(BUILD)) - set(existing)):
                target = BUILD / name
                shutil.rmtree(target) if target.is_dir() else target.unlink()
    for path in list(ROOT.glob("*/*.egg-info")) + list(ROOT.glob("*.egg-info")):
        if str(path) not in egg_info:
            shutil.rmtree(path)


def purge_stale_output(project_root):
    """Remove generated trees that would otherwise leak into a rebuilt artifact.

    ``bdist_wheel`` zips whatever sits under ``build/lib``, so a module left by
    an earlier build would still appear installed after its package marker was
    deleted. Stale egg-info does the same to a source archive.
    """
    for pattern in ("build/lib", "build/lib.*", "build/bdist.*", "build/temp.*",
                    "*.egg-info", "src/*.egg-info"):
        for path in project_root.glob(pattern):
            shutil.rmtree(path) if path.is_dir() else path.unlink()


def build_distributions(project_root, out_dir, kinds=("wheel",)):
    """Build the named artifacts without build isolation and return their paths."""
    purge_stale_output(project_root)
    built = {}
    with working_directory(project_root):
        if "wheel" in kinds:
            built["wheel"] = Path(out_dir) / build_meta.build_wheel(out_dir)
        if "sdist" in kinds:
            built["sdist"] = Path(out_dir) / build_meta.build_sdist(out_dir)
    return built


def ensure_distribution():
    """Build the real distribution once per run; a build failure fails the gate."""
    if "wheel" in ARTIFACTS:
        return ARTIFACTS
    ARTIFACTS["scratch"] = snapshot_scratch()
    atexit.register(remove_build_side_effects)
    ARTIFACTS["out"] = tempfile.mkdtemp(prefix="zarc-packaging-gate-")
    ARTIFACTS.update(build_distributions(ROOT, ARTIFACTS["out"], ("wheel", "sdist")))
    return ARTIFACTS


def remove_build_side_effects():
    """Leave no build output behind beyond what the checkout already held."""
    scratch = ARTIFACTS.pop("scratch", None)
    if scratch is not None:
        clean_scratch(scratch)
    out = ARTIFACTS.pop("out", None)
    if out is not None:
        shutil.rmtree(out, ignore_errors=True)


def artifact(kind):
    """The named built artifact of this repository, built once per run."""
    return ensure_distribution()[kind]


def fixture_project(root):
    """A minimal project carrying the same boundary rules as this repository."""
    product = root / "src" / "product"
    (product / "internal").mkdir(parents=True)
    (product / "__init__.py").write_text("# Fixture package marker.\n", encoding="utf-8")
    (product / "shipped.py").write_text("VALUE = 1\n", encoding="utf-8")
    # A subpackage with modules and no marker: the silent-drop shape.
    (product / "internal" / "dropped.py").write_text("VALUE = 2\n", encoding="utf-8")
    native = root / "src" / "native_only"
    native.mkdir()
    (native / "__init__.py").write_text("# Fixture package marker.\n", encoding="utf-8")
    (native / "leaked.py").write_text("VALUE = 3\n", encoding="utf-8")
    (root / "pyproject.toml").write_text(
        "[build-system]\nrequires = ['setuptools']\nbuild-backend = 'setuptools.build_meta'\n"
        "\n[project]\nname = 'zarc-fixture'\nversion = '0.1.0'\n"
        "\n[tool.setuptools.packages.find]\nwhere = ['src']\n"
        'include = ["product*"]\nexclude = ["native_only*"]\nnamespaces = false\n',
        encoding="utf-8")
    return root


class PackagingBoundaryTests(unittest.TestCase):
    """The boundary is declared, and the checkout matches the declaration."""

    def test_boundary_is_declared_positively(self):
        find = repo_find_table()
        self.assertEqual(find.get("where"), ["src"], "packages must be found under src/")
        self.assertEqual(sorted(find.get("include", [])),
                         sorted(f"{name}*" for name in SURFACE_ROOTS),
                         "the installed surface must be named by the include patterns")
        for name in NOT_PACKAGED_ROOTS:
            with self.subTest(root=name):
                self.assertIn(f"{name}*", find.get("exclude", []),
                              f"src/{name} must be excluded by name, not by omission")
        self.assertIs(find.get("namespaces"), False,
                      "namespace discovery would widen the installed surface silently")

    def test_python_310_fallback_accepts_commented_boundary_table(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        expected = {"where": ["src"], "include": ["engineering*", "website*"],
                    "exclude": ["runtime*"], "namespaces": False}
        with patch.dict(find_table.__globals__, {"tomllib": None}):
            self.assertEqual(find_table(text), expected)
            self.assertEqual(find_table('[tool.setuptools.packages.find]\n  # comment\n'
                                        'where = ["src"]\n\nnamespaces = true\n'),
                             {"where": ["src"], "namespaces": True})
            with self.assertRaises(AssertionError):
                find_table('[project]\nname = "fixture"\n')

    def test_discovery_matches_the_recorded_public_surface(self):
        find = repo_find_table()
        discovered = discover(SRC, find)
        self.assertEqual(discovered, set(EXPECTED_PACKAGES),
                         "the packaged package set changed; the declared surface in "
                         "docs/guides/python-packaging-boundary.md must change with it")
        self.assertIn("engineering.platform", discovered,
                      "engineering.platform must stay installable (audit ZARC-REV-000007)")

    def test_no_surface_package_is_undiscoverable(self):
        find = repo_find_table()
        discovered = {package.replace(".", "/") for package in discover(SRC, find)}
        unmarked = sorted(surface_directories(SRC) - package_directories(SRC))
        self.assertEqual(unmarked, [],
                         "package directories without __init__.py are not packaged: "
                         + ", ".join(unmarked))
        self.assertEqual(discovered & surface_directories(SRC), surface_directories(SRC),
                         "a package directory inside the surface was not discovered")

    def test_native_runtime_tree_stays_out_of_the_surface(self):
        for name in NOT_PACKAGED_ROOTS:
            with self.subTest(root=name):
                self.assertTrue((SRC / name).is_dir(),
                                f"src/{name} is named as an exclusion but does not exist")
                self.assertFalse([package for package in discover(SRC, repo_find_table())
                                  if package.split(".")[0] == name])


class WheelContentTests(unittest.TestCase):
    """What the built install artifact actually contains."""

    def test_wheel_installs_every_declared_module(self):
        expected = module_paths(SRC, EXPECTED_PACKAGES)
        shipped = wheel_modules(artifact("wheel"))
        self.assertTrue(expected, "the declared surface resolved to no modules")
        self.assertEqual(expected - shipped, set(),
                         "the wheel silently dropped modules present in the checkout")
        self.assertIn("engineering/platform/__init__.py", shipped)
        platform = [name for name in shipped if name.startswith("engineering/platform/")]
        self.assertGreaterEqual(len(platform), 71,
                                "the platform package fell below its audited module count")

    def test_wheel_carries_nothing_outside_the_declared_surface(self):
        shipped = wheel_modules(artifact("wheel"))
        tops = {name.split("/")[0] for name in shipped}
        self.assertEqual(tops, set(SURFACE_ROOTS), f"unexpected installed roots: {tops}")
        for prefix in tuple(f"{name}/" for name in NOT_PACKAGED_ROOTS) + (
                "tests/", "docs/", "simulation/", "interfaces/", "website_assets/"):
            with self.subTest(prefix=prefix):
                self.assertEqual([name for name in shipped if name.startswith(prefix)], [])
        self.assertEqual(wheel_text(artifact("wheel"), ".dist-info/top_level.txt").split(),
                         list(SURFACE_ROOTS))

    def test_declared_console_script_resolves_inside_the_wheel(self):
        entry_points = wheel_text(artifact("wheel"), ".dist-info/entry_points.txt")
        targets = re.findall(r"=\s*([A-Za-z_][\w.]*)", entry_points)
        self.assertTrue(targets, "the wheel declares no console script")
        record = wheel_record(artifact("wheel"))
        for target in targets:
            with self.subTest(target=target):
                installed = [name for name in record
                             if name == "/".join(target.split(".")[:2]) + ".py"
                             or name.startswith("/".join(target.split(".")[:2]) + "/")]
                self.assertTrue(installed, f"{target} is not installed by the wheel")

    def test_no_undeclared_content_is_installed(self):
        with zipfile.ZipFile(artifact("wheel")) as archive:
            entries = set(archive.namelist())
        installed = {name for name in entries if ".dist-info" not in name}
        self.assertTrue(all(name.endswith(".py") for name in installed),
                        "the wheel installs content that is not a Python module: "
                        + ", ".join(sorted(n for n in installed if not n.endswith(".py"))))
        # The two documents inside src/engineering/services stay checkout-only;
        # no package data is declared for them.
        self.assertNotIn("engineering/services/README.md", installed)
        self.assertNotIn("engineering/services/signed-evidence.md", installed)

    def test_record_lists_the_installed_modules(self):
        shipped = wheel_modules(artifact("wheel"))
        self.assertTrue(shipped <= wheel_record(artifact("wheel")),
                        "RECORD does not list every installed module")


class SdistContentTests(unittest.TestCase):
    """The source distribution ships the same package tree and no native runtime."""

    def test_sdist_carries_the_declared_packages(self):
        members = sdist_members(artifact("sdist"))
        expected = {f"src/{path}" for path in module_paths(SRC, EXPECTED_PACKAGES)}
        self.assertEqual(expected - members, set(),
                         "the source distribution dropped declared package modules")

    def test_sdist_excludes_the_native_runtime_tree(self):
        self.assertEqual([name for name in sdist_members(artifact("sdist"))
                          if name.startswith("src/runtime/")], [],
                         "native runtime sources must not enter the distribution")

    def test_sdist_content_stays_inside_the_documented_allowance(self):
        allowed = set(SURFACE_ROOTS) | {"src"}
        extras = sorted(name for name in sdist_members(artifact("sdist"))
                        if not (name.split("/")[0] in allowed
                                or name in SDIST_EXTRA_ALLOWANCE
                                or name.endswith(".egg-info/PKG-INFO")
                                or name.startswith("tests/")
                                or ".egg-info/" in name))
        self.assertEqual(extras, [], "unexpected content in the source distribution")


class GateDetectsBreachesTests(unittest.TestCase):
    """Negative cases: the assertions above must fail on a real boundary breach."""

    def setUp(self):
        root = Path(tempfile.mkdtemp(prefix="zarc-packaging-fixture-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.root = fixture_project(root)
        self.out = root / "dist"
        self.out.mkdir()

    def find(self):
        return find_table((self.root / "pyproject.toml").read_text(encoding="utf-8"))

    def test_a_package_without_a_marker_is_reported_as_dropped(self):
        self.assertEqual(discover(self.root / "src", self.find()), {"product"},
                         "fixture discovery diverged from the repository behaviour")
        shipped = build_distributions(self.root, str(self.out))["wheel"]
        shipped = wheel_modules(shipped)
        self.assertNotIn("product/internal/dropped.py", shipped,
                         "the build stopped dropping unmarked packages")
        on_disk = {path.relative_to(self.root / "src").as_posix()
                   for path in (self.root / "src").rglob("*.py")}
        # This is the comparison WheelContentTests makes against the real tree.
        self.assertEqual(on_disk - shipped,
                         {"product/internal/dropped.py", "native_only/__init__.py",
                          "native_only/leaked.py"},
                         "the drop/leak comparison does not detect a missing package")

    def test_the_same_check_passes_once_the_marker_exists(self):
        (self.root / "src" / "product" / "internal" / "__init__.py").write_text(
            "# Fixture package marker.\n", encoding="utf-8")
        self.assertEqual(discover(self.root / "src", self.find()),
                         {"product", "product.internal"})
        shipped = wheel_modules(build_distributions(self.root, str(self.out))["wheel"])
        self.assertIn("product/internal/dropped.py", shipped)
        self.assertNotIn("native_only/leaked.py", shipped)

    def test_an_over_broad_include_leaks_an_excluded_root(self):
        text = (self.root / "pyproject.toml").read_text(encoding="utf-8")
        breached = text.replace('include = ["product*"]',
                                'include = ["product*", "native_only*"]').replace(
                                    'exclude = ["native_only*"]', 'exclude = []')
        self.assertNotEqual(breached, text, "the fixture breach was not applied")
        (self.root / "pyproject.toml").write_text(breached, encoding="utf-8")
        find = self.find()
        self.assertEqual(find.get("exclude"), [])
        self.assertEqual(discover(self.root / "src", find), {"product", "native_only"})
        shipped = wheel_modules(build_distributions(self.root, str(self.out))["wheel"])
        self.assertIn("native_only/leaked.py", shipped,
                      "removing the exclusion did not leak the excluded tree")
        self.assertEqual({name.split("/")[0] for name in shipped}, {"product", "native_only"},
                         "the installed-root assertion would not report the leak")


if __name__ == "__main__":
    unittest.main()
