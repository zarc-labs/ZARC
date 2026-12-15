# SPDX-License-Identifier: Apache-2.0
"""Compile the existing generated receive decoder for the fixed migration exercise."""
from decimal import Decimal, localcontext
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from engineering.platform import native_signal_generation as generator
from . import can_observation, staged_migration as reference
from . import staged_migration_fixture as fixture

# A bounded host-only harness: exactly one selected data frame, no bus I/O.
HARNESS = b'''/* SPDX-License-Identifier: MIT */
#include "generated.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
static int number(const char *s, unsigned long max, unsigned long *out) {
    char *end;
    if (!s || !*s) return 0;
    for (const char *p=s; *p; ++p) if (*p<'0' || *p>'9') return 0;
    *out=strtoul(s,&end,10);
    return !*end && *out<=max;
}
int main(int argc, char **argv) {
    unsigned long id,a,b;
    if (argc!=4 || !number(argv[1],2047,&id) ||
        !number(argv[2],255,&a) || !number(argv[3],255,&b)) return 2;
    uint8_t bytes[]={ (uint8_t)a,(uint8_t)b };
    struct zarc_migrated_value v=zarc_migrated_decode("bench_reading",(uint16_t)id,bytes,2);
    if (v.quality!=ZARC_MIGRATED_AVAILABLE) { puts("UNAVAILABLE"); return 0; }
    printf("VALID %" PRId64 " %u\\n",v.scaled,(unsigned)v.decimal_places);
    return 0;
}
'''


def native_read(executable, can_frame, lin_payload, mapping, cluster, tick):
    """Use actual compiled C for CAN; retain the existing LDF LIN receiver."""
    value = None
    if can_frame is not None:
        event = can_observation.decode_observation(
            can_frame, timestamp_ns=tick, clock_id=fixture.CONFIG["clock"])
        if (event.kind is can_observation.Kind.CLASSIC_DATA and not event.extended
                and event.length == 2):
            args = [str(executable), str(event.identifier), *map(str, event.payload)]
            result = subprocess.run(args, check=True, capture_output=True, timeout=5,
                                    stdin=subprocess.DEVNULL).stdout.decode("ascii")
            if result != "UNAVAILABLE\n":
                fields = result.split()
                reference.require(len(fields) == 3 and fields[0] == "VALID"
                                  and fields[2] == "1", "invalid native receiver output")
                scaled = int(fields[1])
                reference.require(-10 <= scaled <= 1265, "native receiver value outside selected range")
                with localcontext() as context:
                    context.prec = 64
                    value = format(Decimal(scaled).scaleb(-1), "f")
    _, lin_value = reference.migrated_read(None, lin_payload, mapping, cluster, tick)
    return value, lin_value


def run():
    """Fresh host build and stage execution; fail rather than substitute a model."""
    cc = shutil.which("cc")
    reference.require(cc is not None, "C compiler required for native migration")
    compiler = Path(cc).resolve(strict=True)
    compiler_pin = reference.digest(compiler.read_bytes())
    version = subprocess.run([str(compiler), "--version"], check=True,
                             capture_output=True, timeout=5).stdout.decode("utf-8").splitlines()[0]
    generated = generator.generate_native_dbc(
        fixture.DBC, expected_source_sha256=reference.DBC_PIN, allocation=reference.ALLOCATION,
        expected_allocation_sha256=reference.ALLOCATION_PIN)
    header = generated["header"]
    reference.require(header is not None, "native generation refused")
    flags = ["-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-pedantic"]
    with tempfile.TemporaryDirectory(prefix="zarc-staged-native-") as temporary:
        root = Path(temporary)
        (root / "generated.h").write_bytes(header)
        (root / "receiver.c").write_bytes(HARNESS)
        executable = root / "receiver"
        subprocess.run([str(compiler), *flags, "receiver.c", "-o", "receiver"],
                       cwd=root, check=True, timeout=30, stdin=subprocess.DEVNULL)
        binary_pin = reference.digest(executable.read_bytes())
        def receive(*args):
            return native_read(executable, *args)
        report = reference.run(replacement=receive, replacement_sha256=binary_pin)
        (mapping, cluster), _ = reference.admit(fixture.DBC, fixture.LDF)
        # Independent literal expected outputs; exercise the compiled receiver
        # outside the stage oracle as well, including wrong ID and invalid raw.
        cases = (("invalid", fixture.ABI.pack(42, 2, b"\xff\x00"), None),
                 ("wrong_id", fixture.ABI.pack(43, 2, b"\x06\x00"), None),
                 ("wrong_length", fixture.ABI.pack(42, 1, b"\x06"), None),
                 ("missing", None, None),
                 ("zero_raw", fixture.ABI.pack(42, 2, b"\x00\x00"), "-1.0"),
                 ("upper_valid", fixture.ABI.pack(42, 2, b"\xfe\x00"), "126.0"))
        negatives = []
        for name, frame, expected in cases:
            actual, _ = receive(frame, None, mapping, cluster, 0)
            negatives.append({"case": name, "expected": expected, "actual": actual,
                              "verdict": "PASS_SCOPED" if actual == expected else "FAIL"})
        reference.require(reference.digest(executable.read_bytes()) == binary_pin and
                          reference.digest(compiler.read_bytes()) == compiler_pin and
                          (root / "generated.h").read_bytes() == header and
                          (root / "receiver.c").read_bytes() == HARNESS,
                          "native build identity changed")
    passed = report["result"] == "PASS_SCOPED" and all(row["verdict"] == "PASS_SCOPED" for row in negatives)
    return {"schema": "zarc.staged-native-host-migration/1", "scope": "HOST_C_DECODER_REFERENCE_LIN",
            "compiler": {"sha256": compiler_pin, "version": version, "flags": flags},
            "source_sha256": reference.digest(Path(__file__).read_bytes()),
            "generator_sha256": reference.source_digest(generator),
            "generated_header_sha256": reference.digest(header), "harness_sha256": reference.digest(HARNESS),
            "receiver_binary_sha256": binary_pin, "stages": report, "receiver_cases": negatives,
            "result": "PASS_SCOPED" if passed else "FAIL", "native_target": "NOT RUN",
            "independent_restbus": "NOT RUN", "acceptance": "NOT RUN"}


def main():
    report = run()
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report["result"] == "PASS_SCOPED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
