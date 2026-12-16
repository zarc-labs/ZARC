# SPDX-License-Identifier: Apache-2.0
"""Programme B track B01 inventory gate for the portable runtime core.

The B01 audit found the portable core already implemented and wired into the
ZarcNative package, the host CTest suite and CI. This gate keeps that wiring
from drifting silently:

* every portable C/C++ source under src/runtime/core/src is referenced by a
  CMake library target (package library, execution binding or the optional
  trust provider);
* every module regression test under src/runtime/core/tests is registered as
  an executable or test in the host or package CMake projects, except the
  recorded standalone CI harnesses;
* every module that owns a regression test also contributes its source to the
  delivered zarc_native library, so a tested module cannot leave the package;
* every header named in the installed inventory lists exists on disk.

The checks run in process without a compiler, so they gate any host. They do
not claim target behaviour, physical timing or product acceptance.
"""
from pathlib import Path
import re
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
CORE = REPO_ROOT / "src" / "runtime" / "core"
PACKAGE_CMAKE = CORE / "CMakeLists.txt"
HOST_CMAKE = CORE / "tests" / "CMakeLists.txt"

# Sources deliberately built outside the zarc_native library target, each with
# the reason recorded in the CMake projects themselves.
SOURCE_TARGETS = {
    "execution_c.cpp": "zarc_native_execution (stable C ABI for the C++ layer)",
    "native_trust_openssl.c": "zarc_native_trust (selected OpenSSL provider)",
}

# Test translation units not registered in either CMake project, with reason.
STANDALONE_TEST_HARNESS = {
    # Compiled directly by the verify-native-core CI workflow as a standalone
    # release-mode negative check; it is a shared assertion helper, not a test.
    "test_check.c": "standalone CI release-mode check harness",
}


def _read(path):
    return path.read_text(encoding="utf-8")


def _library_sources(text, target):
    match = re.search(
        r"add_library\(\s*" + re.escape(target) + r"\s+([A-Za-z0-9_./ \n]+)\)", text)
    if match is None:
        return set()
    return {name for name in match.group(1).split() if name.endswith((".c", ".cpp"))}


class PortableCoreSourceWiringTests(unittest.TestCase):
    def test_every_portable_source_is_built_by_a_cmake_target(self):
        package = _read(PACKAGE_CMAKE)
        built = (_library_sources(package, "zarc_native")
                 | _library_sources(package, "zarc_native_execution")
                 | _library_sources(package, "zarc_native_trust"))
        built = {Path(name).name for name in built}
        on_disk = {p.name for p in (CORE / "src").iterdir()
                   if p.suffix in (".c", ".cpp")}
        unbuilt = sorted(on_disk - built - set(SOURCE_TARGETS))
        self.assertEqual(unbuilt, [],
                         "portable sources absent from every CMake target: %s"
                         % unbuilt)
        stale = sorted(built - on_disk - set(SOURCE_TARGETS))
        self.assertEqual(stale, [],
                         "CMake targets name sources that no longer exist: %s"
                         % stale)


class ModuleTestRegistrationTests(unittest.TestCase):
    def _registered_names(self):
        text = _read(HOST_CMAKE) + "\n" + _read(PACKAGE_CMAKE)
        registered = set(re.findall(r"[\w.]+", text))
        # foreach(module ...) entries register test_<module>.c implicitly.
        foreach = re.search(
            r"foreach\(module(.*?)\)", _read(HOST_CMAKE), re.DOTALL)
        self.assertIsNotNone(foreach, "module foreach loop disappeared")
        modules = foreach.group(1).split()
        return registered, {"test_%s.c" % m for m in modules}

    def test_every_module_test_is_registered(self):
        registered, implied = self._registered_names()
        orphans = sorted(
            p.name for p in (CORE / "tests").glob("test_*.c")
            if p.name not in registered and p.name not in implied
            and p.name not in STANDALONE_TEST_HARNESS)
        self.assertEqual(orphans, [],
                         "module tests not registered in any CMake project: %s"
                         % orphans)

    def test_tested_modules_are_delivered_in_the_package_library(self):
        package = _read(PACKAGE_CMAKE)
        delivered = {Path(name).name for name in
                     _library_sources(package, "zarc_native")}
        _, implied = self._registered_names()
        missing = sorted(
            "src/%s" % name for name in implied
            if (CORE / "tests" / name).exists()
            and name.replace("test_", "", 1).rsplit(".c", 1)[0] + ".c"
            not in delivered
            and name.replace("test_", "", 1) in
            {p.name for p in (CORE / "src").iterdir()})
        self.assertEqual(missing, [],
                         "tested modules absent from the zarc_native library: %s"
                         % missing)


class InstalledHeaderInventoryTests(unittest.TestCase):
    def test_installed_header_lists_match_the_include_tree(self):
        package = _read(PACKAGE_CMAKE)
        installed = set()
        for list_name in ("native_headers", "native_execution_headers"):
            match = re.search(r"set\(\s*" + list_name + r"(.*?)\)",
                              package, re.DOTALL)
            self.assertIsNotNone(match, "%s list disappeared" % list_name)
            installed |= {name for name in match.group(1).split()
                          if name.endswith((".h", ".hpp"))}
        on_disk = {p.name for p in (CORE / "include" / "zarc").iterdir()}
        self.assertEqual(sorted(installed - on_disk), [],
                         "install rules name headers missing from include/zarc")
        self.assertTrue(installed, "installed header inventory became empty")


if __name__ == "__main__":
    unittest.main()