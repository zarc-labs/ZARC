# SPDX-License-Identifier: Apache-2.0
"""Deterministic signed-boundary exercise of the selected native affine contract."""
from fractions import Fraction
from pathlib import Path
from random import Random
import shutil
import subprocess
import tempfile
import unittest

HARNESS = r'''
#include "zarc/native_signal_conversion.h"
#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
int main(void) {
    struct zarc_native_observation in={.version=1,.epoch=2,.generation=3,.tick=4,.producer="peer"};
    struct zarc_signal_conversion out;
    struct zarc_signal_mapping m={.source={1,1,1000},.target={2,1,1}};
    int sat, quality, expected_quality, expected_status;
    int32_t expected_value;
    unsigned count=0;
    while (scanf("%" SCNd32 " %" SCNd32 " %" SCNd32 " %" SCNd32 " %" SCNd32 " %" SCNd32 " %d %d %" SCNd32 " %d %d",
                 &m.gain,&m.offset,&m.denominator,&m.minimum,&m.maximum,&in.value,
                 &sat,&quality,&expected_value,&expected_quality,&expected_status)==11) {
        m.saturate=sat!=0; in.quality=(uint32_t)quality;
        assert(zarc_native_signal_convert(&in,&m.source,&m,&out)==ZARC_OK);
        if (out.observation.value!=expected_value || out.observation.quality!=(uint32_t)expected_quality ||
            out.status!=(enum zarc_signal_conversion_status)expected_status) {
            fprintf(stderr,"Mismatch case %u\n", count); return 1;
        }
        assert(out.observation.version==1 && out.observation.epoch==2 && out.observation.generation==3 &&
               out.observation.tick==4 && !strcmp(out.observation.producer,"peer"));
        assert(out.representation.unit==2 && out.representation.scale_numerator==1 &&
               out.representation.scale_denominator==1);
        ++count;
    }
    printf("Native affine comparison PASS: %u vectors\n",count);
    return 0;
}
'''


def vector(gain, offset, denominator, low, high, raw, saturate, quality):
    """Use arbitrary-precision rational arithmetic, not the production converter."""
    if quality != 1:
        value, q, status = 0, quality, 4 if quality == 0 else 5
    else:
        exact = Fraction(raw * gain + offset, denominator)
        if exact < low or exact > high:
            if saturate:
                value, q, status = (low if exact < low else high), 1, 2
            else:
                value, q, status = 0, 2, 3
        else:
            rounded = int(abs(exact) + Fraction(1, 2)) * (-1 if exact < 0 else 1)
            value, q, status = rounded, 1, 0 if exact == rounded else 1
    return " ".join(map(str, (gain, offset, denominator, low, high, raw,
                             saturate, quality, value, q, status)))


class NativeConversionArithmeticTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "native C compiler unavailable")
    def test_seeded_signed_affine_boundary_vectors(self):
        rng = Random(620624)
        lo32, hi32 = -2**31, 2**31-1
        values = [lo32, -1001, -999, -5, -4, 0, 4, 5, 999, 1001, hi32]
        rows = [vector(3, 10, 30, -100, 100, raw, sat, q)
                for sat in (0, 1) for raw in values for q in (0, 1, 2)]
        for index in range(10000):
            gain = rng.choice([lo32, hi32, -1, 1, rng.randint(lo32, hi32)]) or 1
            offset = rng.choice([lo32, hi32, 0, rng.randint(lo32, hi32)])
            denominator = rng.choice([1, 2, hi32, rng.randint(1, hi32)])
            low, high = sorted([rng.randint(lo32, hi32), rng.randint(lo32, hi32)])
            raw = rng.choice(values + [rng.randint(lo32, hi32)])
            rows.append(vector(gain, offset, denominator, low, high, raw, index % 2, index % 3))
        self.assertEqual(len(rows), 10066)
        core = Path(__file__).resolve().parents[2] / "src/runtime/core"
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "harness.c"
            executable = Path(directory) / "harness"
            source.write_text(HARNESS, encoding="ascii")
            subprocess.run([shutil.which("cc"), "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
                            "-I", str(core / "include"), str(source), str(core / "src/native_observation.c"),
                            "-o", str(executable)], check=True, timeout=30)
            result = subprocess.run([str(executable)], input="\n".join(rows) + "\n", text=True,
                                    capture_output=True, check=True, timeout=10)
        self.assertEqual(result.stdout.strip(), "Native affine comparison PASS: 10066 vectors")

if __name__ == "__main__":
    unittest.main()
