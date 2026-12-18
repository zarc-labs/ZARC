/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_OBSERVATION_H
#define ZARC_NATIVE_OBSERVATION_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate Agent03 observation profile: exact proto2 scalar fields 1..8.
 * No heap, unknown fields, nested values, or generic Protobuf claim. */
#define ZARC_NATIVE_OBSERVATION_MAX 512u
/* Profile quality codes for the observation field: an unavailable source, a
 * usable measurement, and a measurement the producer declares invalid. Only
 * ZARC_OBSERVATION_GOOD may drive an operational callback; the validated range
 * is bounded by zarc_native_observation_validate. */
#define ZARC_OBSERVATION_UNAVAILABLE 0u
#define ZARC_OBSERVATION_GOOD 1u
#define ZARC_OBSERVATION_INVALID 2u
/* Where the value in an observation came from (M-07). This is a producer
 * declaration carried in the record, not a platform attestation: it lets a
 * consumer refuse to treat model, harness or relayed data as a measurement.
 *
 * ZARC_OBSERVATION_ORIGIN_UNKNOWN is zero so that a zero-initialised record, a
 * record decoded from a peer that does not declare an origin, and a value
 * relayed from a transport that carries no provenance are all UNKNOWN. An
 * origin is NEVER defaulted to HARDWARE; a producer must name the driver path
 * that obtained the value to claim it. A transport or emulator that cannot
 * distinguish the underlying platform must leave the field UNKNOWN.
 *
 * Wire profile: proto2 field 8 (tag 64), uint32, values 0..3. A decoder
 * refuses any other value, so a record can never silently appear measured. */
enum zarc_observation_origin {
    ZARC_OBSERVATION_ORIGIN_UNKNOWN = 0,   /* undeclared, relayed, or absent */
    ZARC_OBSERVATION_ORIGIN_HARDWARE = 1,  /* read through a target device driver */
    ZARC_OBSERVATION_ORIGIN_SIMULATED = 2, /* produced by a model or emulator */
    ZARC_OBSERVATION_ORIGIN_INJECTED = 3   /* supplied by a test or debug harness */
};
#define ZARC_OBSERVATION_ORIGIN_MAX ZARC_OBSERVATION_ORIGIN_INJECTED
/* One complete restricted-profile encoding is bounded by a single CAN FD frame:
 * the 72 bytes of a SocketCAN struct canfd_frame are a 4-byte identifier, the
 * 4-byte length/flags/reserved headroom and the 64-byte data field that the
 * maximum raw data length code 15 selects (see P01_CAN_DLC_BYTES in
 * applications/p01-network/protocol.h). Keeping the staging buffer at the
 * frame size means an observation never needs ISO-TP segmentation, and every
 * append goes through the checked writer below, so a record that would not fit
 * one frame is refused instead of writing past the buffer. This constant is the
 * staging capacity; ZARC_NATIVE_OBSERVATION_MAX remains the decoder input limit.
 *
 * Worst case for a validated record is 64 bytes: 2 (version) + 34 (producer
 * tag, length and 32 characters) + 4 x 6 (epoch, generation, tick, zigzag value)
 * + 2 (quality) + 2 (origin), leaving 8 bytes of frame headroom. */
#define ZARC_NATIVE_OBSERVATION_WIRE_MAX 72u
struct zarc_native_observation {
    uint32_t version, epoch, generation, tick;
    int32_t value;
    uint32_t quality;
    char producer[33];
    /* Appended last so every pre-existing member keeps its offset; the record
     * size grows (60 to 64 bytes on this ABI) and the encoding gains proto2
     * field 8. Nothing else about the layout changes. Any consumer that memcpy
     * or sizeof-copies this record must be rebuilt from this header: a record
     * built against the previous header decodes with origin UNKNOWN, which is
     * safe because UNKNOWN is never promoted to a measurement claim. */
    uint32_t origin;
};
/* Checked wire staging writer (F-14). Bounds are enforced here rather than by
 * call sites: an append that would exceed cap returns ZARC_FULL and writes
 * nothing, so a caller can sequence appends without counting bytes. The struct
 * layout is part of this header's ABI; treat it as opaque and use the helpers. */
struct zarc_native_wire_writer {
    uint8_t *data;
    size_t capacity;
    size_t length;
};
void zarc_native_wire_reset(struct zarc_native_wire_writer *w, uint8_t *data, size_t capacity);
enum zarc_result zarc_native_wire_append(struct zarc_native_wire_writer *w, const uint8_t *bytes, size_t n);
enum zarc_result zarc_native_wire_append_byte(struct zarc_native_wire_writer *w, uint8_t byte);
enum zarc_result zarc_native_wire_append_varint(struct zarc_native_wire_writer *w, uint32_t value);
/* Field tag followed by a base-128 varint: the two-step append that every
 * manual wire producer in this codec performed without a bounds check. */
enum zarc_result zarc_native_wire_append_field(struct zarc_native_wire_writer *w, uint8_t tag, uint32_t value);
enum zarc_result zarc_native_observation_validate(const struct zarc_native_observation *);
/* Consumer gate for a record that must come from the physical world. Fails
 * closed for UNKNOWN, SIMULATED and INJECTED, so a caller that needs a
 * measurement cannot be handed model output by omission or by a default.
 * Enforcement stays with the consumer: the codec only reports the declaration. */
static inline bool zarc_observation_is_declared_measurement(const struct zarc_native_observation *o)
{
    return o && o->origin==ZARC_OBSERVATION_ORIGIN_HARDWARE && o->quality==ZARC_OBSERVATION_GOOD;
}
enum zarc_result zarc_native_observation_encode(const struct zarc_native_observation *, uint8_t *, size_t, size_t *);
enum zarc_result zarc_native_observation_decode(const uint8_t *, size_t, struct zarc_native_observation *);
#ifdef __cplusplus
}
#endif
#endif
