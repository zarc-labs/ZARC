# SPDX-License-Identifier: Apache-2.0
"""Keep the installed native SDK complete for what it actually ships."""
import re
import importlib.util
import shutil
import tempfile
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "src" / "runtime" / "core"
INCLUDES = re.compile(r'#include\s*[<"]zarc/([\w./-]+\.h)')


def install_set():
    """Headers the core CMakeLists installs into the SDK include directory."""
    text = (CORE / "CMakeLists.txt").read_text(encoding="utf-8")
    start = text.index("set(native_headers")
    block = text[start:text.index(")", start)]
    return set(re.findall(r"[\w./-]+\.h", block))


def sdk_sources():
    """Translation units compiled into the installed zarc_native archive."""
    text = (CORE / "CMakeLists.txt").read_text(encoding="utf-8")
    start = text.index("add_library(zarc_native STATIC")
    block = text[start:text.index("add_library(Zarc::native", start)]
    return set(re.findall(r"src/([\w/-]+\.c)", block))


class NativeSdkSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.installed = install_set()

    def included(self, source):
        path = CORE / source
        self.assertTrue(path.is_file(), path)
        return set(INCLUDES.findall(path.read_text(encoding="utf-8")))

    def test_every_header_used_by_the_shipped_library_is_installed(self):
        sources = sdk_sources()
        self.assertTrue(sources, "no zarc_native sources found")
        used = set()
        for name in sorted(sources):
            used |= self.included("src/" + name)
        self.assertEqual(sorted(used - self.installed), [])

    def test_installed_headers_are_self_contained(self):
        # A consumer compiles against the install tree only, so any header an
        # installed header includes has to be installed too.
        queue, seen, missing = set(self.installed), set(), set()
        while queue:
            name = queue.pop()
            if name in seen:
                continue
            seen.add(name)
            for dependency in self.included("include/zarc/" + name):
                if dependency not in self.installed:
                    missing.add(dependency)
                else:
                    queue.add(dependency)
        self.assertEqual(sorted(missing), [])

    def test_tree_dispositions_are_bidirectional(self):
        # MD-D1-F4: the gate must fail in BOTH directions. "declared header is
        # installed" (the historical direction, covered by the prefix assertions
        # above) and "every header in the source tree carries one explicit
        # disposition" (the added direction). Proven by mutation on a throwaway
        # copy of the package: each mutation must fail the gate, and restoring it
        # must pass, so neither direction can be silently dropped again.
        spec = importlib.util.spec_from_file_location(
            "verify_install_surface", CORE / "sdk/verify_install_surface.py")
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        with tempfile.TemporaryDirectory() as folder:
            core = Path(folder) / "core"
            shutil.copytree(CORE, core, ignore=shutil.ignore_patterns("__pycache__"))
            self.assertEqual(gate.check(core), 0, "mutation-free copy must pass")
            cmake = core / "CMakeLists.txt"
            listed = cmake.read_text(encoding="utf-8")
            # (a) A delivered header is dropped from the install rules. It is not
            # reached by any host translation unit, so the historical direction
            # alone stays silent: only the tree-disposition pass catches it.
            cmake.write_text(listed.replace(
                "campaign_capture.h redundant_observation.h",
                "redundant_observation.h"), encoding="utf-8")
            self.assertEqual(gate.check(core), 1,
                             "uninstalling a declared header must fail the gate")
            cmake.write_text(listed, encoding="utf-8")
            self.assertEqual(gate.check(core), 0)
            # (b) A new header joins include/zarc with no recorded decision.
            (core / "include" / "zarc" / "brand_new.h").write_text(
                "#pragma once\n", encoding="utf-8")
            self.assertEqual(gate.check(core), 1,
                             "an undispositioned tree header must fail the gate")
            (core / "include" / "zarc" / "brand_new.h").unlink()
            self.assertEqual(gate.check(core), 0)
            # (c) A C++ header outside the pinned delivered surface.
            (core / "include" / "zarc" / "rogue.hpp").write_text(
                "#pragma once\n", encoding="utf-8")
            cmake.write_text(listed + "\ninstall(FILES include/zarc/rogue.hpp "
                             "DESTINATION include/zarc)\n", encoding="utf-8")
            self.assertEqual(gate.check(core), 1,
                             "an unpinned delivered C++ header must fail the gate")
            # (d) A target-only header becomes host-reachable: the disposition is
            # stale even though nothing is missing from the install rules.
            cmake.write_text(listed, encoding="utf-8")
            (core / "include" / "zarc" / "rogue.hpp").unlink()
            unit = core / "tests" / "test_doip.c"
            unit.write_text('#include "zarc/zephyr_periodic.h"\n'
                            + unit.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(gate.check(core), 1,
                             "a target-only header reached by a host TU must fail")

    def test_actual_prefix_requires_all_declared_regular_headers(self):
        spec = importlib.util.spec_from_file_location(
            "verify_install_surface", CORE / "sdk/verify_install_surface.py")
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            target = Path(folder) / "include/zarc"
            target.mkdir(parents=True)
            declared = gate.install_listed(CORE)
            for name in declared - gate.OPTIONAL_HEADERS:
                (target / name).write_bytes((CORE / "include/zarc" / name).read_bytes())
            self.assertEqual(gate.check(CORE, folder), 0)
            self.assertEqual(gate.check(CORE, folder, openssl_trust=True), 1)
            for name in gate.OPTIONAL_HEADERS:
                (target / name).write_bytes((CORE / "include/zarc" / name).read_bytes())
            self.assertEqual(gate.check(CORE, folder, openssl_trust=True), 0)
            self.assertEqual(gate.check(CORE, folder), 1)
            for name in gate.OPTIONAL_HEADERS:
                (target / name).unlink()
            missing = sorted(declared - gate.OPTIONAL_HEADERS - {"core.h"})[0]
            (target / missing).unlink()
            self.assertEqual(gate.check(CORE, folder), 1)
            (target / missing).mkdir()
            self.assertEqual(gate.check(CORE, folder), 1)
            (target / missing).rmdir()
            (target / missing).write_bytes(b"changed")
            self.assertEqual(gate.check(CORE, folder), 1)
            (target / missing).write_bytes((CORE / "include/zarc" / missing).read_bytes())
            self.assertEqual(gate.check(CORE, folder), 0)
            (target / "unexpected.h").touch()
            self.assertEqual(gate.check(CORE, folder), 1)
            (target / "unexpected.h").unlink()
            duplicate = Path(folder) / "other/zarc"
            duplicate.mkdir(parents=True)
            (duplicate / "core.h").touch()
            self.assertEqual(gate.check(CORE, folder), 1)

    def test_the_install_list_names_existing_headers(self):
        absent = sorted(n for n in self.installed
                        if not (CORE / "include" / "zarc" / n).is_file())
        self.assertEqual(absent, [])


if __name__ == "__main__":
    unittest.main()
