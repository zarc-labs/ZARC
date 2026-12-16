/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/native_app.h"
#include "test_check.h"
namespace {

struct callbacks {
    unsigned started = 0;
    unsigned stopped = 0;
};

int start(void *context) {
    ++static_cast<callbacks *>(context)->started;
    return 0;
}

int stop(void *context) {
    ++static_cast<callbacks *>(context)->stopped;
    return 0;
}

int change(void *) { return 0; }
int event(void *, const zarc_native_observation *) { return 0; }
uint32_t clock_ms(void *) { return 0; }
int resource(void *, uint8_t, uint32_t) { return 0; }

void checked_composition() {
    zarc_native_app runtime{};
    callbacks calls{};
    ZARC_TEST_CHECK(zarc_native_init(&runtime,1,1,nullptr,clock_ms,resource)==ZARC_OK);
    zarc_native_descriptor descriptor{};
    descriptor.id=1;
    descriptor.abi=ZARC_NATIVE_APP_ABI;
    descriptor.deadline_ms=10;
    descriptor.producer[0]='s';
    descriptor.resources=1;
    descriptor.mandatory=true;
    descriptor.context=&calls;
    descriptor.start=start;
    descriptor.stop=stop;
    descriptor.pause=change;
    descriptor.resume=change;
    descriptor.event=event;
    ZARC_TEST_CHECK(zarc_native_register(&runtime,&descriptor)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_register(&runtime,&descriptor)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_compose(&runtime)==ZARC_OK);

    const zarc_native_transition_limits limits{1,5,7,9,11};
    const zarc_native_lifecycle_policy policy{&limits,1,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    zarc_native_transition_report report{};
    ZARC_TEST_CHECK(zarc_native_start_checked(&runtime,&policy,&report)==ZARC_OK);
    ZARC_TEST_CHECK(calls.started==1 && calls.stopped==0);
    ZARC_TEST_CHECK(report.epoch==runtime.epoch && report.fault_policy==policy.fault_policy);
    ZARC_TEST_CHECK(report.policy_count==1 && report.limits[0].resume_ms==11 &&
                    report.records[0].limit_ms==5 && report.records[0].timing_valid);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&runtime,&policy,&report)==ZARC_OK);
    ZARC_TEST_CHECK(calls.stopped==1 && report.count==1 && report.records[0].limit_ms==7);
}

}

extern "C" int zarc_native_cpp_regression(void) {
    checked_composition();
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
