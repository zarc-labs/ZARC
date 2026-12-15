# SPDX-License-Identifier: Apache-2.0
import unittest
from run import INPUT, OUTPUT, MODES, verify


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
