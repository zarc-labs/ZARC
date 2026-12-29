/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_LOG_WIRE_H
#define ZARC_NATIVE_LOG_WIRE_H
#include "zarc/native_records.h"
#include <stdio.h>
#include <inttypes.h>

/* Optional bench adapter. Format only on the drain path, never on a
 * real-time producer. A zero result means no complete frame was produced.
 * Epoch and sequence are local identities, not global wall-clock time. */
static inline size_t zarc_native_log_format(uint32_t controller,
    const struct zarc_record *r, char *out, size_t capacity)
{
    if (!controller || !r || !out || !capacity || !r->epoch || !r->service ||
        (unsigned)r->kind >= ZARC_RECORD_CLASSES || !r->sequence) return 0;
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
