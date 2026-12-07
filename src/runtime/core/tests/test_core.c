/* SPDX-License-Identifier: MIT */
#include "zarc/core.h"
#include <stdio.h>
#include <string.h>
#define CHECK(x) do { if (!(x)) { printf("ZARC-CORE FAIL line %d\n",__LINE__);return 1; } } while(0)
struct handler_fixture { struct zarc_dispatcher *owner; unsigned calls; uint8_t desired; bool refuse; };
static enum zarc_result handle(void *context,const struct zarc_request *r)
{
    struct handler_fixture *f=context;
    ++f->calls;
    if (zarc_dispatch_close(f->owner)!=ZARC_CONFLICT) return ZARC_INVALID;
    if (f->refuse) return ZARC_UNAVAILABLE;
    f->desired=r->value; return ZARC_OK;
}
int zarc_core_test(void)
{
    struct zarc_request r={1,1,50,0,7,1,200,11},decoded={0};
    uint8_t b[ZARC_WIRE_SIZE]={0};
    const uint8_t golden[]={1,1,50,0,7,0,0,0,1,0,0,0,200,0,0,0,11,0,0,0};
    CHECK(zarc_encode(&r,b,sizeof b)==ZARC_OK && !memcmp(b,golden,sizeof b));
    CHECK(zarc_decode(b,sizeof b,&decoded)==ZARC_OK && decoded.principal==11 && decoded.value==50);
    CHECK(zarc_decode(b,sizeof b-1,&decoded)==ZARC_INVALID);
    b[0]=2;CHECK(zarc_decode(b,sizeof b,&decoded)==ZARC_INCOMPATIBLE && decoded.value==50);
    b[0]=1;b[2]=101;CHECK(zarc_decode(b,sizeof b,&decoded)==ZARC_INVALID && decoded.value==50);
    b[2]=50;
    struct zarc_link a={0},other={0};
    bool repeat=false;
    zarc_link_open(&a,7);zarc_link_open(&other,8);
    CHECK(zarc_admit(&a,&r,12,true,100,&repeat)==ZARC_DENIED);
    CHECK(zarc_admit(&a,&r,11,false,100,&repeat)==ZARC_DENIED);
    CHECK(zarc_admit(&a,&r,11,true,201,&repeat)==ZARC_EXPIRED);
    CHECK(zarc_admit(&a,&r,11,true,100,&repeat)==ZARC_OK && !repeat);
    CHECK(zarc_admit(&a,&r,11,true,101,&repeat)==ZARC_OK && repeat);
    r.value=25;CHECK(zarc_admit(&a,&r,11,true,101,&repeat)==ZARC_CONFLICT);
    CHECK(zarc_admit(&other,&r,11,true,101,&repeat)==ZARC_UNAVAILABLE);
    zarc_link_close(&a);CHECK(zarc_admit(&a,&r,11,true,101,&repeat)==ZARC_UNAVAILABLE);
    CHECK(other.available && other.session==8);
    struct zarc_dispatcher dispatch={0}, independent={0};
    struct handler_fixture handler={&dispatch,0,0,false}, separate={&independent,0,0,false};
    enum zarc_result outcome=ZARC_INVALID;
    r=(struct zarc_request){1,1,50,0,7,1,200,11};
    CHECK(zarc_dispatch_open(&dispatch,7,11)==ZARC_OK);
    CHECK(zarc_dispatch_open(&independent,7,11)==ZARC_OK);
    CHECK(zarc_dispatch_open(&dispatch,8,11)==ZARC_CONFLICT);
    CHECK(zarc_dispatch_request(&dispatch,&r,false,100,handle,&handler,&repeat,&outcome)==ZARC_DENIED && handler.calls==0);
    r.principal=12;
    CHECK(zarc_dispatch_request(&dispatch,&r,true,100,handle,&handler,&repeat,&outcome)==ZARC_DENIED && handler.calls==0);
    r.principal=11; r.major=2;
    CHECK(zarc_dispatch_request(&dispatch,&r,true,100,handle,&handler,&repeat,&outcome)==ZARC_INCOMPATIBLE && handler.calls==0);
    r.major=1;
    CHECK(zarc_dispatch_request(&dispatch,&r,true,201,handle,&handler,&repeat,&outcome)==ZARC_EXPIRED && handler.calls==0);
    CHECK(zarc_dispatch_request(&dispatch,&r,true,100,handle,&handler,&repeat,&outcome)==ZARC_OK && !repeat && outcome==ZARC_OK && handler.calls==1 && handler.desired==50);
    handler.refuse=true;
    CHECK(zarc_dispatch_request(&dispatch,&r,true,101,handle,&handler,&repeat,&outcome)==ZARC_OK && repeat && outcome==ZARC_OK && handler.calls==1);
    r.value=60;
    CHECK(zarc_dispatch_request(&dispatch,&r,true,101,handle,&handler,&repeat,&outcome)==ZARC_CONFLICT && handler.calls==1);
    r.id=2;
    CHECK(zarc_dispatch_request(&dispatch,&r,true,102,handle,&handler,&repeat,&outcome)==ZARC_OK && !repeat && outcome==ZARC_UNAVAILABLE && handler.calls==2 && handler.desired==50);
    handler.refuse=false;
    CHECK(zarc_dispatch_request(&dispatch,&r,true,103,handle,&handler,&repeat,&outcome)==ZARC_OK && repeat && outcome==ZARC_UNAVAILABLE && handler.calls==2);
    r.id=1; r.value=50;
    CHECK(zarc_dispatch_request(&dispatch,&r,true,104,handle,&handler,&repeat,&outcome)==ZARC_UNKNOWN && handler.calls==2);
    CHECK(zarc_dispatch_request(&independent,&r,true,104,handle,&separate,&repeat,&outcome)==ZARC_OK && !repeat && separate.calls==1);
    CHECK(zarc_dispatch_close(&dispatch)==ZARC_OK && zarc_dispatch_open(&dispatch,7,11)==ZARC_CONFLICT);
    CHECK(zarc_dispatch_open(&dispatch,8,11)==ZARC_OK);
    CHECK(zarc_dispatch_request(&dispatch,&r,true,105,handle,&handler,&repeat,&outcome)==ZARC_UNAVAILABLE && handler.calls==2);
    CHECK(zarc_dispatch_request(&independent,&r,true,105,handle,&separate,&repeat,&outcome)==ZARC_OK && repeat && separate.calls==1);
    r.session=8;
    CHECK(zarc_dispatch_request(&dispatch,&r,true,105,handle,&handler,&repeat,&outcome)==ZARC_OK && !repeat && handler.calls==3);
    CHECK(zarc_dispatch_close(&dispatch)==ZARC_OK && zarc_dispatch_close(&independent)==ZARC_OK);
    struct zarc_observation obs={3,2,100,10,true};
    CHECK(zarc_reconcile(&obs,3,1)==ZARC_OK && obs.measured_value==10);
    CHECK(zarc_reconcile(&obs,2,1)==ZARC_UNAVAILABLE);
    CHECK(zarc_reconcile(&obs,3,0)==ZARC_UNKNOWN);
    struct zarc_runtime rt={0};
    struct zarc_service services[]={{0,1,true,true,ZARC_STOPPED},{1,2,true,true,ZARC_STOPPED},{0,4,false,true,ZARC_STOPPED}};
    services[1].resources=1;CHECK(zarc_compose(&rt,services,3)==ZARC_CONFLICT && !rt.admitted);
    services[1].resources=2;services[0].dependencies=2;CHECK(zarc_compose(&rt,services,3)==ZARC_CONFLICT);
    services[0].dependencies=0;services[1].dependencies=8;CHECK(zarc_compose(&rt,services,3)==ZARC_INVALID);
    services[1].dependencies=1;services[0].hardware_ready=false;
    CHECK(zarc_compose(&rt,services,3)==ZARC_OK);
    CHECK(zarc_start(&rt)==ZARC_UNAVAILABLE && !zarc_ready(&rt) && !zarc_owns(&rt,2,2));
    rt.services[0].hardware_ready=true;CHECK(zarc_start(&rt)==ZARC_OK && zarc_ready(&rt));
    CHECK(zarc_owns(&rt,0,0) && !zarc_owns(&rt,1,0));
    CHECK(zarc_quiesce(&rt,0)==ZARC_CONFLICT && zarc_quiesce(&rt,1)==ZARC_OK);
    CHECK(!zarc_ready(&rt) && zarc_resume(&rt,1)==ZARC_OK);
    zarc_fault(&rt,0);CHECK(!zarc_ready(&rt) && rt.services[1].state==ZARC_FAULT && zarc_owns(&rt,2,2));
    zarc_stop(&rt);CHECK(!zarc_owns(&rt,2,2) && rt.services[0].state==ZARC_STOPPED);
    CHECK(zarc_start(&rt)==ZARC_OK && zarc_quiesce(&rt,1)==ZARC_OK);
    zarc_fault(&rt,0);
    CHECK(rt.services[1].state==ZARC_FAULT && zarc_owns(&rt,2,2));
    CHECK(zarc_resume(&rt,1)!=ZARC_OK);
    zarc_stop(&rt);
    struct zarc_queue q={0};struct zarc_event e={1,0,3,1},out={0};
    for (uint32_t i=0;i<ZARC_EVENT_CAPACITY;i++){e.sequence=i;CHECK(zarc_push(&q,&e)==ZARC_OK);}
    CHECK(zarc_push(&q,&e)==ZARC_FULL && q.dropped==1 && q.high_water==ZARC_EVENT_CAPACITY);
    for (uint32_t i=0;i<ZARC_EVENT_CAPACITY;i++) CHECK(zarc_pop(&q,&out)==ZARC_OK && out.sequence==i);
    CHECK(zarc_pop(&q,&out)==ZARC_UNAVAILABLE);
    struct zarc_timing t={0};
    CHECK(zarc_measure(&t,10,20,10)==ZARC_OK && zarc_measure(&t,20,31,10)==ZARC_OK);
    CHECK(t.samples==2 && t.misses==1 && t.max_elapsed_ms==11);
    CHECK(zarc_measure(&t,40,39,10)==ZARC_INVALID && t.samples==2);
    printf("ZARC-CORE PASS\n");return 0;
}
#ifndef __ZEPHYR__
int main(void){return zarc_core_test();}
#endif
