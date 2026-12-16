/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NUMERIC_TEST_H
#define ZARC_NUMERIC_TEST_H
#include "zarc/numeric.h"
/* OAIF review reference: 0741c52b534628dc2db5bd291031c0db177e5a1f.
 * Expected numerical outcomes, not a normative contract or ABI change.
 * Three out-of-native-range inputs are covered by the offline adapter
 * campaign, not narrowed into a C argument. */
static int oaif_numeric_review_test(void)
{
    int32_t out;
    /* scale: zero */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_C(0),INT32_MAX,INT32_C(1),&out)==ZARC_OK && out==INT32_C(0));
    /* scale: exact */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_C(12),INT32_C(3),INT32_C(2),&out)==ZARC_OK && out==INT32_C(18));
    /* scale: positive-half */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_C(1),INT32_C(1),INT32_C(2),&out)==ZARC_OK && out==INT32_C(1));
    /* scale: negative-half */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(-INT32_C(1),INT32_C(1),INT32_C(2),&out)==ZARC_OK && out==-INT32_C(1));
    /* scale: negative-numerator */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_C(1),-INT32_C(1),INT32_C(2),&out)==ZARC_OK && out==-INT32_C(1));
    /* scale: two-negatives */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(-INT32_C(1),-INT32_C(1),INT32_C(2),&out)==ZARC_OK && out==INT32_C(1));
    /* scale: below-half */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_C(1),INT32_C(1),INT32_C(3),&out)==ZARC_OK && out==INT32_C(0));
    /* scale: above-half */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_C(2),INT32_C(1),INT32_C(3),&out)==ZARC_OK && out==INT32_C(1));
    /* scale: negative-above-half */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(-INT32_C(2),INT32_C(1),INT32_C(3),&out)==ZARC_OK && out==-INT32_C(1));
    /* scale: positive-round */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_C(7),INT32_C(1),INT32_C(2),&out)==ZARC_OK && out==INT32_C(4));
    /* scale: negative-round */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(-INT32_C(7),INT32_C(1),INT32_C(2),&out)==ZARC_OK && out==-INT32_C(4));
    /* scale: minimum */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_MIN,INT32_C(1),INT32_C(1),&out)==ZARC_OK && out==INT32_MIN);
    /* scale: maximum */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_MAX,INT32_C(1),INT32_C(1),&out)==ZARC_OK && out==INT32_MAX);
    /* scale: max-product-then-divide */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_MAX,INT32_MAX,INT32_MAX,&out)==ZARC_OK && out==INT32_MAX);
    /* scale: min-product-then-divide */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_MIN,INT32_MAX,INT32_MAX,&out)==ZARC_OK && out==INT32_MIN);
    /* scale: positive-overflow */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_MAX,INT32_C(2),INT32_C(1),&out)==ZARC_FULL && out==INT32_C(123456789));
    /* scale: negative-overflow */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_MIN,INT32_C(2),INT32_C(1),&out)==ZARC_FULL && out==INT32_C(123456789));
    /* scale: negate-min */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_MIN,-INT32_C(1),INT32_C(1),&out)==ZARC_FULL && out==INT32_C(123456789));
    /* scale: both-min */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_MIN,INT32_MIN,INT32_C(1),&out)==ZARC_FULL && out==INT32_C(123456789));
    /* scale: zero-denominator */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_C(1),INT32_C(1),INT32_C(0),&out)==ZARC_INVALID && out==INT32_C(123456789));
    /* scale: negative-denominator */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_C(1),INT32_C(1),-INT32_C(1),&out)==ZARC_INVALID && out==INT32_C(123456789));
    /* scale: round-to-overflow */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_MAX,INT32_MAX,INT32_C(2147483646),&out)==ZARC_FULL && out==INT32_C(123456789));
    /* scale: zero-numerator */
    out=INT32_C(123456789);
    CHECK(zarc_scale_i32(INT32_MIN,INT32_C(0),INT32_C(1),&out)==ZARC_OK && out==INT32_C(0));
    /* q16: q16-one-times-two */
    out=INT32_C(123456789);
    CHECK(zarc_q16_multiply(INT32_C(65536),INT32_C(131072),&out)==ZARC_OK && out==INT32_C(131072));
    /* q16: q16-half-tie */
    out=INT32_C(123456789);
    CHECK(zarc_q16_multiply(-INT32_C(1),INT32_C(32768),&out)==ZARC_OK && out==-INT32_C(1));
    /* q16: q16-max-times-two */
    out=INT32_C(123456789);
    CHECK(zarc_q16_multiply(INT32_MAX,INT32_C(131072),&out)==ZARC_FULL && out==INT32_C(123456789));
    /* q16: q16-min-times-one */
    out=INT32_C(123456789);
    CHECK(zarc_q16_multiply(INT32_MIN,INT32_C(65536),&out)==ZARC_OK && out==INT32_MIN);
    /* binary32: zero */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(0),&out)==ZARC_OK && out==INT32_C(0));
    /* binary32: negative-zero */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(2147483648),&out)==ZARC_OK && out==INT32_C(0));
    /* binary32: subnormal */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(8388607),&out)==ZARC_OK && out==INT32_C(0));
    /* binary32: below-half */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(1056964607),&out)==ZARC_OK && out==INT32_C(0));
    /* binary32: half */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(1056964608),&out)==ZARC_OK && out==INT32_C(1));
    /* binary32: negative-half */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(3204448256),&out)==ZARC_OK && out==-INT32_C(1));
    /* binary32: one-and-half */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(1069547520),&out)==ZARC_OK && out==INT32_C(2));
    /* binary32: negative-one-and-half */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(3217031168),&out)==ZARC_OK && out==-INT32_C(2));
    /* binary32: max-finite-i32 */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(1325400063),&out)==ZARC_OK && out==INT32_C(2147483520));
    /* binary32: min-i32 */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(3472883712),&out)==ZARC_OK && out==INT32_MIN);
    /* binary32: positive-overflow */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(1325400064),&out)==ZARC_FULL && out==INT32_C(123456789));
    /* binary32: negative-overflow */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(3472883713),&out)==ZARC_FULL && out==INT32_C(123456789));
    /* binary32: infinity */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(2139095040),&out)==ZARC_INVALID && out==INT32_C(123456789));
    /* binary32: negative-infinity */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(4286578688),&out)==ZARC_INVALID && out==INT32_C(123456789));
    /* binary32: nan */
    out=INT32_C(123456789);
    CHECK(zarc_binary32_to_i32(UINT32_C(2143289344),&out)==ZARC_INVALID && out==INT32_C(123456789));
    CHECK(zarc_scale_i32(1,1,1,0)==ZARC_INVALID);
    CHECK(zarc_q16_multiply(1,1,0)==ZARC_INVALID);
    CHECK(zarc_binary32_to_i32(0,0)==ZARC_INVALID);
    return 0;
}

