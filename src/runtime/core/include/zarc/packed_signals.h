/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_PACKED_SIGNALS_H
#define ZARC_PACKED_SIGNALS_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate packed conventional signal codec (ZARC-CON-031).
 * The frame bytes are the selected conventional bus payload. The layout is
 * trusted, immutable local configuration supplied by the approved mapping
 * generator; the raw value is independent of any internal typed struct.
 *
 * Start-bit numbering follows the conventional DBC convention: Intel
 * (little-endian) fields number bits LSB-first from byte 0 and grow upward;
 * Motorola (big-endian) fields name the most significant bit; within each
 * byte bit 0 is the least significant bit and bit 7 the most significant,
 * and after bit 0 of a byte the field continues at bit 7 of the next byte
 * (the sawtooth walk). Lengths are 1..64 bits and must fit the declared
 * frame.
 *
 * Encoding refuses a value outside the declared signed or unsigned width
 * instead of truncating or saturating. Encoding preserves every bit outside
 * the declared field. Decoding never writes the caller value on refusal. */
#define ZARC_PACKED_FRAME_MAX 8u
#define ZARC_PACKED_LENGTH_MAX 64u
enum zarc_signal_order { ZARC_SIGNAL_INTEL, ZARC_SIGNAL_MOTOROLA };
struct zarc_packed_signal {
    uint8_t start_bit;
    uint8_t length;
    uint8_t frame_bytes;
    enum zarc_signal_order order;
    bool is_signed;
};
/* Exact inclusive bounds of the declared field. */
enum zarc_result zarc_packed_bounds(const struct zarc_packed_signal *,
    int64_t *minimum, int64_t *maximum);
/* Writes the field into frame[0..frame_bytes-1]. len is the available
 * buffer size and must cover the declared frame. */
enum zarc_result zarc_packed_encode(const struct zarc_packed_signal *,
    int64_t value, uint8_t *frame, size_t len);
/* Reads the field from frame[0..frame_bytes-1]. */
enum zarc_result zarc_packed_decode(const struct zarc_packed_signal *,
    const uint8_t *frame, size_t len, int64_t *value);
#ifdef __cplusplus
}
#endif
#endif
