# SPDX-License-Identifier: Apache-2.0
import importlib.util
from pathlib import Path
import unittest


def _load_local(name):
    """Import the sibling module next to this test, resolved by absolute path.

    A bare ``from run import ...`` resolves through sys.path and the
    sys.modules cache, so under a repository-wide pytest collection it can
    pick up a different simulation directory's ``run.py``. Deriving the path
    from ``__file__`` keeps the import deterministic whether this file is run
    as a script, discovered by unittest, or collected from the repository root.
    """
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_native_media_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load_local("run")
INPUT, OUTPUT, MODES, verify = run.INPUT, run.OUTPUT, run.MODES, run.verify


class MediaOracle(unittest.TestCase):
    def test_selected_profiles(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                good = f'ZARC-MEDIA AUDIO {mode}\nZARC-MEDIA VISION\nPROJECT EXECUTION SUCCESSFUL\n'.encode()
                verify(mode, good, OUTPUT)
                for invalid in (b'', good.replace(b'VISION', b'FAIL'), good + b'ZARC-MEDIA VISION\n',
                                good.replace(b'PROJECT EXECUTION SUCCESSFUL', b'PROJECT EXECUTION FAILED')):
                    with self.assertRaises(ValueError):
                        verify(mode, invalid, OUTPUT)
                for wrong in (INPUT, OUTPUT[:-1], OUTPUT + b'\x00', bytes(256)):
                    with self.assertRaises(ValueError):
                        verify(mode, good, wrong)

    def test_wrong_profile(self):
        with self.assertRaises(ValueError):
            verify('TDM4', b'ZARC-MEDIA AUDIO I2S\nZARC-MEDIA VISION\nPROJECT EXECUTION SUCCESSFUL\n', OUTPUT)


if __name__ == '__main__':
    unittest.main()
