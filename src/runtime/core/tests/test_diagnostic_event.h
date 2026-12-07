/* SPDX-License-Identifier: MIT */
#include "zarc/diagnostic_event.h"
struct diag_fixture { unsigned evidence, calls; bool retain; };
static bool diag_sink(void *ctx, uint16_t code, uint32_t now,
                      enum zarc_diag_quality q, bool enabled, bool storage, int32_t value)
{
    struct diag_fixture *f = ctx;
    (void)code; (void)now; (void)q; (void)enabled; (void)storage; (void)value;
    ++f->evidence;
    return f->retain;
}
static enum zarc_result diag_call(void *ctx)
{
    ++((struct diag_fixture *)ctx)->calls;
    return ZARC_OK;
}
static int diagnostic_event_test(void)
{
    const struct zarc_diag_policy p = {1, 2, 2, 2, 10, true};
    struct zarc_diag_event e = {0};
    struct diag_fixture f = {0, 0, true};
    const struct zarc_diag_dependency dep = {&e, &p};
    CHECK(zarc_diag_dispatch(true, &dep, 1, 0, diag_call, &f) == ZARC_DENIED);
    CHECK(zarc_diag_sample(&e,&p,1,ZARC_DIAG_FAIL,true,false,42,diag_sink,&f)==ZARC_OK);
    CHECK(e.status==ZARC_DIAG_PENDING && !e.occurrences);
    CHECK(zarc_diag_sample(&e,&p,2,ZARC_DIAG_FAIL,true,false,43,diag_sink,&f)==ZARC_OK);
    CHECK(e.status==ZARC_DIAG_CONFIRMED && e.occurrences==1 && !e.stored);
    CHECK(zarc_diag_sample(&e,&p,3,ZARC_DIAG_FAIL,true,true,44,diag_sink,&f)==ZARC_OK);
    CHECK(e.stored && e.frame==44 && e.occurrences==1);
    CHECK(zarc_diag_sample(&e,&p,4,ZARC_DIAG_FAIL,false,false,45,diag_sink,&f)==ZARC_OK);
    CHECK(e.measured==ZARC_DIAG_FAIL && e.status==ZARC_DIAG_UNQUALIFIED && e.stored);
    CHECK(zarc_diag_dispatch(true,&dep,1,4,diag_call,&f)==ZARC_DENIED && !f.calls);
    CHECK(zarc_diag_dispatch(true,NULL,0,4,diag_call,&f)==ZARC_OK && f.calls==1);
    CHECK(zarc_diag_sample(&e,&p,5,ZARC_DIAG_PASS,false,true,0,diag_sink,&f)==ZARC_OK);
    CHECK(e.measured==ZARC_DIAG_PASS && e.stored && !zarc_diag_available(&e,&p,5));
    CHECK(zarc_diag_sample(&e,&p,6,ZARC_DIAG_PASS,true,false,0,diag_sink,&f)==ZARC_OK);
    CHECK(zarc_diag_sample(&e,&p,7,ZARC_DIAG_PASS,true,false,0,diag_sink,&f)==ZARC_OK);
    CHECK(e.stored && zarc_diag_available(&e,&p,7));
    CHECK(zarc_diag_dispatch(false,&dep,1,7,diag_call,&f)==ZARC_DENIED);
    CHECK(zarc_diag_dispatch(true,&dep,1,7,diag_call,&f)==ZARC_OK && f.calls==2);
    CHECK(zarc_diag_dispatch(true,&dep,1,17,diag_call,&f)==ZARC_DENIED && f.calls==2);
    CHECK(zarc_diag_sample(&e,&p,8,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_OK && e.stored);
    CHECK(zarc_diag_sample(&e,&p,9,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_OK && !e.stored);
    CHECK(f.evidence==9);
    e.occurrences=UINT16_MAX;
    CHECK(zarc_diag_sample(&e,&p,10,ZARC_DIAG_FAIL,true,true,1,diag_sink,&f)==ZARC_OK);
    CHECK(zarc_diag_sample(&e,&p,11,ZARC_DIAG_FAIL,true,true,2,diag_sink,&f)==ZARC_OK);
    CHECK(e.saturated && e.occurrences==UINT16_MAX);
    f.retain=false;
    CHECK(zarc_diag_sample(&e,&p,12,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_UNAVAILABLE);
    f.retain=true;
    CHECK(zarc_diag_sample(&e,&p,13,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_UNAVAILABLE);
    CHECK(e.status==ZARC_DIAG_PASSED && !zarc_diag_available(&e,&p,13));
    CHECK(zarc_diag_sample(&e,&p,13,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_INVALID);
    return 0;
}
