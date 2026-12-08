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
    return 0;
}
#endif
