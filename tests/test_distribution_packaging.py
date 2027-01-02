"""Packaging boundary gate for the zarc-engineering distribution.

The installed module set must equal the declared public surface: no package
inside the surface may be dropped by the build, and nothing outside it may be
installed. A missing ``__init__.py`` used to remove a whole subpackage from the
wheel silently, so this gate pins the boundary positively and proves that it
fails on a breach. See ``docs/guides/python-packaging-boundary.md``.
"""
# SPDX-License-Identifier: Apache-2.0
import ast
import fnmatch
import atexit
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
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

# The certified build products, when the packaging gate supplies them. Set by
# .github/workflows/verify-distribution-packaging.yml; empty on a local run.
CERTIFIED_DIST = os.environ.get("ZARC_CERTIFIED_DIST", "")
REPEAT_DIST = os.environ.get("ZARC_REPEAT_DIST", "")
BUILD_PROVENANCE = os.environ.get("ZARC_BUILD_PROVENANCE", "")

WORKFLOWS = ROOT / ".github" / "workflows"
DEPENDENCIES = ROOT / ".github" / "dependencies"
PACKAGING_WORKFLOW = WORKFLOWS / "verify-distribution-packaging.yml"
BUILD_LOCK = DEPENDENCIES / "build-requirements.txt"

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
    "engineering.integration.oaif",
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
    "engineering.tooling.quality",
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


