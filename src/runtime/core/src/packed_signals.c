/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/packed_signals.h"

static enum zarc_result check_layout(const struct zarc_packed_signal *signal)
{
    if (!signal) return ZARC_INVALID;
    if (!signal->length || signal->length > ZARC_PACKED_LENGTH_MAX ||
        !signal->frame_bytes || signal->frame_bytes > ZARC_PACKED_FRAME_MAX)
        return ZARC_INVALID;
    if (signal->order != ZARC_SIGNAL_INTEL && signal->order != ZARC_SIGNAL_MOTOROLA)
        return ZARC_INVALID;
    /* A decoded value is returned as int64_t; an unsigned 64-bit field
     * cannot be represented without silent loss. */
    if (!signal->is_signed && signal->length > 63u) return ZARC_INCOMPATIBLE;
    const unsigned int bits = (unsigned int)signal->frame_bytes * 8u;
    if (signal->start_bit >= bits) return ZARC_INVALID;
    if (signal->order == ZARC_SIGNAL_INTEL) {
        if ((unsigned int)signal->start_bit + signal->length > bits)
            return ZARC_INVALID;
        return ZARC_OK;
    }
    /* Motorola fields descend through the sawtooth numbering and must stay
     * inside the declared frame for every bit. */
    unsigned int position = signal->start_bit;
    for (unsigned int index = 0; index < signal->length; ++index) {
        if (position >= bits) return ZARC_INVALID;
        position = (position % 8u == 0u) ? position + 15u : position - 1u;
    }
    return ZARC_OK;
}

enum zarc_result zarc_packed_bounds(const struct zarc_packed_signal *signal,
    int64_t *minimum, int64_t *maximum)
{
    if (!minimum || !maximum) return ZARC_INVALID;
    const enum zarc_result valid = check_layout(signal);
    if (valid != ZARC_OK) return valid;
    if (signal->is_signed) {
        if (signal->length == 64u) {
            *minimum = INT64_MIN;
            *maximum = INT64_MAX;
        } else {
            const int64_t half = (int64_t)1 << (signal->length - 1u);
            *minimum = -half;
            *maximum = half - 1;
        }
    } else {
        *minimum = 0;
        *maximum = (int64_t)((UINT64_C(1) << signal->length) - 1u);
    }
    return ZARC_OK;
}

enum zarc_result zarc_packed_encode(const struct zarc_packed_signal *signal,
    int64_t value, uint8_t *frame, size_t len)
{
    const enum zarc_result valid = check_layout(signal);
    if (valid != ZARC_OK) return valid;
    if (!frame || len < signal->frame_bytes) return ZARC_INVALID;
    int64_t minimum = 0, maximum = 0;
    if (zarc_packed_bounds(signal, &minimum, &maximum) != ZARC_OK)
        return ZARC_INVALID;
    if (value < minimum || value > maximum) return ZARC_INVALID;
    const uint64_t raw = (uint64_t)value;
    if (signal->order == ZARC_SIGNAL_INTEL) {
        for (unsigned int index = 0; index < signal->length; ++index) {
            const unsigned int bit = (unsigned int)signal->start_bit + index;
            const uint8_t mask = (uint8_t)(1u << (bit % 8u));
            if ((raw >> index) & 1u) frame[bit / 8u] |= mask;
            else frame[bit / 8u] &= (uint8_t)~mask;
        }
        return ZARC_OK;
    }
    unsigned int position = signal->start_bit;
    for (unsigned int index = 0; index < signal->length; ++index) {
        const uint8_t mask = (uint8_t)(1u << (7u - position % 8u));
        const unsigned int source = signal->length - 1u - index;
        if ((raw >> source) & 1u) frame[position / 8u] |= mask;
        else frame[position / 8u] &= (uint8_t)~mask;
        position = (position % 8u == 0u) ? position + 15u : position - 1u;
    }
    return ZARC_OK;
}

enum zarc_result zarc_packed_decode(const struct zarc_packed_signal *signal,
    const uint8_t *frame, size_t len, int64_t *value)
{
    const enum zarc_result valid = check_layout(signal);
    if (valid != ZARC_OK) return valid;
    if (!frame || !value || len < signal->frame_bytes) return ZARC_INVALID;
    uint64_t raw = 0;
    if (signal->order == ZARC_SIGNAL_INTEL) {
        for (unsigned int index = 0; index < signal->length; ++index) {
            const unsigned int bit = (unsigned int)signal->start_bit + index;
            if ((frame[bit / 8u] >> (bit % 8u)) & 1u)
                raw |= UINT64_C(1) << index;
        }
    } else {
        unsigned int position = signal->start_bit;
        for (unsigned int index = 0; index < signal->length; ++index) {
            const unsigned int source = signal->length - 1u - index;
            if ((frame[position / 8u] >> (7u - position % 8u)) & 1u)
                raw |= UINT64_C(1) << source;
            position = (position % 8u == 0u) ? position + 15u : position - 1u;
        }
    }
    if (signal->is_signed && signal->length < 64u &&
        ((raw >> (signal->length - 1u)) & 1u))
        raw |= ~((UINT64_C(1) << signal->length) - 1u);
    *value = (int64_t)raw;
    return ZARC_OK;
}
