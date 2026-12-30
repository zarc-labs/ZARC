/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_LOG_WIRE_H
#define ZARC_NATIVE_LOG_WIRE_H
#include "zarc/native_records.h"
#include <stdio.h>
#include <inttypes.h>

/* Optional bench adapter. Format only on the drain path, never on a
 * real-time producer. A zero result means no complete frame was produced.
 * Epoch and sequence are local identities, not global wall-clock time. */
/* Worst-case frame width, derived from the format below rather than guessed:
 * 25 ("ZARC-LOG/1 {"controller":") + 9 + 10 (,"epoch":) + 10 (,"tickMs":) + 11
 * (,"service":) + 8 (,"kind":) + 8 (,"code":) + 9 (,"value":) + 14 (,"sequenceHi":)
 * + 14 (,"sequenceLo":) = 110 literal characters over 9 fields, each of which is
 * uint32 or unsigned and so contributes at most 10 digits = 90, plus '}' and '\n'
 * = 200 characters, plus the terminating NUL. 201 bytes therefore always holds a
 * complete frame, and a smaller buffer can never receive one. */
enum { ZARC_NATIVE_LOG_MIN = 201 };

static inline size_t zarc_native_log_format(uint32_t controller,
    const struct zarc_record *r, char *out, size_t capacity)
{
    if (!controller || !r || !out || !capacity || !r->epoch || !r->service ||
        (unsigned)r->kind >= ZARC_RECORD_CLASSES || !r->sequence) return 0;
    /* Refuse before writing, not after truncating. The short-buffer arm is a
     * designed outcome that test_core.c asserts (it passes a 2-byte buffer to
     * prove the function reports "no frame" instead of a partial one), which is
     * exactly what gcc's -Wformat-truncation objects to: measured on
     * `verify-priority-batch / host`, job 162909597885 of run 52643124811 at
     * 6193a9aef472, "directive output truncated writing 25 bytes into a region
     * of size 2 ... output 122 bytes into a destination of size 2", then
     * "cc1: all warnings being treated as errors". Because the refusal is now
     * decided from a constant bound the compiler can see, the snprintf below is
     * provably non-truncating: no warning is silenced, -Wall -Wextra -Wpedantic
     * -Werror stay as they were, and the behaviour test keeps its teeth.
     * A measure-then-write via snprintf(NULL, 0, ...) would have been the usual
     * alternative and is rejected here: the MSVC CRT invokes the invalid
     * parameter handler for a NULL buffer or a zero count, and this header ships
     * in the portable SDK that the windows packaging leg compiles. */
    if (capacity < (size_t)ZARC_NATIVE_LOG_MIN) { out[0] = '\0'; return 0; }
    int n = snprintf(out, capacity,
        "ZARC-LOG/1 {\"controller\":%" PRIu32 ",\"epoch\":%" PRIu32
        ",\"tickMs\":%" PRIu32 ",\"service\":%" PRIu32
        ",\"kind\":%u,\"code\":%" PRIu32 ",\"value\":%" PRIu32
        ",\"sequenceHi\":%" PRIu32 ",\"sequenceLo\":%" PRIu32 "}\n",
        controller, r->epoch, r->tick, r->service, (unsigned)r->kind,
        r->code, r->value, (uint32_t)(r->sequence >> 32), (uint32_t)r->sequence);
    if (n < 0 || (size_t)n >= capacity) { out[0] = '\0'; return 0; }
    return (size_t)n;
}
#endif
