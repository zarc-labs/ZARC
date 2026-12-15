/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/power_loss_response.h"
struct power_loss_fixture {
    struct zarc_power_loss_response *owner;
    uint32_t now, duration;
    unsigned calls;
    bool succeed, regress;
    enum zarc_result release_during_callback;
    enum zarc_power_loss_action observed;
};
static uint32_t power_loss_clock(void *ctx)
{
    return ((struct power_loss_fixture *)ctx)->now;
}
static bool power_loss_operation(void *ctx,enum zarc_power_loss_action action)
{
    struct power_loss_fixture *f=ctx;
    struct zarc_power_loss_report ignored;
    ++f->calls; f->observed=action;
    f->release_during_callback=zarc_power_loss_release(f->owner);
    if (f->release_during_callback!=ZARC_CONFLICT ||
        zarc_power_loss_notify(f->owner,f->owner->policy.epoch,10,true,&ignored)!=ZARC_CONFLICT)
        return false;
    if (f->regress) --f->now; else f->now+=f->duration;
    return f->succeed;
}
static int power_loss_response_test(void)
{
    const struct zarc_power_loss_policy selected={7,20,5,ZARC_POWER_LOSS_PERSIST};
    struct zarc_power_loss_policy policy=selected;
    struct zarc_power_loss_response r={0};
    struct power_loss_fixture f={.owner=&r,.now=12,.duration=5,.succeed=true};
    struct zarc_power_loss_report report={0};
    CHECK(zarc_power_loss_bind(&r,&policy,false,&f,power_loss_clock,power_loss_operation)==ZARC_DENIED);
    policy.work_budget_ms=20;
    CHECK(zarc_power_loss_bind(&r,&policy,true,&f,power_loss_clock,power_loss_operation)==ZARC_INVALID);
    policy=selected;
    CHECK(zarc_power_loss_bind(&r,&policy,true,&f,power_loss_clock,power_loss_operation)==ZARC_OK);
    CHECK(zarc_power_loss_release(&r)==ZARC_CONFLICT);
    policy.action=ZARC_POWER_LOSS_QUIESCE;
    CHECK(zarc_power_loss_notify(&r,6,10,true,&report)==ZARC_DENIED);
    CHECK(zarc_power_loss_notify(&r,7,10,false,&report)==ZARC_DENIED);
    CHECK(!f.calls && !r.consumed);
    CHECK(zarc_power_loss_notify(&r,7,10,true,&report)==ZARC_OK);
    CHECK(report.attempted && report.timing_valid && report.callback_succeeded &&
          report.begin_ms==12 && report.end_ms==17 && f.calls==1 &&
          f.observed==ZARC_POWER_LOSS_PERSIST);
    CHECK(zarc_power_loss_notify(&r,7,10,true,&report)==ZARC_CONFLICT && f.calls==1);
    CHECK(zarc_power_loss_bind(&r,&selected,true,&f,power_loss_clock,power_loss_operation)==ZARC_CONFLICT);
    CHECK(r.notification_complete && f.release_during_callback==ZARC_CONFLICT);
    CHECK(zarc_power_loss_release(&r)==ZARC_OK && !r.bound && r.retired_epoch==7);
    CHECK(zarc_power_loss_release(&r)==ZARC_INVALID);
    CHECK(zarc_power_loss_notify(&r,7,10,true,&report)==ZARC_DENIED);
    CHECK(zarc_power_loss_bind(&r,&selected,true,&f,power_loss_clock,power_loss_operation)==ZARC_CONFLICT);
    struct zarc_power_loss_policy next={8,20,5,ZARC_POWER_LOSS_QUIESCE};
    f.now=12;
    CHECK(zarc_power_loss_bind(&r,&next,false,&f,power_loss_clock,power_loss_operation)==ZARC_DENIED);
    CHECK(zarc_power_loss_bind(&r,&next,true,&f,power_loss_clock,power_loss_operation)==ZARC_OK);
    CHECK(r.retired_epoch==7 && !r.notification_complete);
    CHECK(zarc_power_loss_notify(&r,7,10,true,&report)==ZARC_DENIED);
    CHECK(zarc_power_loss_notify(&r,8,10,true,&report)==ZARC_OK);
    CHECK(f.calls==2 && f.observed==ZARC_POWER_LOSS_QUIESCE);
    CHECK(zarc_power_loss_release(&r)==ZARC_OK && r.retired_epoch==8);
    CHECK(zarc_power_loss_bind(&r,&next,true,&f,power_loss_clock,power_loss_operation)==ZARC_CONFLICT);
    /* Late admission, exact hold-up boundary, failed callback, overrun and
     * regressed clock. Reset here simulates distinct isolated fixture boots. */
    for (unsigned i=0;i<6;++i) {
        r=(struct zarc_power_loss_response){0};
        f=(struct power_loss_fixture){.owner=&r,.now=12,.duration=5,.succeed=true};
        CHECK(zarc_power_loss_bind(&r,&policy,true,&f,power_loss_clock,power_loss_operation)==ZARC_OK);
        if (i==0) f.now=25;
        if (i==1) f.now=30;
        if (i==2) f.succeed=false;
        if (i==3) f.duration=6;
        if (i==4) f.regress=true;
        if (i==5) f.now=9;
        enum zarc_result result=zarc_power_loss_notify(&r,7,10,true,&report);
        CHECK(r.consumed && r.notification_complete);
        if (i<2) CHECK(result==ZARC_EXPIRED && !report.attempted && !f.calls);
        else if (i==5) CHECK(result==ZARC_UNAVAILABLE && !report.timing_valid && !f.calls);
        else {
            CHECK(f.calls==1 && report.attempted && f.observed==ZARC_POWER_LOSS_QUIESCE);
            CHECK(result==(i==2?ZARC_UNAVAILABLE:ZARC_UNKNOWN));
            CHECK(report.timing_valid==(i!=4));
        }
        CHECK(zarc_power_loss_notify(&r,7,10,true,&report)==ZARC_CONFLICT);
        CHECK(zarc_power_loss_release(&r)==ZARC_OK && r.retired_epoch==7);
    }
    return 0;
}
