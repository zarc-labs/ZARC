/* SPDX-License-Identifier: MIT */
#include "zarc/core.h"
#include <stdio.h>
#include <string.h>
#define CHECK(x) do { if (!(x)) { printf("ZARC-CORE FAIL line %d\n",__LINE__);return 1; } } while(0)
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
    /* Faulted providers invalidate dependent readiness even during suspension.
     * A stop/start must not reuse readiness established before that fault. */
    struct zarc_runtime recovery={0};
    const struct zarc_service chain[]={
        {2,1,true,true,ZARC_STOPPED}, /* reverse registration order */
        {4,2,true,true,ZARC_STOPPED},
        {0,4,true,true,ZARC_STOPPED},
        {0,8,false,true,ZARC_STOPPED}
    };
    CHECK(zarc_compose(&recovery,chain,4)==ZARC_OK);
    CHECK(zarc_start(&recovery)==ZARC_OK);
    CHECK(zarc_quiesce(&recovery,0)==ZARC_OK);
    CHECK(zarc_quiesce(&recovery,1)==ZARC_OK);
    zarc_fault(&recovery,2);
    CHECK(recovery.services[0].state==ZARC_FAULT && recovery.services[1].state==ZARC_FAULT);
    CHECK(!recovery.services[0].hardware_ready && !recovery.services[1].hardware_ready && !recovery.services[2].hardware_ready);
    CHECK(zarc_owns(&recovery,3,3) && recovery.services[3].hardware_ready);
    CHECK(!zarc_owns(&recovery,2,2) && !zarc_ready(&recovery));
    CHECK(zarc_resume(&recovery,0)!=ZARC_OK);
    zarc_stop(&recovery);
    CHECK(zarc_start(&recovery)==ZARC_UNAVAILABLE);
    recovery.services[2].hardware_ready=true;
    CHECK(zarc_start(&recovery)==ZARC_UNAVAILABLE);
    recovery.services[0].hardware_ready=true;
    recovery.services[1].hardware_ready=true;
    CHECK(zarc_start(&recovery)==ZARC_OK && zarc_ready(&recovery));
    zarc_stop(&recovery);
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