static int numeric_test(void)
{
    CHECK(oaif_numeric_review_test()==0);
    int32_t out = 42;
    CHECK(zarc_scale_i32(1, 1, 2, &out) == ZARC_OK && out == 1);
    CHECK(zarc_scale_i32(-1, 1, 2, &out) == ZARC_OK && out == -1);
    CHECK(zarc_scale_i32(1, -1, 2, &out) == ZARC_OK && out == -1);
    CHECK(zarc_scale_i32(-1, -1, 2, &out) == ZARC_OK && out == 1);
    CHECK(zarc_scale_i32(1, 1, 3, &out) == ZARC_OK && out == 0);
    CHECK(zarc_scale_i32(-2, 1, 3, &out) == ZARC_OK && out == -1);
    CHECK(zarc_scale_i32(5, 1, 2, &out) == ZARC_OK && out == 3);
    CHECK(zarc_scale_i32(INT32_MIN, 1, 1, &out) == ZARC_OK && out == INT32_MIN);
    CHECK(zarc_scale_i32(INT32_MAX, INT32_MAX, INT32_MAX, &out) == ZARC_OK && out == INT32_MAX);
    CHECK(zarc_scale_i32(INT32_MIN, INT32_MAX, INT32_MAX, &out) == ZARC_OK && out == INT32_MIN);
    CHECK(zarc_scale_i32(INT32_MIN, INT32_MIN, 1, &out) == ZARC_FULL && out == INT32_MIN);
    CHECK(zarc_scale_i32(INT32_MIN, -1, 1, &out) == ZARC_FULL && out == INT32_MIN);
    CHECK(zarc_scale_i32(INT32_MAX, 2, 1, &out) == ZARC_FULL && out == INT32_MIN);
    CHECK(zarc_scale_i32(INT32_MIN, 2, 1, &out) == ZARC_FULL && out == INT32_MIN);
    CHECK(zarc_scale_i32(7, 1, 0, &out) == ZARC_INVALID && out == INT32_MIN);
    CHECK(zarc_scale_i32(7, 1, -1, &out) == ZARC_INVALID && out == INT32_MIN);
    CHECK(zarc_scale_i32(7, 1, 1, 0) == ZARC_INVALID);
    CHECK(zarc_scale_i32(INT32_MIN, 0, 1, &out) == ZARC_OK && out == 0);
    /* Raw IEEE binary32 golden vectors, no host FP arithmetic required. */
    CHECK(zarc_binary32_to_i32(UINT32_C(0x00000000),&out)==ZARC_OK && out==0);
    CHECK(zarc_binary32_to_i32(UINT32_C(0x80000000),&out)==ZARC_OK && out==0);
    CHECK(zarc_binary32_to_i32(UINT32_C(0x007fffff),&out)==ZARC_OK && out==0);
    CHECK(zarc_binary32_to_i32(UINT32_C(0x3effffff),&out)==ZARC_OK && out==0);
    CHECK(zarc_binary32_to_i32(UINT32_C(0x3f000000),&out)==ZARC_OK && out==1);
    CHECK(zarc_binary32_to_i32(UINT32_C(0xbf000000),&out)==ZARC_OK && out==-1);
    CHECK(zarc_binary32_to_i32(UINT32_C(0x3fc00000),&out)==ZARC_OK && out==2);
    CHECK(zarc_binary32_to_i32(UINT32_C(0xbfc00000),&out)==ZARC_OK && out==-2);
    CHECK(zarc_binary32_to_i32(UINT32_C(0x4effffff),&out)==ZARC_OK && out==2147483520);
    CHECK(zarc_binary32_to_i32(UINT32_C(0xcf000000),&out)==ZARC_OK && out==INT32_MIN);
    CHECK(zarc_binary32_to_i32(UINT32_C(0x4f000000),&out)==ZARC_FULL && out==INT32_MIN);
    CHECK(zarc_binary32_to_i32(UINT32_C(0xcf000001),&out)==ZARC_FULL && out==INT32_MIN);
    CHECK(zarc_binary32_to_i32(UINT32_C(0x7f800000),&out)==ZARC_INVALID && out==INT32_MIN);
    CHECK(zarc_binary32_to_i32(UINT32_C(0x7fc00000),&out)==ZARC_INVALID && out==INT32_MIN);
    CHECK(zarc_q16_multiply(98304,131072,&out)==ZARC_OK && out==196608);
    CHECK(zarc_q16_multiply(-1,32768,&out)==ZARC_OK && out==-1);
    CHECK(zarc_q16_multiply(INT32_MAX,131072,&out)==ZARC_FULL && out==-1);
    /* Check the actual compiler/CPU's selected native float encoding.
     * Unsupported representations must refuse without modifying output. */
    out=77;
    const enum zarc_result native=zarc_native_float_to_i32(1.5f,&out);
    CHECK((native==ZARC_OK && out==2) || (native==ZARC_UNAVAILABLE && out==77));
    if (native==ZARC_OK) {
        CHECK(zarc_native_float_to_i32(-1.5f,&out)==ZARC_OK && out==-2);
        CHECK(zarc_native_float_to_i32(-0.0f,&out)==ZARC_OK && out==0);
    }
    return 0;
}
#endif
