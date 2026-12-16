"""B02 host gate for the typed-data modules that previously had ctest-only coverage.

Two genuinely new verifications:

1. The portable-core modules owned by track B02 (contract_semantics,
   domain_compat, interop_profile and the shared CBOR representation fixture)
   are compiled and executed here with a strict host C compiler. They already
   ran under ``src/runtime/core/tests`` in CI, but not in the primary pytest
   gate; this harness closes that gap without modifying any of those files.

2. A cross-language golden-vector comparison for CBOR serialization. The host
   ``typed_observation`` encoder produces canonical observation frames and the
   C ``zarc_cbor_validate`` admits or refuses the same bytes under a schema
   that mirrors the generated observation contract
   (simulation/typed-observation-native/generated/observation_contract.h).
   ``typed_observation.decode`` is the independent host oracle; acceptance
   must agree in both directions on every frame.

Layer boundary: the C schema validates representation (canonical key order,
closed field set, counts, minimal heads, integer bounds). Origin-token,
producer-charset and minimum-length semantics belong to the record validator
(observation.c / typed_observation.validate), not to the schema, so frames
that differ only in those record-level tokens are deliberately not part of
the oracle comparison. No operation admission, physical timing or product
acceptance is claimed here.
"""
# SPDX-License-Identifier: Apache-2.0
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from engineering.simulation import typed_observation as obs

ROOT = Path(__file__).resolve().parents[1]
NATIVE_BASE = ROOT / "src" / "runtime" / "core"
INCLUDES = [NATIVE_BASE / "include", NATIVE_BASE / "tests"]
SOURCE_BASE = NATIVE_BASE / "src"

# Boundary records: signed extremes, quality vocabulary, every origin token and
# producer/epoch bounds, mirroring the generated contract constants.
RECORDS = (
    {"version": 1, "producer": "A", "epoch": 1, "generation": 0, "tick": 0,
     "value": -(2**31), "quality": 0, "origin": "fixture"},
    {"version": 1, "producer": "x" * 32, "epoch": 2**32 - 1, "generation": 2**32 - 1,
     "tick": 2**32 - 1, "value": 2**31 - 1, "quality": 2, "origin": "runtime"},
    {"version": 1, "producer": "ECU_B-1", "epoch": 7, "generation": 3, "tick": 99,
     "value": 0, "quality": 1, "origin": "simulated"},
    {"version": 1, "producer": "z", "epoch": 2, "generation": 1, "tick": 1,
     "value": -1, "quality": 2, "origin": "demo"},
)

# Canonical encoded-key order of the eight observation fields: ascending by
# encoded key bytes (length first, then lexicographic), not by plain string
# order. A frame in this order is the deterministic-CBOR canonical form.
CANONICAL_ORDER = ("tick", "epoch", "value", "origin", "quality", "version",
                   "producer", "generation")


def compiler():
    """The host C compiler the harness will use, or None when unavailable."""
    for candidate in (os.environ.get("CC"), "cc", "gcc", "clang"):
        if candidate and shutil.which(candidate):
            return shutil.which(candidate)
    return None


CC = compiler()