def package_data_table():
    """The [tool.setuptools.package-data] mapping, read the way the build reads it.

    Parsed from the declaration rather than from a built artifact so the claim is
    checkable without a build backend; ``WheelContentTests`` proves the same
    mapping against the built wheel. The fallback mirrors ``find_table`` because
    CPython 3.10 ships no TOML reader.
    """
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    if tomllib is not None:
        table = tomllib.loads(text).get("tool", {}).get("setuptools", {})
        return table.get("package-data", {})
    block = re.search(r"^\[tool\.setuptools\.package-data\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if block is None:
        return {}
    found = {}
    for line in block.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if key:
            if key.startswith('"') and key.endswith('"'):
                key = ast.literal_eval(key)
            found[key] = ast.literal_eval(value)
    return found


# A PEP 561 in-package marker: the only mechanism by which an installed package
# may advertise its annotations. Without it mypy and pyright treat the
# distribution as untyped no matter how many modules carry annotations.
TYPED_MARKERS = tuple(f"{name}/py.typed" for name in SURFACE_ROOTS)
# The single OAIF surface: one package, its pinned authority record, and every contract byte the
# record names as executed. Derived from the record rather than hand-copied, because a distribution
# that ships the reader without the bytes reports UNRESOLVED instead of verifying anything.
OAIF_PACKAGE = "engineering.integration.oaif"
OAIF7_PACKAGE = "engineering.integration"
OAIF7_VERSION = "engineering/integration/oaif7-version.txt"
OAIF_HOME = SRC / "engineering/integration/oaif"
_VENDORED_AUTHORITY = json.loads((OAIF_HOME / "authority.json").read_text(encoding="utf-8"))
OAIF_DATA = tuple([OAIF7_VERSION, "engineering/integration/oaif/authority.json"] +
                  [f"engineering/integration/oaif/contract/{rel}"
                   for rel in sorted(_VENDORED_AUTHORITY["executed_paths"])])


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
    """Use the certified artifacts when the gate supplies them, else build here.

    ``verify-distribution-packaging.yml`` provisions the declared build backend
    into a throwaway virtual environment, builds the wheel and source
    distribution there with a PEP 517 frontend, and passes the two output
    directories through ``ZARC_CERTIFIED_DIST`` / ``ZARC_REPEAT_DIST``. When
    those variables are set this suite must examine exactly those bytes: a
    second in-process build here would certify an artifact no one shipped.
    Without them (a local run of this module) the suite builds once itself.
    """
    if "wheel" in ARTIFACTS:
        return ARTIFACTS
    if CERTIFIED_DIST and REPEAT_DIST:
        ARTIFACTS["wheel"] = only_artifact(CERTIFIED_DIST, "*.whl")
        ARTIFACTS["sdist"] = only_artifact(CERTIFIED_DIST, "*.tar.gz")
        ARTIFACTS["repeat"] = {"wheel": only_artifact(REPEAT_DIST, "*.whl"),
                              "sdist": only_artifact(REPEAT_DIST, "*.tar.gz")}
        return ARTIFACTS
    ARTIFACTS["scratch"] = snapshot_scratch()
    atexit.register(remove_build_side_effects)
    ARTIFACTS["out"] = tempfile.mkdtemp(prefix="zarc-packaging-gate-")
    ARTIFACTS.update(build_distributions(ROOT, ARTIFACTS["out"], ("wheel", "sdist")))
    return ARTIFACTS


def only_artifact(directory, pattern):
    """The single artifact of a kind a build directory holds, or a hard failure."""
    matches = sorted(path for path in Path(directory).glob(pattern) if path.is_file())
    if len(matches) != 1:
        raise AssertionError(f"{directory} holds {len(matches)} files matching {pattern}: "
                             + ", ".join(path.name for path in matches))
    return matches[0]


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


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

    def test_the_vendored_contract_bytes_are_declared_and_match_their_pins(self):
        """Every byte authority.json names as executed reaches the wheel, and no other byte does.

        The patterns are graded against the declaration in pyproject.toml rather than against a
        second hand-copied list, so a pattern that grows beyond contract/ or drops a pinned file is
        caught here instead of at install time.
        """
        declared = package_data_table()
        self.assertEqual(set(declared), set(SURFACE_ROOTS) | {OAIF_PACKAGE, OAIF7_PACKAGE})
        self.assertEqual(declared[OAIF7_PACKAGE], ["oaif7-version.txt"])
        self.assertEqual((SRC / OAIF7_VERSION).read_bytes(), b"7.0.0\n",
                         "OAIF 7 VERSION must match the independent frozen upstream release")
        patterns = list(declared[OAIF_PACKAGE])
        escaped = [pat for pat in patterns
                   if pat != "authority.json" and not str(pat).startswith("contract/")]
        self.assertEqual(escaped, [],
                         f"a package-data pattern leaves the vendored contract subtree: {escaped}")
        on_disk = {rel for rel in (q.relative_to(OAIF_HOME).as_posix()
                                   for q in OAIF_HOME.rglob("*") if q.is_file())
                   if "__pycache__" not in rel.split("/")}
        covered = {rel for rel in on_disk
                   if any(fnmatch.fnmatchcase(rel, pat) for pat in patterns)}
        pinned = {"authority.json"} | {f"contract/{rel}"
                                       for rel in _VENDORED_AUTHORITY["executed_paths"]}
        self.assertEqual(sorted(pinned - covered), [],
                         "authority.json names contract bytes the build will not install")
        self.assertEqual(sorted(covered - pinned), [],
                         "package-data would install contract bytes no pin records")
        for rel in _VENDORED_AUTHORITY["executed_paths"]:
            row = _VENDORED_AUTHORITY["files"][rel]
            with self.subTest(path=rel):
                payload = (OAIF_HOME / "contract" / rel).read_bytes()
                self.assertEqual(len(payload), row["bytes"])
                self.assertEqual(hashlib.sha256(payload).hexdigest(), row["sha256"])

    def test_typed_markers_exist_for_both_surface_roots(self):
        """PEP 561: a marker file inside the top-level package, or no typing at all."""
        for path in TYPED_MARKERS:
            with self.subTest(marker=path):
                marker = SRC / path
                self.assertTrue(marker.is_file(),
                                f"src/{path} is absent, so the installed {path.split('/')[0]} "
                                "package advertises no type information to mypy or pyright")
                self.assertEqual(marker.stat().st_size, 0,
                                 f"src/{path} must stay an empty PEP 561 marker")
        declared = package_data_table()
        for path in TYPED_MARKERS:
            package, _, name = path.partition("/")
            with self.subTest(package=package):
                self.assertEqual(declared.get(package), [name],
                                 f"[tool.setuptools.package-data] does not declare {path}, so the "
                                 "build ships only .py files and the marker stays in the checkout")


    def test_documents_do_not_deny_the_surface_this_workflow_installs(self):
        # The packaging gate installs the certified wheel on the interpreter floor and executes
        # its console script, so prose that says wheel installation "is not supported" contradicts
        # the very job that runs it. What stays unsupported is the checkout-reading command class;
        # the documents must say that instead of denying the install.
        self.assertIn("bin/zarc --help", PACKAGING_WORKFLOW.read_text(encoding="utf-8"),
                      "the workflow no longer executes the installed console script; "
                      "re-read this claim before editing the documents")
        documents = {
            "README.md": (ROOT / "README.md").read_text(encoding="utf-8"),
            "docs/guides/python-packaging-boundary.md":
                (ROOT / "docs" / "guides" / "python-packaging-boundary.md").read_text(
                    encoding="utf-8"),
        }
        for name, text in documents.items():
            with self.subTest(document=name):
                self.assertNotIn("Standalone wheel installation is not supported", text,
                                 name + " denies an installation this workflow performs")
        readme = documents["README.md"]
        self.assertIn("zarc --help", readme, "README must name what the wheel does support")
        self.assertIn("schemas", readme, "README must still name what needs the checkout")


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
        # Only the typing markers and the exact declared OAIF authority data
        # may be installed in addition to Python modules.
        allowed_data = set(TYPED_MARKERS) | set(OAIF_DATA)
        unexpected = sorted(name for name in installed
                            if not name.endswith(".py") and name not in allowed_data)
        self.assertEqual(unexpected, [],
                         "the wheel installs content that is neither a Python module nor a "
                         "declared package-data file: " + ", ".join(unexpected))
        self.assertTrue(set(TYPED_MARKERS) <= installed,
                        "the wheel dropped its PEP 561 typing markers; the declared package data "
                        "is not reaching the install artifact")
        self.assertTrue(set(OAIF_DATA) <= installed,
                        "the wheel dropped pinned OAIF release authority data")
        with zipfile.ZipFile(artifact("wheel")) as archive:
            for path in OAIF_DATA:
                with self.subTest(path=path):
                    self.assertEqual(archive.read(path), (SRC / path).read_bytes())
        self.assertTrue(set(OAIF_DATA) <= wheel_record(artifact("wheel")))
        # The two documents inside src/engineering/services stay checkout-only;
        # no package data is declared for them.
        self.assertNotIn("engineering/services/README.md", installed)
        self.assertNotIn("engineering/services/signed-evidence.md", installed)

    def test_record_lists_the_installed_modules(self):
        shipped = wheel_modules(artifact("wheel"))
        self.assertTrue(shipped <= wheel_record(artifact("wheel")),
                        "RECORD does not list every installed module")

    def test_record_lists_the_typed_markers(self):
        """pip installs what RECORD names, so a marker outside RECORD never lands on disk."""
        record = wheel_record(artifact("wheel"))
        for path in TYPED_MARKERS:
            with self.subTest(marker=path):
                self.assertIn(path, record,
                              f"{path} is not in the wheel RECORD, so an installed tree has no "
                              "type information even though the checkout does")


def declared_runtime_requirements():
    """The distributions a fresh install is allowed to provide, from pyproject.toml.

    Text scan, like the rest of this module: the certified build environment runs
    these tests on the declared Python floor with only the backend installed, and
    CPython 3.10 ships no TOML reader. Only the ``[project]`` table counts, so an
    ``[project.optional-dependencies]`` group or an unrelated ``dependencies`` key
    cannot widen the allowance.
    """
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"^\[project\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if block is None:
        return set()
    entry = re.search(r"^dependencies\s*=\s*\[(.*?)\]", block.group(1), re.M | re.S)
    if entry is None:
        return set()
    names = set()
    for spec in re.findall(r"['\"]([^'\"]+)['\"]", entry.group(1)):
        match = re.match(r"\s*([A-Za-z0-9._-]+)", spec)
        if match:
            names.add(match.group(1).lower().replace("-", "_"))
    return names


def module_scope_imports(path):
    """The absolute top-level names a module file imports when it is loaded.

    Only statements in the file body count. A function that reaches a checkout
    tree, or a library that only the CI verification environment provides, imports
    it when called; that costs the caller a feature, not the module. A body-level
    import costs the installed artifact its ability to be imported at all.
    """
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    names = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def installed_import_gaps(where, packages):
    """``(module, top-level)`` pairs a clean install of the wheel cannot satisfy."""
    root = Path(where)
    allowed = (set(sys.stdlib_module_names) | set(SURFACE_ROOTS)
               | {name.replace("-", "_") for name in declared_runtime_requirements()})
    gaps = []
    for package in sorted(packages):
        directory = root.joinpath(*package.split("."))
        for module in sorted(directory.glob("*.py")):
            gaps += [(module.relative_to(root).as_posix(), name)
                     for name in sorted(module_scope_imports(module)) if name not in allowed]
    return gaps


# The wording README.md and the wheel Summary have to share. It is deliberately NOT "Standalone wheel
# installation is not supported": PackagingBoundaryTests
# .test_documents_do_not_deny_the_surface_this_workflow_installs forbids that sentence because
# .github/workflows/verify-distribution-packaging.yml installs the certified wheel on the interpreter
# floor and runs its console script, so prose that denies the install contradicts the job that performs
# it. What is unsupported is the checkout-reading command class, which is what both surfaces state.
CHECKOUT_BOUNDARY_PHRASE = "An installed wheel supports the console surface only"


class DistributionMetadataTests(unittest.TestCase):
    """The install-time contract is stated where an installing user reads it.

    Audit finding X1-027. ``README.md`` states the checkout boundary twice, yet
    the artifact a ``pip`` user can reach carries no such statement: the person who
    never opens the checkout was the only one left uninformed. The wheel's ``Summary`` — the one
    metadata line ``pip show`` and any index page always render — must now say it, in the same words
    the README uses. Those words describe what an installation cannot do rather than denying the
    installation, which is the distinction the boundary test above exists to keep.
    """

    def test_the_readme_and_the_wheel_metadata_make_the_same_statement(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(CHECKOUT_BOUNDARY_PHRASE, readme,
                      "README.md no longer states the boundary the metadata must match")
        summary = re.search(r"^Summary: (.*)$",
                            wheel_text(artifact("wheel"), ".dist-info/METADATA"), re.M)
        self.assertIsNotNone(summary, "the built wheel declares no Summary")
        self.assertIn(CHECKOUT_BOUNDARY_PHRASE, summary.group(1),
                      "the published wheel metadata hides the checkout requirement that "
                      f"README.md states: {summary.group(1)!r}")


class InstalledImportClosureTests(unittest.TestCase):
    """Every shipped module must import from the installed artifact alone.

    Audit finding X2-001. The wheel packages the ``engineering`` and ``website``
    trees only, and the distribution declares no runtime dependencies, so a
    body-level ``import simulation.…`` or ``import jsonschema`` inside a shipped
    module is an import that no install can satisfy: ``pip install`` succeeds, the
    console script runs, and the module raises ModuleNotFoundError. The repair is
    to defer those imports to the call that needs the checkout or the optional
    library, which is the pattern ``engineering.simulation.native_ecu``,
    ``native_ecu_renode`` and ``qemu_provider`` already use.
    """

    def test_no_shipped_module_imports_outside_the_installed_surface(self):
        gaps = installed_import_gaps(SRC, discover(SRC, repo_find_table()))
        self.assertEqual(gaps, [],
                         "wheel modules import a top-level the install does not provide: "
                         + ", ".join(f"{name}:{module}" for module, name in gaps))

    def test_the_census_reads_the_shipped_module_set(self):
        """A census that silently inspected nothing would pass forever."""
        packages = discover(SRC, repo_find_table())
        self.assertEqual(packages, set(EXPECTED_PACKAGES),
                         "the discovered package set and the recorded surface diverged")
        checked = sum(len(list(SRC.joinpath(*package.split(".")).glob("*.py")))
                      for package in packages)
        self.assertEqual(checked, len(module_paths(SRC, packages)),
                         "the import census did not walk every shipped module")
        self.assertGreaterEqual(checked, 400,
                                f"the import census read only {checked} modules; the certified "
                                "wheel ships hundreds, so the gate is not covering the artifact")

    def test_the_census_reports_a_body_level_import_of_an_unshipped_tree(self):
        """Negative control: the shape that broke the wheel must be detected."""
        root = Path(tempfile.mkdtemp(prefix="zarc-import-closure-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        (root / "product").mkdir()
        (root / "product" / "__init__.py").write_text("# Fixture package marker.\n", encoding="utf-8")
        (root / "product" / "shipped.py").write_text(
            "import json\nfrom pathlib import Path\n", encoding="utf-8")
        (root / "product" / "broken.py").write_text(
            "import simulation.vehicle.verify_stream\nfrom jsonschema import Draft202012Validator\n",
            encoding="utf-8")
        # A call-time import is the repaired shape: the module loads, the feature
        # needs the checkout, so it must not be reported here.
        (root / "product" / "deferred.py").write_text(
            "def run():\n    import simulation.renode.lab\n    return simulation.renode.lab\n",
            encoding="utf-8")
        self.assertEqual(installed_import_gaps(root, {"product"}),
                         [("product/broken.py", "jsonschema"), ("product/broken.py", "simulation")])


class SdistContentTests(unittest.TestCase):
    """The source distribution ships the same package tree and no native runtime."""

    def test_sdist_carries_the_declared_packages(self):
        members = sdist_members(artifact("sdist"))
        expected = {f"src/{path}" for path in module_paths(SRC, EXPECTED_PACKAGES) | set(OAIF_DATA)}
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


def declared_build_requires(pyproject_text=None):
    """The ``[build-system].requires`` entries as an exact name->version mapping.

    Parsed with a regular expression rather than ``tomllib`` because this module
    is executed by the certified build environment, which installs only the
    declared backend and the PEP 517 frontend, and by CPython 3.10, which ships
    no TOML reader. The same text scan the packaging gate runs in CI.
    """
    text = (pyproject_text if pyproject_text is not None
            else (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    match = re.search(r"^\[build-system\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if match is None:
        raise AssertionError("pyproject.toml declares no [build-system] table")
    block = re.search(r"requires\s*=\s*\[(.*?)\]", match.group(1), re.S)
    if block is None:
        raise AssertionError("the [build-system] table declares no requires")
    declared = dict(re.findall(r"['\"]([A-Za-z0-9._-]+)\s*==\s*([0-9][0-9A-Za-z.]*?)['\"]",
                               block.group(1)))
    loose = re.findall(r"['\"][A-Za-z0-9._-]+\s*(?:>=|<=|~=|>|<|!=)", block.group(1))
    if loose:
        raise AssertionError(f"build-system requires are not exact pins: {loose}")
    if "setuptools" not in declared:
        raise AssertionError("the declared build system pins no setuptools version")
    return declared


def lock_requirements(path):
    """name -> (version, hashes) for a hash-locked requirements file."""
    entries = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9._-]+)(?:\[[^\]]*\])?==([^\s]+)\s+(--hash=\S+.*)$", line)
        if match is None:
            raise AssertionError(f"{Path(path).name} has an unpinned line: {line}")
        entries[match.group(1).lower().replace("-", "_")] = (
            match.group(2), re.findall(r"--hash=([a-z0-9]+:[0-9a-f]+)", match.group(3)))
    return entries


def lock_is_hashed(path):
    """True when a lock file carries a hash on a requirement line.

    Prose in a header may quote `--hash=` while explaining why the lock has none, so
    only requirement lines decide. A whole-file substring search classified
    ci-python-tools-requirements.txt as a hash lock from its header, which documents
    that hashing one member would force pip to demand hashes for the unhashed docopt
    sdist; parsing its plain pins under a hash-lock reader then raised.
    """
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        entry = line.split("#", 1)[0]
        if "--hash=" in entry and re.search(r"[A-Za-z0-9._-]+\s*==", entry):
            return True
    return False


def plain_pins(path):
    """name -> version for the exact-pin members of a hash-free lock.

    Unlike `lock_requirements` this tolerates environment markers and non-requirement
    manifest lines, because it is used only to look up one name, never to assert that
    a file is a complete hash-verified closure.
    """
    pins = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        entry = line.split("#", 1)[0].split(";", 1)[0].strip()
        match = re.match(r"^([A-Za-z0-9._-]+)==([^\s]+)$", entry)
        if match:
            pins[match.group(1).lower().replace("-", "_")] = match.group(2)
    return pins


def backend_divergences(declared):
    """Every place the estate names a build backend other than `declared`."""
    problems = []
    lock = lock_requirements(BUILD_LOCK)
    backend = lock.get("setuptools")
    if backend is None:
        problems.append(f"{BUILD_LOCK.name} names no setuptools")
    elif backend[0] != declared["setuptools"]:
        problems.append(f"{BUILD_LOCK.name} pins setuptools=={backend[0]} but pyproject.toml "
                        f"declares {declared['setuptools']}")
    for name, (version, hashes) in sorted(lock.items()):
        if not hashes:
            problems.append(f"{BUILD_LOCK.name} entry {name}=={version} carries no hash")
    for path in sorted(DEPENDENCIES.glob("*.txt")):
        if path == BUILD_LOCK:
            continue
        if lock_is_hashed(path):
            for name, (version, _) in sorted(lock_requirements(path).items()):
                if name == "setuptools" and version != declared["setuptools"]:
                    problems.append(f"{path.name} pins setuptools=={version}, which is not the "
                                    f"declared build backend {declared['setuptools']}")
            continue
        # A hash-free file is in scope only for the backend cross-check: a strict
        # hash-lock reader would reject legitimate members here, and
        # verification-poppler-lock.txt is a .deb digest manifest, not a pip file, so
        # it simply yields no pins and stays out.
        version = plain_pins(path).get("setuptools")
        if version is not None and version != declared["setuptools"]:
            problems.append(f"{path.name} pins setuptools=={version}, which is not the "
                            f"declared build backend {declared['setuptools']}")
    workflow = PACKAGING_WORKFLOW.read_text(encoding="utf-8")
    for match in re.finditer(r"setuptools==([0-9][0-9A-Za-z.]*)", workflow):
        if match.group(1) != declared["setuptools"]:
            problems.append(f"{PACKAGING_WORKFLOW.name} names setuptools=="
                            f"{match.group(1)} directly; the version belongs in the lock only")
    if re.search(r"pip3?(?:3|\.py)?\s+[^|\n]*install[^|\n]*\bsetuptools\b", workflow):
        problems.append(f"{PACKAGING_WORKFLOW.name} installs setuptools outside the hash lock")
    return problems


def declared_extras(pyproject_text=None):
    """``[project.optional-dependencies]`` as ``{extra: [requirement, ...]}``.

    Read by text scan as well as ``tomllib`` because this module runs on CPython 3.10,
    which ships no TOML reader, and inside the certified build environment, which
    installs only the declared backend.
    """
    text = (pyproject_text if pyproject_text is not None
            else (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    if tomllib is not None:
        return tomllib.loads(text).get("project", {}).get("optional-dependencies", {})
    block = re.search(r"^\[project\.optional-dependencies\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if block is None:
        return {}
    found = {}
    for line in block.group(1).splitlines():
        key, _, value = line.split("#", 1)[0].partition("=")
        if not key.strip() or not value.strip():
            continue
        found[key.strip()] = ast.literal_eval(value.strip())
    return found


def required_dependencies_declared(pyproject_text=None):
    """The ``[project].dependencies`` entries, if any: the zero-runtime-dependency claim."""
    text = (pyproject_text if pyproject_text is not None
            else (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    if tomllib is not None:
        return list(tomllib.loads(text).get("project", {}).get("dependencies", []))
    block = re.search(r"^\[project\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if block is None:
        return []
    lines = re.findall(r"^\s*dependencies\s*=\s*(.*)$", block.group(1), re.M)
    return [entry for entry in lines if entry.strip() not in ("[]", "")]


def installed_import_names():
    """Every top-level module name imported anywhere in the declared installed surface.

    Walks all statements, so an import deferred into a function counts: that is the
    point. The wheel must not be able to reach a third-party library that nobody has
    adjudicated against a hashed manifest.
    """
    stdlib = set(getattr(sys, "stdlib_module_names", set()))
    names = set()
    for root in SURFACE_ROOTS:
        for path in sorted((SRC / root).rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                    names.add(node.module.split(".")[0])
    return {name for name in names
            if name not in stdlib and name not in SURFACE_ROOTS and not name.startswith("_")}


def import_sites(name, where=None):
    """Surface module paths (relative to ``src/``) that import top-level ``name`` anywhere.

    Walks every statement, like ``installed_import_names``, so a deferred in-function import is
    reported at the file that performs it. Used to prove an adjudication covers the code that
    actually reaches the name instead of a remembered file list.
    """
    root = SRC if where is None else Path(where)
    hits = set()
    for surface in SURFACE_ROOTS:
        for path in sorted((root / surface).rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import) and any(
                        alias.name.split(".")[0] == name for alias in node.names):
                    hits.add(path.relative_to(root).as_posix())
                elif (isinstance(node, ast.ImportFrom) and not node.level and node.module
                        and node.module.split(".")[0] == name):
                    hits.add(path.relative_to(root).as_posix())
    return sorted(hits)


# Import names the checkout provides but the wheel does not install: ``simulation`` and
# its generated ROS/observability modules live outside ``src/`` (see the packaging
# boundary above), so reaching them is a checkout-only capability.
CHECKOUT_ONLY_IMPORTS = frozenset({"simulation", "vehicle_observations",
                                   "zarc_service_fixture_interfaces"})

# Libraries the installed surface imports and a hashed manifest pins, but which are not
# offered as an extra: ``torch==2.13.0+cpu`` resolves from the PyTorch CPU index rather
# than the default one, and an extra naming it would advertise an install that cannot
# succeed. ``google`` is the protobuf namespace, pinned as ``protobuf``. ``mdfreader`` is
# a direct pin of the studio-mdf lock (``mdfreader[fallback]==4.8.1``) that only the
# local-lab peer imports, so it stays manifest-only.
#
# PyYAML is deliberately in neither register. Every key here is an import name the
# installed surface actually uses, and since 2026-12-27 no module under ``src/`` imports
# ``yaml`` at all, so there is no name to adjudicate -- the library is pinned in
# ``platform-verification-requirements.txt`` for the checkout harness only. Putting it
# here would resurrect the claim that the installed surface reaches it.
PINNED_BUT_UNDECLARED = {
    "google": ("native-verification-requirements.txt", "protobuf"),
    "zmq": ("zeromq-verification-requirements.txt", "pyzmq"),
    "torch": ("inference-verification-requirements.txt", "torch"),
    "mdfreader": ("studio-mdf-verification-requirements.txt", "mdfreader"),
}

# Adapter inputs with no hashed manifest in this repository at all, measured as the
# absence of any pin line naming them across .github/dependencies/. The command that
# needs one imports it inside the function and refuses when it is absent.
# ``mdfreader`` was in this set until the pin-line search below was written for it and
# found ``mdfreader[fallback]==4.8.1`` in studio-mdf-verification-requirements.txt:7.
UNPINNED_ADAPTER_IMPORTS = frozenset({"aioquic", "carla", "cyclonedds", "fmpy", "grpc",
                                      "osi3", "paho", "pxr", "rclpy",
                                      "websockets", "zenoh"})

# Two further names the installed surface reaches are not Python packages at all, so neither the
# extra list nor ``UNPINNED_ADAPTER_IMPORTS`` can describe them honestly. ``clr`` is the Python.NET
# interop host a licensed Typhoon HIL installation ships, and ``TyphoonHIL`` is that vendor's ASAM
# XIL 2.1 C# assembly namespace; the assemblies are added with ``clr.AddReference`` from a vendor
# directory the operator names, not resolved from an index. Measured at this revision: no
# requirement line under ``.github/dependencies/`` names ``clr``, ``TyphoonHIL`` or ``pythonnet``
# (``manifest_pin_sites`` of each -> ``[]``), and the only surface module that imports either name
# is ``engineering/platform/xil_native.py``, inside ``_load_testbench`` and behind the refusal
# ``expected installed Typhoon XILVersion_2.1.0/C# SDK``. They are recorded apart from the eleven
# adapter libraries because the absence is of a different kind -- no hashed manifest could pin a
# vendor assembly -- and because that set is published in the guide as an exactly-eleven list.
# ``test_the_vendor_assembly_imports_are_measured_absences`` re-runs all three measurements.
VENDOR_ASSEMBLY_IMPORTS = frozenset({"clr", "TyphoonHIL"})

# Each extra restates the root pins of exactly one hashed manifest, under the import
# names the installed modules use. docs/guides/python-packaging-boundary.md publishes
# the same map; extra_divergences reports where the two sides stop agreeing.
#
# `verification` maps three of the four roots of its lock. PyYAML is the fourth and was
# withdrawn on 2026-12-27: the module that imported it at module scope,
# `src/engineering/integration/oaif_candidate/source.py`, left the tree with the 2.0.0-era
# candidate reader, so no installed module reaches the library and the extra would have
# advertised a dependency the wheel's own surface never uses. The lock keeps its pin for
# the checkout harness (`tests/test_gate_restoration.py`), which is a provisioning fact
# about `.github/`, not about `[project.optional-dependencies]`.
EXTRA_PROVENANCE = {
    "verification": ("platform-verification-requirements.txt",
                     {"jsonschema": "jsonschema", "referencing": "referencing",
                      "cryptography": "cryptography", "lxml": "lxml"}),
    "coverage": ("verification-requirements.txt", {"coverage": "coverage"}),
    "mdf": ("studio-mdf-verification-requirements.txt",
            {"asammdf": "asammdf", "numpy": "numpy"}),
}


def requirement_split(requirement):
    """``('Name', '1.2.3')`` from an exact pin, or ``(None, reason)`` when it is not one."""
    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^;\s]+)$", requirement.strip())
    if match is None:
        return None, f"{requirement!r} is not an exact =="
    return match.group(1), match.group(2)


def manifest_pin_sites(name):
    """``file:line`` for every requirement line in .github/dependencies/ naming ``name``.

    Only requirement lines count: a header may discuss a library it does not pin, which
    is the same trap ``lock_is_hashed`` records for ``--hash=`` prose. An extras bracket
    is accepted because the studio-mdf lock pins ``mdfreader[fallback]==4.8.1``.
    """
    pattern = re.compile(r"^[ \t]*" + re.escape(name) + r"[A-Za-z0-9._-]*"
                         r"(\[[^\]]*\])?\s*==", re.I)
    sites = []
    for path in sorted(DEPENDENCIES.glob("*")):
        for number, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1):
            if pattern.match(line):
                sites.append(f"{path.name}:{number}")
    return sites


def extra_divergences(extras, provenance=None):
    """Every way ``extras`` stops restating the manifests, as messages.

    ``provenance`` is a parameter so the negative control can prove this check fails on
    a stale pin instead of silently accepting one.
    """
    register = EXTRA_PROVENANCE if provenance is None else provenance
    problems = []
    for extra in sorted(set(extras) - set(register)):
        problems.append(f"extra {extra!r} has no manifest provenance recorded")
    for extra, entries in sorted(register.items()):
        if extra not in extras:
            problems.append(f"pyproject.toml declares no {extra!r} extra although the "
                            "provenance register does")
            continue
        manifest, imports = entries
        path = DEPENDENCIES / manifest
        if not path.is_file():
            problems.append(f"extra {extra!r} cites {manifest}, which does not exist")
            continue
        hashed = lock_is_hashed(path)
        pinned = lock_requirements(path) if hashed else plain_pins(path)
        for requirement in extras[extra]:
            name, detail = requirement_split(requirement)
            if name is None:
                problems.append(f"extra {extra!r}: {detail}")
                continue
            key = name.lower().replace("-", "_")
            if key not in pinned:
                problems.append(f"{manifest} pins nothing named {name!r}, so the "
                                f"{extra!r} extra advertises an unpinned dependency")
                continue
            version = pinned[key][0] if hashed else pinned[key]
            if version != detail:
                problems.append(f"{manifest} pins {name}=={version} but the {extra!r} "
                                f"extra declares {detail}")
            if hashed and not pinned[key][1]:
                problems.append(f"{manifest} entry {name}=={version} carries no hash")
            if key not in imports:
                problems.append(f"extra {extra!r} declares {name!r}, which the provenance "
                                "register does not map to an import name")
    return problems


class BuildBackendAgreementTests(unittest.TestCase):
    """One authoritative build path: declaration, hash lock and gate agree.

    Audit finding H-07. The dependabot bump ``bad15845`` edited
    ``[build-system].requires`` only, so ``pyproject.toml`` declared setuptools
    84.2.1 while ``.github/dependencies/build-requirements.txt`` pinned 84.1.0 and
    the packaging gate installed 84.1.0 by hand: the certified wheel was built by
    a backend the declaration did not name, and a PEP 517 user building from the
    sdist got a different one. These tests make that state unrepresentable rather
    than merely documented.
    """

    def test_the_declaration_is_a_set_of_exact_pins(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        declared = declared_build_requires(text)
        self.assertEqual(text.count("setuptools=="), 1,
                         "pyproject.toml names a setuptools version more than once")
        self.assertEqual(re.search(r'build-backend\s*=\s*"([^"]+)"', text).group(1),
                         "setuptools.build_meta")

    def test_the_certified_lock_equals_the_declaration(self):
        problems = backend_divergences(declared_build_requires())
        self.assertEqual(problems, [], "build backend divergence: " + "; ".join(problems))

    def test_no_other_workflow_builds_a_distribution(self):
        """The packaging gate is the estate's only distribution build path."""
        offenders = []
        for path in sorted(WORKFLOWS.glob("*.yml")):
            if path == PACKAGING_WORKFLOW:
                continue
            text = path.read_text(encoding="utf-8")
            for pattern in (r"python3?\s+(-B\s+)?setup\.py", r"bdist_wheel",
                            r"pip3?\s[^\n]*\bwheel\b", r"python3?\s+-m\s+build\b",
                            r"--no-build-isolation", r"pip3?\s[^\n]*install\s+(-e\s+)?\.\s"):
                if re.search(pattern, text):
                    offenders.append(f"{path.name}:{pattern}")
        self.assertEqual(offenders, [],
                         "a second distribution build path exists: " + ", ".join(offenders))

    def test_the_gate_installs_the_backend_from_the_lock_only(self):
        workflow = PACKAGING_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("build-requirements.txt", workflow,
                      "the packaging gate no longer provisions from the hash lock")
        self.assertIn("--require-hashes", workflow)
        self.assertIn("-m build", workflow,
                      "the packaging gate no longer builds through a PEP 517 frontend")

    def test_the_agreement_check_detects_a_divergent_lock(self):
        """Negative control: a stale lock must be reported, not tolerated."""
        problems = backend_divergences({"setuptools": "0.0.0"})
        self.assertTrue(problems, "a bogus declared backend produced no divergence")
        self.assertIn("build-requirements.txt", " ".join(problems))


class DeclaredDependencyAgreementTests(unittest.TestCase):
    """What the installed surface can import, stated in metadata and pinned to evidence.

    Three claims, each measured rather than narrated: the wheel requires nothing at
    install time; every extra restates a manifest that already exists and pins the same
    version; and every third-party name reachable from an installed module is
    adjudicated in exactly one bucket. The guide
    (``docs/guides/python-packaging-boundary.md``) publishes the same map for readers.
    """

    GUIDE = ROOT / "docs" / "guides" / "python-packaging-boundary.md"

    def test_no_required_runtime_dependency_is_declared(self):
        self.assertEqual(required_dependencies_declared(), [],
                         "pyproject.toml now declares a required runtime dependency; the "
                         "zero-install-time-dependency claim in the guide and README has to "
                         "be withdrawn in the same change")
        guide = self.GUIDE.read_text(encoding="utf-8")
        self.assertIn("no required runtime dependency", guide,
                      "the guide no longer states the dependency posture the metadata implements")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("no required runtime dependency", readme,
                      "README no longer states the dependency posture next to the install route")

    def test_every_extra_restates_its_manifest(self):
        problems = extra_divergences(declared_extras())
        self.assertEqual(problems, [],
                         "the declared extras stopped agreeing with the hashed manifests:\n"
                         + "\n".join(problems))

    def test_every_extra_import_is_used_by_the_installed_surface(self):
        census = installed_import_names()
        for extra, (_, imports) in sorted(EXTRA_PROVENANCE.items()):
            for name, module in sorted(imports.items()):
                with self.subTest(extra=extra, library=name):
                    self.assertIn(module, census,
                                  f"{extra!r} declares {name!r} for the import name "
                                  f"{module!r}, which no installed module imports")

    def test_every_import_name_is_adjudicated(self):
        census = installed_import_names()
        declared = {module for _, (_, imports) in EXTRA_PROVENANCE.items()
                    for module in imports.values()}
        mapped = declared | set(PINNED_BUT_UNDECLARED) | set(UNPINNED_ADAPTER_IMPORTS) \
            | set(VENDOR_ASSEMBLY_IMPORTS) | set(CHECKOUT_ONLY_IMPORTS)
        self.assertEqual(sorted(census - mapped), [],
                         "these imported names have no manifest provenance and no recorded "
                         "absence: " + ", ".join(sorted(census - mapped)))
        self.assertEqual(sorted((mapped - CHECKOUT_ONLY_IMPORTS) - census), [],
                         "the provenance register names a library the installed surface no "
                         "longer imports; withdraw it here and in the guide together: "
                         + ", ".join(sorted((mapped - CHECKOUT_ONLY_IMPORTS) - census)))

    def test_the_pinned_but_undeclared_libraries_are_pinned_where_claimed(self):
        for module, (manifest, distribution) in sorted(PINNED_BUT_UNDECLARED.items()):
            with self.subTest(library=module):
                path = DEPENDENCIES / manifest
                self.assertTrue(path.is_file(), f"{manifest} does not exist")
                pins = plain_pins(path) if not lock_is_hashed(path) else {
                    name: value[0] for name, value in lock_requirements(path).items()}
                self.assertIn(distribution.lower().replace("-", "_"), pins,
                              f"{manifest} does not pin {distribution}, so the guide's claim "
                              f"that {module!r} is provisioned there is false")

    def test_the_recorded_absences_are_measured_absences(self):
        """The guide's "no manifest pins it" list must be a search result, not a memory.

        ``docs/guides/python-packaging-boundary.md`` claims eleven adapter libraries have
        no pin line anywhere under ``.github/dependencies/``. This is the measurement that
        claim rests on: an earlier draft of the same paragraph listed ``mdfreader``, which
        the studio-mdf lock pins as ``mdfreader[fallback]==4.8.1``.
        """
        for name in sorted(UNPINNED_ADAPTER_IMPORTS):
            with self.subTest(library=name):
                self.assertEqual(manifest_pin_sites(name), [],
                                 f"{name} is listed as having no hashed manifest, but a "
                                 "requirement line names it")
        guide = self.GUIDE.read_text(encoding="utf-8")
        self.assertIn("Eleven adapter libraries", guide,
                      "the guide no longer states the count this set measures")
        self.assertNotIn("Twelve adapter libraries", guide,
                         "the guide still claims a twelve-name absence set")
        marker = "in any file under `.github/dependencies/`:"
        self.assertIn(marker, guide, "the guide no longer lists its no-manifest set")
        listed = set(re.findall(r"`([a-z0-9_.-]+)`", guide.split(marker, 1)[1].split("\n\n")[0]))
        self.assertEqual(listed, set(UNPINNED_ADAPTER_IMPORTS),
                         "the guide's no-manifest list and UNPINNED_ADAPTER_IMPORTS "
                         f"disagree: guide-only {sorted(listed - set(UNPINNED_ADAPTER_IMPORTS))}, "
                         f"set-only {sorted(set(UNPINNED_ADAPTER_IMPORTS) - listed)}")
        for module, (manifest, distribution) in sorted(PINNED_BUT_UNDECLARED.items()):
            with self.subTest(library=module):
                self.assertTrue(any(site.startswith(manifest)
                                    for site in manifest_pin_sites(distribution)),
                                f"{manifest} does not pin {distribution}")

    def test_the_vendor_assembly_imports_are_measured_absences(self):
        """The vendor-assembly register must be a search result about real call sites.

        Each name here is claimed to be unprovisionable rather than merely unpinned, so the
        register is re-measured three ways: no requirement line under ``.github/dependencies/``
        names it, nor names the Python distribution that would host the interop host; the
        installed surface really imports it, and from exactly the module the claim names; and the
        import stays deferred inside a function, so importing the module from a clean wheel does
        not require a vendor installation. The guide must publish the same pair of names.
        """
        for module in sorted(VENDOR_ASSEMBLY_IMPORTS):
            with self.subTest(library=module):
                self.assertEqual(manifest_pin_sites(module), [],
                                 f"{module} is adjudicated as provisioned by nothing, but a "
                                 "requirement line under .github/dependencies/ names it")
                sites = import_sites(module)
                self.assertEqual(sites, ["engineering/platform/xil_native.py"],
                                 f"{module!r} is recorded as a vendor assembly the native XIL "
                                 f"client alone reaches; measured importers: {sites}")
        self.assertEqual(manifest_pin_sites("pythonnet"), [],
                         "a manifest now provisions Python.NET, so `clr` is an ordinary adapter "
                         "name and belongs in UNPINNED_ADAPTER_IMPORTS instead of here")
        body = module_scope_imports(SRC / "engineering/platform/xil_native.py")
        self.assertEqual(sorted(body & set(VENDOR_ASSEMBLY_IMPORTS)), [],
                         "the native XIL client imports a vendor assembly at module scope, so an "
                         "installed wheel can no longer be imported without the vendor host")
        guide = self.GUIDE.read_text(encoding="utf-8")
        marker = "Two vendor-installed assemblies"
        self.assertIn(marker, guide,
                      "the guide no longer publishes the vendor-assembly absence this register "
                      "claims")
        block = guide.split(marker, 1)[1].split("\n\n")[0]
        for module in sorted(VENDOR_ASSEMBLY_IMPORTS):
            with self.subTest(guide=module):
                self.assertIn("`" + module + "`", block,
                              f"the guide's vendor-assembly paragraph does not name {module}")

    def test_the_guide_maps_every_manifest(self):
        guide = self.GUIDE.read_text(encoding="utf-8")
        manifests = sorted(DEPENDENCIES.glob("*"))
        # Ten manifests at this revision. The walk is over a directory listing, so it is vacuous
        # when the listing is empty: moving `.github/dependencies` aside made this leg print
        # `Ran 1 test ... OK` without checking a single name against the guide.
        self.assertGreater(len(manifests), 1,
                           "no dependency manifest is present, so the guide is certified to map "
                           "an empty set")
        for path in manifests:
            with self.subTest(manifest=path.name):
                self.assertIn(path.name, guide,
                              f"{path.name} is provisioned by CI but the dependency map in "
                              "docs/guides/python-packaging-boundary.md does not name it")

    def test_a_stale_or_invented_extra_pin_is_reported(self):
        """Negative control: the agreement check must fail on a drifted or invented pin."""
        invented = dict(declared_extras())
        invented["verification"] = ["jsonschema==0.0.0", "not-a-package==1.2.3"]
        problems = extra_divergences(invented)
        joined = "\n".join(problems)
        self.assertIn("jsonschema", joined)
        self.assertIn("0.0.0", joined)
        self.assertTrue(any("not-a-package" in problem for problem in problems),
                        "an extra naming an unpinned library was accepted")
        missing = {extra: entries for extra, entries in declared_extras().items()
                   if extra != "mdf"}
        self.assertTrue(any("mdf" in problem for problem in extra_divergences(missing)),
                        "a withdrawn extra was accepted silently")


class PythonFloorContractTests(unittest.TestCase):
    """``requires-python`` names the interpreter CI actually executes (finding M-19).

    The floor is proven by two jobs, both wired into the consolidated run:
    ``smoke-test.yml`` ``declared_python_floor`` runs the named repository
    self-checks and byte-compiles every tracked module on it, and this gate's
    ``python-floor`` job installs the certified wheel on it and imports the
    installed console entry target. These tests fail if either job stops using the
    declared floor, which is how a floor could go unverified again.
    """

    @staticmethod
    def declared_python_spec():
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        match = re.search(r'requires-python\s*=\s*"([^"]+)"', text)
        assert match is not None, "pyproject.toml declares no requires-python"
        return match.group(1)

    def test_the_floor_is_executed_by_the_smoke_gate(self):
        spec = self.declared_python_spec()
        floor = re.match(r">=\s*(\d+\.\d+)", spec)
        self.assertIsNotNone(floor, f"requires-python {spec!r} has no >= lower bound")
        smoke = (WORKFLOWS / "smoke-test.yml").read_text(encoding="utf-8")
        job = re.search(r"^  declared_python_floor:\n(.*?)(?=^  [a-z]|\Z)", smoke, re.M | re.S)
        self.assertIsNotNone(job, "smoke-test.yml has no declared_python_floor job")
        self.assertIn(f"python-version: '{floor.group(1)}'", job.group(1),
                      f"the floor job no longer selects the declared interpreter "
                      f"{floor.group(1)!r}")
        self.assertIn("tests.test_python_api_compatibility", job.group(1),
                      "the floor job no longer runs the interpreter-contract self-check")
        self.assertIn("py_compile", job.group(1),
                      "the floor job no longer byte-compiles the tracked modules")
        main = (WORKFLOWS / "main-verification.yml").read_text(encoding="utf-8")
        self.assertRegex(main, r"(?s)smoke-test:\n\s+uses: \./\.github/workflows/smoke-test\.yml",
                         "smoke-test.yml is not admitted by the consolidated run, so the floor "
                         "job above executes nowhere")

    def test_the_packaging_gate_installs_the_wheel_on_the_floor(self):
        workflow = PACKAGING_WORKFLOW.read_text(encoding="utf-8")
        floor = re.match(r">=\s*(\d+\.\d+)", self.declared_python_spec()).group(1)
        self.assertRegex(workflow, r"(?m)^  python-floor:\n",
                         "the packaging gate has no python-floor job; the certified wheel is "
                         "never installed on the declared floor interpreter")
        job = re.search(r"(?sm)^  python-floor:\n(.*?)(?=^  [a-z]|\Z)", workflow)
        self.assertIsNotNone(job)
        self.assertIn(f"python-version: '{floor}'", job.group(1),
                      f"the packaging floor job does not select the declared floor {floor!r}")
        self.assertIn("ZARC_FLOOR_INSTALL", workflow,
                      "the floor job no longer hands the installed prefix to the gate")

    def test_the_wheel_metadata_carries_the_declared_interpreter(self):
        metadata = wheel_text(artifact("wheel"), ".dist-info/METADATA")
        match = re.search(r"^Requires-Python: (.+)$", metadata, re.M)
        self.assertIsNotNone(match, "the built wheel declares no Requires-Python")
        self.assertEqual(match.group(1).strip(), self.declared_python_spec(),
                         "the published wheel metadata contradicts pyproject.toml")


class ReproducibleArtifactTests(unittest.TestCase):
    """One revision builds one artifact, and the gate proves it (finding M-20).

    In CI the packaging gate builds the distribution twice from the same revision
    with ``SOURCE_DATE_EPOCH`` pinned to that revision's commit timestamp, and this
    test compares the two products: the wheel must be byte-identical, and the
    source distribution must carry identical member names and payloads. The wheel
    is the published artifact, so it is compared byte-for-byte; a tar member
    records the filesystem mtime of the file it was built from, so the source
    archive is compared on content, which is the claim that actually holds.

    The wheel half runs only where the gate supplies the two build trees. With
    ``ZARC_CERTIFIED_DIST``/``ZARC_REPEAT_DIST`` unset — a local run — it skips
    rather than rebuilding twice here, because an in-process pair would certify an
    artifact nobody shipped and the package directive forbids a local build.
    """

    @staticmethod
    def _pair():
        """The two wheels and two source distributions to compare, plus any scratch tree.

        The sixth element is the directory this helper created and the caller must
        remove, or ``None`` when the gate supplied the artifacts. It is never
        ``ZARC_REPEAT_DIST``: the repeat build is a build tree of the gate, and an
        unconditional ``rmtree(Path(second).parent)`` deleted it on the boundary job,
        so the later ``find build/dist build/dist-repeat build/sbom`` step failed with
        "No such file or directory" while every test in this suite reported ok.
        """
        if CERTIFIED_DIST and REPEAT_DIST:
            return ARTIFACTS["wheel"], ARTIFACTS["repeat"]["wheel"], \
                ARTIFACTS["sdist"], ARTIFACTS["repeat"]["sdist"], "certified", None
        out = tempfile.mkdtemp(prefix="zarc-packaging-repeat-")
        os.environ.setdefault("SOURCE_DATE_EPOCH", "1700000000")
        built = build_distributions(ROOT, out, ("wheel", "sdist"))
        return (ARTIFACTS["wheel"], built["wheel"], ARTIFACTS["sdist"], built["sdist"],
                "in-process", out)

    @unittest.skipUnless(CERTIFIED_DIST and REPEAT_DIST,
                         "a byte-identical wheel needs two builds of one revision, and the "
                         "campaign directive for this package forbids building locally; the "
                         "comparison is executed by verify-distribution-packaging.yml job "
                         "boundary, which exports ZARC_CERTIFIED_DIST and ZARC_REPEAT_DIST and "
                         "also runs `cmp` in the step 'Compare the repeated build byte for "
                         "byte'. Locally this assertion is NOT MEASURED, not passed.")
    def test_the_wheel_is_byte_identical_across_two_builds(self):
        ensure_distribution()
        first, second, _, _, how, scratch = self._pair()
        if scratch is not None:
            self.addCleanup(shutil.rmtree, scratch, ignore_errors=True)
        left, right = file_sha256(first), file_sha256(second)
        if left != right:
            a = zipfile.ZipFile(first).infolist()
            b = zipfile.ZipFile(second).infolist()
            detail = [f"{x.filename}: ({x.date_time},{x.CRC},{x.compress_size}) != "
                      f"({y.date_time},{y.CRC},{y.compress_size})"
                      for x, y in zip(a, b)
                      if (x.filename, x.date_time, x.CRC) != (y.filename, y.date_time, y.CRC)]
            raise self.failureException(
                f"the {how} wheel is not reproducible: " + "; ".join(detail[:10]))
        self.assertEqual(left, right)
        self.assertEqual(Path(first).name, Path(second).name,
                         "two builds of one revision produced different artifact names")

    def test_the_source_distribution_content_is_stable(self):
        ensure_distribution()
        _, _, first, second, _, scratch = self._pair()
        if scratch is not None:
            self.addCleanup(shutil.rmtree, scratch, ignore_errors=True)
        with tarfile.open(first) as left, tarfile.open(second) as right:
            self.assertEqual(sorted(left.getnames()), sorted(right.getnames()),
                             "the two source distributions ship different member sets")
            for name in sorted(left.getnames()):
                if not left.getmember(name).isfile():
                    continue
                self.assertEqual(
                    hashlib.sha256(left.extractfile(name).read()).hexdigest(),
                    hashlib.sha256(right.extractfile(name).read()).hexdigest(),
                    f"{name} differs between the two source distributions")

    def test_the_provenance_record_describes_the_artifacts_on_disk(self):
        if not BUILD_PROVENANCE:
            self.skipTest("ZARC_BUILD_PROVENANCE is set by the packaging gate; a local run "
                          "has no provenance record to reconcile")
        record = json.loads(Path(BUILD_PROVENANCE).read_text(encoding="utf-8"))
        self.assertEqual(record["schema"], "zarc.build-provenance/1")
        self.assertGreater(int(record["source_date_epoch"]), 0,
                           "SOURCE_DATE_EPOCH was not derived from the revision")
        for kind, path in (("certified", artifact("wheel")), ("repeat", ARTIFACTS["repeat"]["wheel"])):
            entry = record["artifacts"][kind][Path(path).name]
            self.assertEqual(entry["sha256"], file_sha256(path),
                             f"the provenance record's {kind} digest is not the shipped wheel")
        self.assertFalse(record["signature"]["signed"],
                         "the record claims a signature the gate does not produce")
        self.assertFalse(record["publication"]["published"],
                         "the record claims publication the gate never performs")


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


class ContainerEvidenceStepTests(unittest.TestCase):
    """The container recipe must stay inside the container (2026-12-18 defect).

    The lab-image step that records the workspace inventories ran the ``dpkg-query``
    redirect on the runner host instead of inside the image, so the job died with
    ``/home/runner/work/_temp/<uuid>.sh: line 12:
    /lab/out/workspace-evidence/host-packages.tsv: No such file or directory`` —
    measured in run 50394356475 (single-workflow rerun at pre-main ``6ea56cbc``) and
    in the consolidated candidate 50394881456 at ``21a56f8d``, job 155484332288.

    Cause, reproduced locally against a stubbed ``docker`` binary: the step passed the
    recipe as a single-quoted ``bash -c '...'`` argument, and an apostrophe in the
    comment inside that argument ("dpkg's") closed it early. The container received
    only the lines up to the apostrophe; the remaining lines became host shell. Because
    a second apostrophe ("repo's") reopened the quoting, the payload stayed
    quote-balanced overall, so a parity check finds nothing — the defect is the
    host/container quote boundary, not an odd quote count. The same reproduction shows
    the fixed form handing the whole recipe to the container and writing nothing on the
    host.
    """

    INLINE_PAYLOAD = re.compile(r"docker run[^\n]*-c '")

    def test_no_step_hands_the_container_an_inline_quoted_script(self):
        offenders = []
        for workflow in sorted(WORKFLOWS.glob("*.yml")):
            if self.INLINE_PAYLOAD.search(workflow.read_text(encoding="utf-8")):
                offenders.append(workflow.name)
        self.assertEqual(
            offenders, [],
            "these workflows hand the container a multi-line recipe as a single-quoted -c "
            "argument, where one apostrophe in the payload moves the rest of it onto the "
            "runner host; feed the script on stdin with a quoted heredoc instead")

    def test_the_evidence_step_feeds_the_container_on_stdin(self):
        text = PACKAGING_WORKFLOW.read_text(encoding="utf-8")
        # Membership is tested inside an expression, not with assertIn: a failure there
        # renders the whole workflow file into the job log.
        self.assertTrue("-euo pipefail -s" in text,
                        "the container recipe must reach bash through stdin")
        self.assertTrue("<<'CONTAINER'" in text,
                        "the heredoc must be quoted so ${binary:Package} reaches dpkg")
        self.assertTrue("docker run --rm -i" in text,
                        "without -i the container cannot read the script from stdin")

    def test_the_step_proves_the_host_inventory_was_recorded_in_the_image(self):
        # Absent this, a recipe that stops reaching the container loses the file silently:
        # the 2026-12-18 defect produced no host-packages.tsv at all and the step still
        # reached the checkout-row assertions.
        text = PACKAGING_WORKFLOW.read_text(encoding="utf-8")
        self.assertTrue("host-packages.tsv is absent" in text,
                        "the step must fail when the dpkg query did not run in the image")
        self.assertTrue("dpkg rows" in text,
                        "the host inventory must be counted, not just created")


class LabImageWorktreeContextTests(unittest.TestCase):
    """The lab image must build from a checkout whose `.git` is a pointer file.

    `docker/dockerfile` copied the whole build context and then read the revision from the
    repository inside it. In a linked git worktree the checkout holds a ~50-byte `.git` file
    saying `gitdir: <parent>/.git/worktrees/<name>`, and BuildKit copies that file without the
    directory it points at, so the copied tree is not a repository: `git -C /lab/repo rev-parse
    HEAD` exits non-zero and the build aborts. CI never saw this because `actions/checkout`
    produces a full clone. The revision is now supplied to the layer and only discovered from
    the tree when the tree can answer for itself.
    """

    DOCKERFILE = ROOT / "docker" / "dockerfile"
    RESOLVER = ROOT / "docker" / "resolve-source-rev.sh"
    BUILDER = ROOT / "docker" / "build-lab-image.sh"

    @staticmethod
    def _shell_candidates():
        """Every POSIX shell worth trying, in PATH order, then Git-for-Windows' own bash.

        `shutil.which("bash")` on Windows can resolve to the WSL launcher, which is a `bash`
        that cannot start when no distro is installed. The recipe is a shell script, so the
        probe below decides which interpreter is actually usable rather than trusting PATH.
        """
        candidates = [shutil.which(name) for name in ("bash", "sh")]
        git = shutil.which("git")
        if git:
            install = Path(git).resolve().parents[1]
            candidates += [str(install / "bin" / "bash.exe"),
                           str(install / "usr" / "bin" / "sh.exe")]
        return dict.fromkeys(candidate for candidate in candidates if candidate)

    @classmethod
    def posix_shell(cls):
        """A shell that really runs `printf`, or None when this host has none."""
        for candidate in cls._shell_candidates():
            try:
                probe = subprocess.run([candidate, "-c", "printf ok"], capture_output=True,
                                       text=True, timeout=60)
            except (OSError, subprocess.TimeoutExpired):
                continue
            if probe.returncode == 0 and probe.stdout.strip() == "ok":
                return candidate
        return None

    def run_shell(self, script, *arguments, **environment):
        shell = self.posix_shell()
        if shell is None:
            self.fail("the lab image recipe is a POSIX shell script and no usable bash or sh "
                      "could be started on this host; install a POSIX shell rather than "
                      "letting this check pass unrun")
        env = {**os.environ, **environment}
        return subprocess.run([shell, str(script), *arguments], capture_output=True,
                              text=True, env=env)

    def test_recipe_no_longer_requires_a_repository_in_the_context(self):
        text = self.DOCKERFILE.read_text(encoding="utf-8")
        self.assertNotIn('git -C "${LAB_REPO}" rev-parse HEAD > /opt/source-commit.txt', text,
                         "the unguarded rev-parse is the aborting layer this row removed")
        self.assertIn("ARG SOURCE_REV", text, "the revision must be an input, not a tree fact")
        self.assertIn("resolve-source-rev.sh", text,
                      "the layer must delegate to the resolver the tests exercise")

    def test_pointer_file_context_is_refused_by_name_and_writes_nothing(self):
        # Reproduces the reported state: .git is a gitfile whose target was never copied.
        with tempfile.TemporaryDirectory() as root:
            tree = Path(root) / "tree"
            tree.mkdir()
            (tree / "f.txt").write_text("x\n", encoding="utf-8")
            (tree / ".git").write_text(
                "gitdir: " + str(Path(root) / "absent-parent" / ".git" / "worktrees" / "t") + "\n",
                encoding="utf-8")
            out = Path(root) / "source-commit.txt"
            result = self.run_shell(self.RESOLVER, str(tree), str(out), SOURCE_REV="")
            self.assertNotEqual(0, result.returncode,
                                "a context with no repository and no SOURCE_REV must refuse")
            self.assertIn("SOURCE_REV", result.stderr)
            self.assertFalse(out.exists(), "a refused layer must not write a revision file")

    def test_explicit_revision_resolves_a_pointer_file_context(self):
        # Positive control for the refusal above: the same tree builds once the revision is given.
        with tempfile.TemporaryDirectory() as root:
            tree = Path(root) / "tree"
            tree.mkdir()
            (tree / ".git").write_text("gitdir: " + str(Path(root) / "absent") + "\n",
                                       encoding="utf-8")
            out = Path(root) / "source-commit.txt"
            result = self.run_shell(self.RESOLVER, str(tree), str(out),
                                    SOURCE_REV="1234567890abcdef1234567890abcdef12345678")
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual("1234567890abcdef1234567890abcdef12345678",
                             out.read_text(encoding="utf-8").strip())
            self.assertIn("no .git directory", result.stdout,
                          "the message must say the clean-tree check moved to the host")

    def test_a_real_repository_still_resolves_without_the_build_argument(self):
        # The other half of the contract: a full checkout keeps working with no extra input.
        if not shutil.which("git"):
            self.fail("git is required to build the lab image; it is missing on this host")
        with tempfile.TemporaryDirectory() as root:
            repo = Path(root) / "repo"
            repo.mkdir()
            for argv in (["init", "-q"], ["config", "user.email", "t@example.com"],
                         ["config", "user.name", "t"]):
                subprocess.run(["git", *argv], cwd=repo, check=True)
            (repo / "a.txt").write_text("x\n", encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-qm", "x"], cwd=repo, check=True)
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True,
                                  text=True, check=True).stdout.strip()
            out = Path(root) / "source-commit.txt"
            result = self.run_shell(self.RESOLVER, str(repo), str(out), SOURCE_REV="")
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(head, out.read_text(encoding="utf-8").strip())
            self.assertIn("context is a repository", result.stdout)

    def test_builder_hands_the_revision_and_timestamp_to_the_recipe(self):
        # `--print-command` proves the wiring without a daemon; it runs in the real checkout,
        # which is exactly the state whose revision the image must record.
        declared = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                  text=True).stdout.strip()
        shell = self.posix_shell()
        if shell is None:
            self.fail("no usable POSIX shell on this host to run the lab image builder")
        printed = subprocess.run([shell, str(self.BUILDER), "--print-command"], cwd=ROOT,
                                 capture_output=True, text=True)
        self.assertEqual(0, printed.returncode, printed.stdout + printed.stderr)
        command = printed.stdout
        self.assertIn("--build-arg", command)
        self.assertIn(f"SOURCE_REV={declared}", command,
                      "the builder must pass the checkout revision the recipe cannot read")
        self.assertIn("SOURCE_DATE_EPOCH=", command,
                      "the reproducible-build timestamp must survive the wrapper")
        self.assertIn("docker/dockerfile", command)
        text = self.BUILDER.read_text(encoding="utf-8")
        self.assertIn("git worktree add --detach", text,
                      "the worktree-context mode is what a CI job builds from")
        self.assertIn("git worktree remove", text, "a throwaway context must be cleaned up")

    def test_readme_states_the_worktree_caveat_and_the_builder(self):
        # The documented local build is what a reviewer follows; it used to promise a clean
        # tracked tree from an image layer that could not read one.
        text = (ROOT / "docker" / "README.md").read_text(encoding="utf-8")
        self.assertIn("docker/build-lab-image.sh", text)
        self.assertIn("worktree", text.lower())


if __name__ == "__main__":
    unittest.main()
