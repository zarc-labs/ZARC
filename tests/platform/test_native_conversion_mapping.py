# SPDX-License-Identifier: Apache-2.0
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from engineering.platform.native_conversion_mapping import compile_mapping, c_initializer
from engineering.simulation.signal_conversion import convert_observation


class NativeConversionMappingTests(unittest.TestCase):
    def setUp(self):
        self.mapping = dict(schema="zarc.signal-conversion/1", source_unit="m",
                            target_unit="cm", source_scale=[1, 1000],
                            target_scale=[1, 1], unit_multiplier=[100, 1],
                            unit_offset=[1, 3], minimum=-100, maximum=100,
                            overflow="reject")
        self.units = {"m": 1, "cm": 2}

    def test_exact_common_denominator(self):
        m = compile_mapping(self.mapping, self.units)
        self.assertEqual((m["gain"], m["offset"], m["denominator"]), (3, 10, 30))
        self.assertEqual(m["source"], dict(unit=1, scale_numerator=1, scale_denominator=1000))
        self.assertEqual(m["target"]["unit"], 2)

    def test_equivalent_scale_is_canonical(self):
        expected = compile_mapping(self.mapping, self.units)
        self.mapping["source_scale"] = [2, 2000]
        self.assertEqual(compile_mapping(self.mapping, self.units), expected)

    def test_bad_registry_and_unrepresentable_transform(self):
        for units in ({"m": 1}, {"m": 1, "cm": 1}, {"m": True, "cm": 2}):
            with self.subTest(units=units), self.assertRaises(ValueError):
                compile_mapping(self.mapping, units)
        self.mapping.update(source_scale=[2147483647, 1], unit_multiplier=[2147483647, 1])
        with self.assertRaises(ValueError):
            compile_mapping(self.mapping, self.units)

    @unittest.skipUnless(shutil.which("cc"), "native C compiler unavailable")
    def test_compiled_native_matches_host_reference(self):
        core = pathlib.Path(__file__).resolve().parents[2] / "src/runtime/core"
        lines = ['#include "zarc/native_signal_conversion.h"',
                 '#include <assert.h>', '#include <string.h>', 'int main(void) {',
                 'struct zarc_native_observation in={.version=1,.epoch=2,.generation=3,.tick=4,.producer="peer"};',
                 'struct zarc_signal_conversion out;']
        vectors = 0
        for saturation in ("reject", "saturate"):
            self.mapping["overflow"] = saturation
            lines.append("{struct zarc_signal_mapping m=" + c_initializer(self.mapping, self.units) + ";")
            for value in (-(2**31), -1001, -999, -5, -4, 0, 4, 5, 999, 1001, 2**31-1):
                for quality in (0, 1, 2):
                    record = dict(version=1, epoch=2, generation=3, tick=4,
                                  producer="peer", value=value, quality=quality,
                                  origin="fixture")
                    expected = convert_observation(record, self.mapping, source_unit="m")
                    actual = expected["observation"]
                    val = "(-2147483647-1)" if value == -(2**31) else str(value)
                    lines.extend([
                        f"in.value={val}; in.quality={quality};",
                        "assert(zarc_native_signal_convert(&in,&m.source,&m,&out)==ZARC_OK);",
                        f"assert(out.observation.value=={actual['value']} && out.observation.quality=={actual['quality']});",
                        f"assert(out.status==ZARC_SIGNAL_{expected['conversion']});",
                        'assert(out.observation.version==1 && out.observation.epoch==2 && out.observation.generation==3 && out.observation.tick==4 && !strcmp(out.observation.producer,"peer"));',
                        'assert(out.representation.unit==2 && out.representation.scale_numerator==1 && out.representation.scale_denominator==1);'])
                    vectors += 1
            lines.append("}")
        lines.append("return 0;}")
        self.assertEqual(vectors, 66)
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            source = root / "test.c"
            source.write_text("\n".join(lines), encoding="ascii")
            executable = root / "test"
            subprocess.run([shutil.which("cc"), "-std=c99", "-Wall", "-Wextra", "-Werror",
                            "-I", str(core / "include"), str(source),
                            str(core / "src/native_observation.c"), "-o", str(executable)],
                           check=True, timeout=30)
            subprocess.run([str(executable)], check=True, timeout=5)

if __name__ == "__main__":
    unittest.main()