def compile_source(sources, name):
    """Compile C sources with strict warnings; a compiler failure is a failure."""
    directory = Path(tempfile.mkdtemp(prefix="b02-native-"))
    executable = directory / name
    command = [CC, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic"]
    for include in INCLUDES:
        command += ["-I", str(include)]
    command += [str(path) for path in sources] + ["-o", str(executable)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise AssertionError(f"compilation of {name} failed:\n{result.stderr}")
    return executable


CBOR_FIXTURE_DRIVER = r"""
/* SPDX-License-Identifier: Apache-2.0 */
/* Generated B02 host driver for the shared CBOR representation fixture. */
#include <stdio.h>
static int b02_failures;
#define ZARC_CBOR_CHECK(expression) do { if (!(expression)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expression); \
    b02_failures++; } } while (0)
#include "test_cbor_schema.h"
int main(void) {
    test_cbor_schema();
    if (b02_failures != 0) { fprintf(stderr, "%d failure(s)\n", b02_failures); return 1; }
    printf("ZARC-CBOR-SCHEMA-FIXTURE PASS\n");
    return 0;
}
"""

# The observation map schema mirrors the generated contract: eight closed
# required fields, uint32 bounds, signed 32-bit value bounds, quality 0..2,
# version fixed at 1 and text lengths 1..32 / 4..9 for producer and origin.
# (Minimum text lengths and the origin token table are record-validator
# semantics; the representation schema bounds lengths only.)
CBOR_ORACLE_DRIVER = r"""
/* SPDX-License-Identifier: Apache-2.0 */
/* Generated B02 host driver: reads length-prefixed CBOR frames from stdin and
 * prints one verdict code per frame (0 VALID, 1 SCHEMA_INVALID,
 * 2 INPUT_INVALID, 3 REPRESENTATION_INVALID). */
#include "zarc/cbor_schema.h"
#include <stdio.h>
#if defined(_WIN32)
/* MSVCRT text-mode stdin treats byte 0x1A (SUB) as end-of-input; a
 * 26-byte frame's big-endian length header ends in 0x1A, so both stream
 * directions must be forced binary or those frames would be dropped. */
#include <io.h>
#include <fcntl.h>
#endif

#define B02_U32_MAX UINT64_C(0xffffffff)

static const struct zarc_cbor_integer_bounds b02_version_bounds = {{1, false}, {1, false}};
static const struct zarc_cbor_integer_bounds b02_epoch_bounds = {{1, false}, {B02_U32_MAX, false}};
static const struct zarc_cbor_integer_bounds b02_u32_bounds = {{0, false}, {B02_U32_MAX, false}};
static const struct zarc_cbor_integer_bounds b02_quality_bounds = {{0, false}, {2, false}};
static const struct zarc_cbor_integer_bounds b02_value_bounds =
    {{UINT64_C(0x7fffffff), true}, {UINT64_C(0x7fffffff), false}};

static const struct zarc_cbor_schema b02_version_schema =
    {.kind = ZARC_CBOR_UINT, .integer_bounds = &b02_version_bounds};
static const struct zarc_cbor_schema b02_epoch_schema =
    {.kind = ZARC_CBOR_UINT, .integer_bounds = &b02_epoch_bounds};
static const struct zarc_cbor_schema b02_u32_schema =
    {.kind = ZARC_CBOR_UINT, .integer_bounds = &b02_u32_bounds};
static const struct zarc_cbor_schema b02_quality_schema =
    {.kind = ZARC_CBOR_UINT, .integer_bounds = &b02_quality_bounds};
static const struct zarc_cbor_schema b02_value_schema =
    {.kind = ZARC_CBOR_INT, .integer_bounds = &b02_value_bounds};
static const struct zarc_cbor_schema b02_producer_schema =
    {.kind = ZARC_CBOR_TEXT, .max_count = 32};
static const struct zarc_cbor_schema b02_origin_schema =
    {.kind = ZARC_CBOR_TEXT, .max_count = 9};

static const struct zarc_cbor_field b02_fields[] = {
    {"version", 7, &b02_version_schema, true},
    {"producer", 8, &b02_producer_schema, true},
    {"epoch", 5, &b02_epoch_schema, true},
    {"generation", 10, &b02_u32_schema, true},
    {"tick", 4, &b02_u32_schema, true},
    {"value", 5, &b02_value_schema, true},
    {"quality", 7, &b02_quality_schema, true},
    {"origin", 6, &b02_origin_schema, true},
};
static const struct zarc_cbor_schema b02_observation_schema = {
    .kind = ZARC_CBOR_MAP, .max_count = 8, .fields = b02_fields, .field_count = 8};

static int read_exact(FILE *stream, uint8_t *buffer, size_t length) {
    return fread(buffer, 1, length, stream) == length;
}

int main(void) {
    const struct zarc_cbor_limits limits = {512, 2};
    uint8_t header[4], frame[512];
#if defined(_WIN32)
    if (_setmode(_fileno(stdin), _O_BINARY) == -1) return 1;
    if (_setmode(_fileno(stdout), _O_BINARY) == -1) return 1;
#endif
    for (;;) {
        if (!read_exact(stdin, header, 4)) return 0;
        size_t length = ((size_t)header[0] << 24) | ((size_t)header[1] << 16) |
                        ((size_t)header[2] << 8) | (size_t)header[3];
        enum zarc_cbor_validation verdict;
        if (length == 0) {
            verdict = ZARC_CBOR_INPUT_INVALID;
        } else if (length > sizeof frame || !read_exact(stdin, frame, length)) {
            return 1; /* stdin protocol violation */
        } else {
            verdict = zarc_cbor_validate_detailed(frame, length, &b02_observation_schema, limits);
        }
        printf("%d\n", (int)verdict);
    }
}
"""


def _head(major, value):
    """A minimal definite-length CBOR head for a uint32-range value."""
    if value < 24:
        return bytes([(major << 5) | value])
    for width, code, limit in ((1, 24, 255), (2, 25, 65535), (4, 26, 2**32 - 1)):
        if value <= limit:
            return bytes([(major << 5) | code]) + value.to_bytes(width, "big")
    raise AssertionError("value outside uint32")


def _text(value):
    raw = value.encode("ascii")
    return _head(3, len(raw)) + raw


def _uint(value):
    return _head(0, value)


def _int32(value):
    return _head(0, value) if value >= 0 else _head(1, -1 - value)


def _frame(fields, order=CANONICAL_ORDER, *, map_count=None):
    """Assemble one map frame; `fields` maps name to encoded value bytes."""
    if map_count is None:
        map_count = len(order)
    body = b"".join(_text(name) + fields[name] for name in order)
    return _head(5, map_count) + body


def _canonical_fields(record):
    return {"tick": _uint(record["tick"]), "epoch": _uint(record["epoch"]),
            "value": _int32(record["value"]), "origin": _text(record["origin"]),
            "quality": _uint(record["quality"]), "version": _uint(record["version"]),
            "producer": _text(record["producer"]), "generation": _uint(record["generation"])}


def _frames():
    """Golden frames with the expected verdict class, as (bytes, accepted)."""
    frames = []
    for record in RECORDS:
        fields = _canonical_fields(record)
        # The library encoder frame and an independently assembled canonical
        # frame must both be admitted and must agree byte for byte.
        library = obs.encode(record, "cbor")
        hand = _frame(fields)
        assert library == hand, "independent canonical frame disagrees with the library"
        frames.append((library, True))
        frames.append((hand, True))
        # Every truncation and the empty frame are refused by both oracles.
        for cut in range(0, len(library)):
            frames.append((library[:cut], False))
    base = dict(RECORDS[0])
    fields = _canonical_fields(base)

    def tampered(**changes):
        updated = _canonical_fields({**base, **changes})
        return _frame(updated)

    # Integer-bound violations the schema itself must refuse.
    frames.append((tampered(epoch=0), False))
    frames.append((tampered(quality=3), False))
    frames.append((tampered(version=2), False))
    frames.append((tampered(tick=2**32 - 1, generation=2**32 - 1), True))  # in-bounds control
    frames.append((_frame({**fields, "value": _head(0, 2**31)}), False))
    frames.append((_frame({**fields, "value": _head(1, 2**31)}), False))
    # Structural violations: wrong map count, unknown key, duplicate key,
    # non-canonical key order, wrong value type. A duplicate or unknown key
    # necessarily drops one declared field too; both oracles refuse the frame
    # regardless of which violation is reported first.
    frames.append((_frame(fields, order=CANONICAL_ORDER[:7]), False))
    frames.append((_frame({**fields, "extra": _uint(1)},
                          order=("tick", "epoch", "extra", "value", "origin",
                                 "quality", "version", "producer")), False))
    frames.append((_frame({**fields, "epoch": _uint(4)},
                          order=("tick", "epoch", "epoch", "value", "origin",
                                 "quality", "version", "producer")), False))
    frames.append((_frame({**fields, "value": _text("1")}), False))
    frames.append((b"".join(_text(name) + fields[name] for name in reversed(CANONICAL_ORDER)), False))
    # A non-minimal head (version 1 written with a one-byte argument) and a
    # trailing byte are both refused.
    frames.append((_frame({**fields, "version": b"\x18\x01"}), False))
    frames.append((obs.encode(RECORDS[1], "cbor") + b"\x00", False))
    return frames


@unittest.skipUnless(CC, "no host C compiler available")
class OwnedModuleNativeTests(unittest.TestCase):
    """Run the pre-existing native boundary tests inside the primary gate."""

    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.executables = {}
        for module, marker in (("contract_semantics", "ZARC-CONTRACT-SEMANTICS PASS"),
                               ("domain_compat", "ZARC-DOMAIN-COMPAT PASS"),
                               ("interop_profile", "ZARC-INTEROP-PROFILE PASS")):
            executable = compile_source([NATIVE_BASE / "tests" / f"test_{module}.c",
                                         SOURCE_BASE / f"{module}.c"], f"b02_{module}")
            cls.executables[module] = (executable, marker)
        driver = Path(cls.directory.name) / "b02_cbor_fixture.c"
        driver.write_text(CBOR_FIXTURE_DRIVER, encoding="utf-8", newline="\n")
        cls.executables["cbor_fixture"] = (
            compile_source([driver, SOURCE_BASE / "cbor_schema.c"], "b02_cbor_fixture"),
            "ZARC-CBOR-SCHEMA-FIXTURE PASS")

    def _run(self, module):
        executable, marker = self.executables[module]
        result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, f"{module} failed:\n{result.stderr}")
        self.assertIn(marker, result.stdout)

    def test_contract_semantics_boundaries(self):
        self._run("contract_semantics")

    def test_domain_compat_boundaries(self):
        self._run("domain_compat")

    def test_interop_profile_boundaries(self):
        self._run("interop_profile")

    def test_cbor_representation_fixture(self):
        self._run("cbor_fixture")


@unittest.skipUnless(CC, "no host C compiler available")
class CborGoldenVectorOracleTests(unittest.TestCase):
    """Python encoder + host decoder versus the C schema validator, frame by frame."""

    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        driver = Path(cls.directory.name) / "b02_cbor_oracle.c"
        driver.write_text(CBOR_ORACLE_DRIVER, encoding="utf-8", newline="\n")
        cls.executable = compile_source([driver, SOURCE_BASE / "cbor_schema.c"], "b02_cbor_oracle")

    def _verdicts(self, frames):
        stream = b"".join(struct.pack(">I", len(frame)) + frame for frame, _ in frames)
        result = subprocess.run([str(self.executable)], input=stream,
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, f"oracle driver failed:\n{result.stderr!r}")
        lines = [line for line in result.stdout.decode("ascii").splitlines() if line.strip()]
        self.assertEqual(len(lines), len(frames), "one verdict per frame expected")
        return [int(line) for line in lines]

    def test_acceptance_agrees_in_both_directions(self):
        frames = _frames()
        verdicts = self._verdicts(frames)
        for (frame, expected), verdict in zip(frames, verdicts):
            admitted = verdict == 0
            self.assertEqual(admitted, expected,
                             f"frame {frame.hex()}: C verdict {verdict}, expected acceptance {expected}")
            # The independent host oracle must agree on every frame as well.
            try:
                obs.decode(frame, "cbor")
                host_admitted = True
            except obs.ObservationError:
                host_admitted = False
            self.assertEqual(admitted, host_admitted,
                             f"frame {frame.hex()}: host oracle disagrees with C verdict {verdict}")

    def test_round_trip_of_boundary_records(self):
        for record in RECORDS:
            wire = obs.encode(record, "cbor")
            self.assertEqual(obs.decode(wire, "cbor"), record)

    def test_schema_self_check_is_reported_not_assumed(self):
        # If the embedded schema were malformed every frame would return
        # SCHEMA_INVALID; the first canonical frame must be VALID instead.
        verdicts = self._verdicts([(obs.encode(RECORDS[0], "cbor"), True)])
        self.assertEqual(verdicts, [0])


if __name__ == "__main__":
    unittest.main()