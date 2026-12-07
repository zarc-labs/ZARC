/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NUMERIC_H
#define ZARC_NUMERIC_H
#include "zarc/core.h"

/* Exact integer rational scaling for portable candidate algorithms.
 * Inputs and output are signed 32-bit; intermediate product is signed
 * 64-bit, sufficient for every pair of signed 32-bit operands.
 * Positive divisor only. Round ties away from zero. Reject overflow
 * and invalid arguments without modifying the caller's destination.
 * No floating point operations, rounding mode or FP context dependency. */
static inline enum zarc_result zarc_scale_i32(int32_t value, int32_t numerator,
                                              int32_t denominator, int32_t *out)
{
    if (!out || denominator <= 0) return ZARC_INVALID;
    int64_t product = (int64_t)value * numerator;
    int64_t quotient = product / denominator;
    int64_t remainder = product % denominator;
    int64_t magnitude = remainder < 0 ? -remainder : remainder;
    if (magnitude * 2 >= denominator)
        quotient += product < 0 ? -1 : 1;
    if (quotient < INT32_MIN || quotient > INT32_MAX) return ZARC_FULL;
    *out = (int32_t)quotient;
    return ZARC_OK;
}
#endif
