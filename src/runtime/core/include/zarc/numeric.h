/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NUMERIC_H
#define ZARC_NUMERIC_H
#include "zarc/core.h"
#include <float.h>
#include <string.h>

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
/* RT-025: explicit IEEE-754 binary32 input encoding, independent of host
 * floating-point rounding mode, exception flags, subnormal handling or
 * FPU availability. Convert to signed integer with nearest, ties away
 * from zero. NaN/infinity refused, finite overflow refused, signed zero
 * and subnormals round to zero. Input is a numerical bit pattern, not
 * native byte order; serialization must establish that separately. */
static inline enum zarc_result zarc_binary32_to_i32(uint32_t bits,int32_t *out)
{
    if (!out) return ZARC_INVALID;
    const bool negative=(bits>>31)!=0u;
    const unsigned exponent=(bits>>23)&255u;
    uint64_t magnitude=bits&UINT32_C(0x7fffff);
    if (exponent==255u) return ZARC_INVALID;
    if (!exponent || exponent<126u) { *out=0; return ZARC_OK; }
    magnitude|=UINT32_C(0x800000);
    const int shift=(int)exponent-150;
    if (shift>=0) {
        if (shift>8) return ZARC_FULL;
        magnitude<<=(unsigned)shift;
    } else {
        const unsigned n=(unsigned)-shift;
        magnitude=(magnitude+(UINT64_C(1)<<(n-1u)))>>n;
    }
    const uint64_t limit=negative?UINT64_C(2147483648):UINT64_C(2147483647);
    if (magnitude>limit) return ZARC_FULL;
    *out=negative?(int32_t)-(int64_t)magnitude:(int32_t)magnitude;
    return ZARC_OK;
}

/* Explicit fixed-point Q16.16 multiplication, signed 32-bit operands,
 * signed 64-bit intermediate, no dependence on compiler FP optimizations.
 * Precision is 1/65536, nearest ties away, no saturation or wrap. */
static inline enum zarc_result zarc_q16_multiply(int32_t a,int32_t b,int32_t *out)
{
    return zarc_scale_i32(a,b,65536,out);
}
/* Native float adapter only for selected IEEE binary32 representation.
 * Reject incompatible format or byte/word order rather than silently
 * interpreting it. No FP arithmetic is performed by this adapter;
 * native FP-using algorithms require their own context/rounding admission. */
static inline enum zarc_result zarc_native_float_to_i32(float value,int32_t *out)
{
    if (!out) return ZARC_INVALID;
    if (sizeof(float)!=sizeof(uint32_t) || FLT_RADIX!=2 ||
        FLT_MANT_DIG!=24 || FLT_MAX_EXP!=128 || FLT_MIN_EXP!=-125)
        return ZARC_UNAVAILABLE;
    const float one=1.0f,negative_zero=-0.0f;
    uint32_t bits=0,one_bits=0,zero_bits=0;
    memcpy(&one_bits,&one,sizeof one_bits);
    memcpy(&zero_bits,&negative_zero,sizeof zero_bits);
    if (one_bits!=UINT32_C(0x3f800000) || zero_bits!=UINT32_C(0x80000000))
        return ZARC_UNAVAILABLE;
    memcpy(&bits,&value,sizeof bits);
    return zarc_binary32_to_i32(bits,out);
}
#endif
