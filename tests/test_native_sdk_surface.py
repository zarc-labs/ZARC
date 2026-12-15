# SPDX-License-Identifier: Apache-2.0
"""Keep the installed native SDK complete for what it actually ships."""
import re
import importlib.util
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
