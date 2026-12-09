/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NUMERIC_TEST_H
#define ZARC_NUMERIC_TEST_H
#include "zarc/numeric.h"
static int numeric_test(void)
{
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
