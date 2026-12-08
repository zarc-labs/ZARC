# SPDX-License-Identifier: MIT
from decimal import localcontext
import hashlib
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.platform.native_signal_generation import generate_native_dbc
from engineering.platform.signal_migration import migrate_dbc


class NativeSignalGenerationTests(unittest.TestCase):
    def setUp(self):
        self.raw = (b'VERSION "fixture"\nBO_ 42 Bench: 2 Source\n'
                    b' SG_ Value : 0|8@1+ (0.5,-1) [-1|100] "unit" Sink\n'
                    b' SG_ Signed : 8|8@1- (-0.25,2) [-29.75|34] "unit" Sink\n')
        self.allocation = {"schema": "zarc.dbc-migration-allocation/1",
                           "edition": "DBC-DECLARED-LE-INTEGER-SUBSET/1",
                           "receiver": "Sink", "rights": {"basis": "SYNTHETIC", "review_sha256": "a"*64},
                           "signals": {"Bench.Value": {"native_id": "value", "initial_raw": 0, "invalid_raw": 255},
                                       "Bench.Signed": {"native_id": "signed_value", "initial_raw": 0, "invalid_raw": -128}}}

    def generate(self, raw=None):
        raw = self.raw if raw is None else raw
        return generate_native_dbc(raw, expected_source_sha256=hashlib.sha256(raw).hexdigest(),
                                   allocation=self.allocation, expected_allocation_sha256=sha256_object(self.allocation))

    def test_deterministic_exact_generation(self):
        first = self.generate()
        with localcontext() as context:
            context.prec = 2
            second = self.generate()
        self.assertEqual(first, second)
        self.assertEqual(first["record"]["generation_result"], "CANDIDATE")
        self.assertEqual(first["record"]["signal_count"], 2)
        self.assertEqual(first["record"]["header_sha256"], hashlib.sha256(first["header"]).hexdigest())
        self.assertEqual(first["record"]["native_build"], "NOT RUN")

    def test_unsupported_layout_and_overflow_hold(self):
        bad = self.generate(self.raw.replace(b"@1", b"@0"))
        self.assertIsNone(bad["header"])
        self.assertEqual(bad["record"]["generation_result"], "HOLD")
        raw = (b'VERSION "fixture"\nBO_ 42 Bench: 4 Source\n'
               b' SG_ Value : 0|32@1+ (999999999999.999999999999,0) [0|1] "unit" Sink\n')
        self.allocation["signals"].pop("Bench.Signed")
        report = self.generate(raw)
        self.assertEqual(report["record"]["generation_result"], "HOLD")
        self.assertIsNone(report["header"])
        self.assertIn("numeric range", report["record"]["losses"][0]["reason"])

    @unittest.skipUnless(shutil.which("cc"), "native C compiler unavailable")
    def test_compile_and_execute_generated_decoder(self):
        header = self.generate()["header"]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"generated.h").write_bytes(header)
            (root/"test.c").write_text(r'''
#include "generated.h"
#include <assert.h>
int main(void) {
    uint8_t data[]={42,252};
    struct zarc_migrated_value v=zarc_migrated_decode("value",42,data,2);
    assert(v.quality==ZARC_MIGRATED_AVAILABLE && v.raw==42 && v.scaled==200 && v.decimal_places==1);
    v=zarc_migrated_decode("signed_value",42,data,2);
    assert(v.quality==ZARC_MIGRATED_AVAILABLE && v.raw==-4 && v.scaled==300 && v.decimal_places==2);
    data[0]=255; data[1]=128;
    assert(zarc_migrated_decode("value",42,data,2).quality==ZARC_MIGRATED_INVALID);
    assert(zarc_migrated_decode("signed_value",42,data,2).quality==ZARC_MIGRATED_INVALID);
    data[0]=254;
    assert(zarc_migrated_decode("value",42,data,2).quality==ZARC_MIGRATED_OUT_OF_RANGE);
    assert(zarc_migrated_decode("value",43,data,2).quality==ZARC_MIGRATED_NO_MATCH);
    assert(zarc_migrated_decode("value",42,data,1).quality==ZARC_MIGRATED_NO_MATCH);
    assert(zarc_migrated_decode("unknown",42,data,2).quality==ZARC_MIGRATED_NO_MATCH);
    return 0;
}
''', encoding="ascii")
            executable = root/"test"
            subprocess.run([shutil.which("cc"), "-std=c99", "-Wall", "-Wextra", "-Werror",
                            str(root/"test.c"), "-o", str(executable)], check=True, timeout=30)
            subprocess.run([str(executable)], check=True, timeout=5)
