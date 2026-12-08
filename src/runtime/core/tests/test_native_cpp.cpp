/* SPDX-License-Identifier: MIT */
#include "zarc/native_app.h"
#include <cassert>
extern "C" int zarc_native_cpp_regression(void) {
    zarc_native_app runtime{};
    assert(zarc_native_init(&runtime,1,1,nullptr,nullptr,nullptr)==ZARC_INVALID);
    zarc_native_observation observation{};
    assert(zarc_native_observation_validate(&observation)!=ZARC_OK);
    zarc_runtime core{};
    assert(!zarc_ready(&core));
    return 0;
}
