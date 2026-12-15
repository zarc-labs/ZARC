# Native numerical interoperability review

ZARC-RT-025 requires specified numerical precision, overflow, rounding
and floating-point context assumptions for portable algorithms. It remains
a candidate requirement with acceptance NOT RUN. This review follows
OAIF #92 and the read-only consumer work in ZARC #1295 and #1296.

The existing ZARC numeric.h functions already implement signed 32-bit
rational scaling, Q16.16 multiplication and binary32 numerical-bit-pattern
conversion with nearest, ties away from zero. No native implementation,
public header, ABI or product contract pin is changed. The mapping is
operation-specific: ZARC_OK means OK, ZARC_FULL means OVERFLOW in these
numeric functions, and ZARC_INVALID means INVALID. This does not assign
a global meaning to ZARC_FULL. Native float representation admission is
separate. No binary16/binary64 native support or full IEEE 754 arithmetic
is claimed.

The existing test_numeric.h suite now executes the 42 representable OAIF
golden numerical outcomes (reference commit
0741c52b534628dc2db5bd291031c0db177e5a1f), including a fresh sentinel
destination for every refusal and three null-destination checks.
Three additional golden values are outside native argument bounds:
one signed operand and two unsigned bit-pattern inputs. The offline
probe refuses these before casting. This boundary is test tooling,
not a new public input binding.

## Reproduce the offline review

Use a ZARC checkout with the exact two native header blobs and a separate
OAIF checkout containing the exact numeric and binary32 fixture blobs
at the reference commit. No OAIF code is imported, copied or executed.
The offline tool validates actual file bytes against the recorded Git
blob identities; no automatic download, pin change or release admission
occurs. Requires Python and GCC or Clang with undefined-behavior
sanitizer support.

    python src/engineering/tooling/verification/check_oaif_numeric.py --oaif-root ../OAIF
    python src/engineering/tooling/verification/check_oaif_numeric.py --oaif-root ../OAIF --cc clang --cxx clang++

The tool evaluates 45 golden inputs plus 16,160 deterministic generated
inputs in both C11 and C++17: signed extremes and denominator checks,
fixed-point multiplication, representative fractions at every binary32
exponent and sign, and seeded random values. An unbounded integer
quotient/remainder oracle and exact finite binary32 ratios check the
result, including destination preservation on failure. The four compiler
configurations passed this corpus in isolated host execution of the
two hash-verified ZARC headers, with golden values transcribed from the
retrieved OAIF fixture results. The committed offline runner's exact
fixture-byte check still needs execution with a separate OAIF checkout.
This is not a full ZARC checkout or target CPU test.

Full CI, physical compiler/CPU qualification, native float context
review and independent acceptance remain open. No existing product pin
or authority changes. The test scope does not include physical quantities,
binary16/binary64 or alternate rounding modes.
