/* SPDX-License-Identifier: MIT */
#include "zarc/core.h"
#include <stdio.h>
#include <string.h>
#define CHECK(x) do { if (!(x)) { printf("ZARC-CORE FAIL line %d\n",__LINE__);return 1; } } while(0)
struct desired_fixture { struct zarc_request_executor *executor; unsigned calls; uint8_t value; bool ambiguous; };
static enum zarc_result desired_handler(void *p,const struct zarc_request *r)
{
    struct desired_fixture *f=p;
    if (zarc_request_executor_close(f->executor)!=ZARC_CONFLICT) return ZARC_INVALID;
    ++f->calls; f->value=r->value;
    return f->ambiguous?ZARC_UNKNOWN:ZARC_OK;
}
static int executor_test(void)
{
    struct zarc_request_executor e={0},other={0};
    struct desired_fixture f={&e,0,0,false},g={&other,0,0,false};
    struct zarc_request_outcome out={ZARC_FULL,true};
    struct zarc_request r={1,1,50,0,7,1,200,11};
    CHECK(zarc_request_executor_open(&e,7,11)==ZARC_OK);
    CHECK(zarc_request_executor_open(&e,8,11)==ZARC_CONFLICT);
    CHECK(zarc_request_executor_open(&other,7,12)==ZARC_OK);
    CHECK(zarc_request_execute(&e,&r,12,true,100,desired_handler,&f,&out)==ZARC_DENIED && f.calls==0 && out.handler_result==ZARC_FULL);
    CHECK(zarc_request_execute(&e,&r,11,false,100,desired_handler,&f,&out)==ZARC_DENIED);
    CHECK(zarc_request_execute(&e,&r,11,true,100,desired_handler,&f,&out)==ZARC_OK && !out.repeat && out.handler_result==ZARC_OK && f.value==50 && f.calls==1);
    CHECK(zarc_request_execute(&e,&r,11,true,101,desired_handler,&f,&out)==ZARC_OK && out.repeat && f.calls==1);
    r.value=51;
    CHECK(zarc_request_execute(&e,&r,11,true,102,desired_handler,&f,&out)==ZARC_CONFLICT && f.calls==1);
    r.id=2; f.ambiguous=true;
    CHECK(zarc_request_execute(&e,&r,11,true,103,desired_handler,&f,&out)==ZARC_OK && !out.repeat && out.handler_result==ZARC_UNKNOWN && f.value==51 && f.calls==2);
    CHECK(zarc_request_execute(&e,&r,11,true,104,desired_handler,&f,&out)==ZARC_OK && out.repeat && out.handler_result==ZARC_UNKNOWN && f.calls==2);
    r.id=1; r.value=50;
    CHECK(zarc_request_execute(&e,&r,11,true,105,desired_handler,&f,&out)==ZARC_UNKNOWN && f.calls==2);
    r.id=3; r.valid_until_ms=104;
    CHECK(zarc_request_execute(&e,&r,11,true,106,desired_handler,&f,&out)==ZARC_EXPIRED && f.calls==2);
    CHECK(zarc_request_execute(&e,&r,11,true,1,desired_handler,&f,&out)==ZARC_UNAVAILABLE && !e.link.available);
    CHECK(zarc_request_executor_open(&e,7,11)==ZARC_CONFLICT);
    CHECK(zarc_request_executor_open(&e,8,11)==ZARC_OK);
    CHECK(zarc_request_execute(&e,&r,11,true,2,desired_handler,&f,&out)==ZARC_UNAVAILABLE);
    r.session=7; r.principal=12; r.id=1; r.valid_until_ms=200;
    CHECK(zarc_request_execute(&other,&r,12,true,2,desired_handler,&g,&out)==ZARC_OK && g.calls==1 && f.calls==2);
    CHECK(zarc_request_executor_close(&e)==ZARC_OK && other.link.available);
    CHECK(zarc_request_executor_close(&other)==ZARC_OK);
    return 0;
}
int zarc_core_test(void)
{
    CHECK(executor_test()==0);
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
    CHECK(zarc_start(&rt)==ZARC_OK);
    CHECK(zarc_quiesce(&rt,1)==ZARC_OK && zarc_quiesce(&rt,2)==ZARC_OK);
    zarc_fault(&rt,0);
    CHECK(rt.services[1].state==ZARC_FAULT && rt.services[2].state==ZARC_QUIESCENT);
    CHECK(zarc_resume(&rt,1)==ZARC_INVALID && zarc_resume(&rt,2)==ZARC_OK && zarc_owns(&rt,2,2));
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
