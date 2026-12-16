/* SPDX-License-Identifier: Apache-2.0 */
#include "model.h"
#ifdef __ZEPHYR__
#include <zephyr/ztest.h>
#define CHECK(x) zassert_true((x), "%s", #x)
#define CASE(name) ZTEST(sensor_actuator, name)
#else
#include "../../../../src/runtime/core/tests/test_check.h"
#include <stdio.h>
#define CHECK(x) ZARC_TEST_CHECK(x)
#define CASE(name) static void name(void)
#endif

CASE(test_nominal_and_limits)
{
    struct zarc_model m;
    zarc_model_reset(&m);
    CHECK(zarc_model_step(&m, 250, ZARC_NONE, false));
    CHECK(m.drive == 250 && m.position == 100 && m.feedback == 100);
    CHECK(zarc_model_step(&m, 250, ZARC_NONE, false));
    CHECK(m.position == 200);
    CHECK(zarc_model_step(&m, 250, ZARC_NONE, false));
    CHECK(m.position == 250 && m.quality == ZARC_VALID);
    for (unsigned i = 0; i < 10; ++i) {
        CHECK(zarc_model_step(&m, 1000, ZARC_NONE, false));
    }
    CHECK(m.position == 1000);
    CHECK(!zarc_model_step(&m, 1001, ZARC_NONE, false));
    CHECK(!zarc_model_step(&m, 0, (enum zarc_fault)99, false));
    CHECK(m.position == 1000 && m.drive == 1000 && !m.latched);
    CHECK(!zarc_model_step(0, 0, ZARC_NONE, false));
    for (unsigned i = 0; i < 11; ++i) {
        CHECK(zarc_model_step(&m, 0, ZARC_NONE, false));
    }
    CHECK(m.position == 0 && m.feedback == 0);
}

CASE(test_dropout_latch_recovery)
{
    struct zarc_model m;
    zarc_model_reset(&m);
    CHECK(zarc_model_step(&m, 500, ZARC_NONE, false));
    CHECK(zarc_model_step(&m, 500, ZARC_NONE, false));
    CHECK(zarc_model_step(&m, 500, ZARC_SENSOR_DROPOUT, true));
    CHECK(m.position == 100 && m.drive == 0 && m.latched);
    CHECK(m.quality == ZARC_UNAVAILABLE && m.feedback == 0);
    CHECK(zarc_model_step(&m, 500, ZARC_NONE, false));
    CHECK(m.position == 0 && m.latched && m.drive == 0);
    CHECK(m.quality == ZARC_VALID);
    CHECK(zarc_model_step(&m, 500, ZARC_NONE, true));
    CHECK(!m.latched && m.position == 100 && m.drive == 500);
}

CASE(test_stuck_feedback_and_reset)
{
    struct zarc_model m;
    zarc_model_reset(&m);
    CHECK(zarc_model_step(&m, 1000, ZARC_NONE, false));
    CHECK(zarc_model_step(&m, 1000, ZARC_NONE, false));
    CHECK(zarc_model_step(&m, 1000, ZARC_FEEDBACK_STUCK, false));
    CHECK(m.feedback == 200 && m.position == 100);
    CHECK(m.quality == ZARC_STUCK && m.latched && m.drive == 0);
    CHECK(zarc_model_step(&m, 1000, ZARC_FEEDBACK_STUCK, true));
    CHECK(m.feedback == 200 && m.position == 0 && m.latched);
    zarc_model_reset(&m);
    CHECK(m.feedback == 0 && m.position == 0 && m.drive == 0);
    CHECK(m.quality == ZARC_VALID && !m.latched);
}

#ifdef __ZEPHYR__
ZTEST_SUITE(sensor_actuator, NULL, NULL, NULL, NULL, NULL);
#else
int main(void)
{
    test_nominal_and_limits();
    test_dropout_latch_recovery();
    test_stuck_feedback_and_reset();
    puts("3 functional model cases passed");
    return 0;
}
#endif
