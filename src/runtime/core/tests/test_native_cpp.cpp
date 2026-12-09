/* SPDX-License-Identifier: MIT */
#include "zarc/native_app.h"
#include "test_check.h"
extern "C" int zarc_native_cpp_regression(void) {
    zarc_native_app runtime{};
    ZARC_TEST_CHECK(zarc_native_init(&runtime,1,1,nullptr,nullptr,nullptr)==ZARC_INVALID);
    zarc_native_observation observation{};
    ZARC_TEST_CHECK(zarc_native_observation_validate(&observation)!=ZARC_OK);
    zarc_runtime core{};
    ZARC_TEST_CHECK(!zarc_ready(&core));
    ZARC_TEST_CHECK(zarc_native_app_find(&runtime,1)==-1);
    runtime.count=ZARC_MAX_SERVICES+1u;
    ZARC_TEST_CHECK(zarc_native_app_find(&runtime,1)==-1);
    return 0;
}
