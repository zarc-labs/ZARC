import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


def _load_local(name):
    """Import the sibling module next to this test, resolved by absolute path.

    A bare ``from run import ...`` resolves through sys.path and the
    sys.modules cache, so under a repository-wide pytest collection it can
    pick up a different simulation directory's ``run.py``. Deriving the path
    from ``__file__`` keeps the import deterministic whether this file is run
    as a script, discovered by unittest, or collected from the repository root.
    """
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_os_profiles_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load_local("run")
Oracle, capture = run.Oracle, run.capture

class OracleTest(unittest.TestCase):
    def test_health(self):
        o = Oracle('freertos-m3')
        for line in ['PASS 12', 'PASS 20', 'PASS 30']:
            o.line(line)
        self.assertTrue(o.done)
        with self.assertRaises(RuntimeError):
            o.line('PASS 30')

    def test_exact_profile_and_failure(self):
        o = Oracle('linux-a53')
        o.line('kernel: ZARC_LINUX_PASS linux-a53')
        o.line('ZARC_LINUX_PASS linux-rv64')
        self.assertFalse(o.done)
        with self.assertRaises(RuntimeError):
            o.line('ZARC_LINUX_FAIL block')
        o.line('ZARC_LINUX_PASS linux-a53')
        self.assertTrue(o.done)

    def test_real_subprocess_and_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            self.assertEqual(capture([sys.executable, '-c', "print('PASS 1\\nPASS 2\\nPASS 3')"], p/'ok', 'freertos-m3'), [1,2,3])
            with self.assertRaises(RuntimeError):
                capture([sys.executable, '-c', "print('PASS 1')"], p/'short', 'freertos-m3')
            with self.assertRaises(RuntimeError):
                capture([sys.executable, '-c', "print('ERROR IN STRM')"], p/'fail', 'freertos-m3')
            with self.assertRaises(TimeoutError):
                capture([sys.executable, '-c', 'import time; time.sleep(10)'], p/'timeout', 'linux-rv64', .1)

if __name__ == '__main__':
    unittest.main()
