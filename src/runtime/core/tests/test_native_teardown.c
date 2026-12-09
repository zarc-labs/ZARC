/* SPDX-License-Identifier: MIT */
#include "zarc/native_app.h"
#include "zarc/native_selection.h"
#include <stdio.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "%s:%d: %s\n", __func__, __LINE__, #x); return 1; } } while (0)

struct fixture;
struct service {
    struct fixture *f;
    unsigned id;
    bool live, fail_stop, fail_start, fail_event;
};
struct fixture {
    struct zarc_native_app rt;
    struct service s[ZARC_MAX_SERVICES];
    unsigned log[40], used;
    uint32_t now, effects;
};
static int record(struct service *s,unsigned offset)
{
    if (s->f->used>=sizeof s->f->log/sizeof s->f->log[0]) return 1;
    s->f->log[s->f->used++]=s->id+offset;
    return 0;
}
static int start(void *p)
{
    struct service *s=p;
    if (s->live || record(s,0)) return 1;
    s->live=true; /* A failed start may have acquired resources. */
    return s->fail_start;
}
static int stop(void *p)
{
    struct service *s=p;
    if (!s->live || record(s,10)) return 1;
    if (s->fail_stop) return 1;
    s->live=false;
    return 0;
}
static int change(void *p) { return !((struct service *)p)->live; }
static int event(void *p,const struct zarc_native_observation *o)
{
    struct service *s=p;
    if (!s->live || s->fail_event) return 1;
    return zarc_native_access(&s->f->rt,s->id,(uint8_t)(s->id-1),(uint32_t)o->value)!=ZARC_OK;
}
static uint32_t clock_ms(void *p) { return ((struct fixture *)p)->now; }
static int resource(void *p,uint8_t id,uint32_t value)
{
    struct fixture *f=p;
    if (id>=ZARC_MAX_SERVICES || !f->s[id].live || value!=42) return 1;
    ++f->effects;
    return 0;
}
static int setup(struct fixture *f)
{
    static const char *names[]={"provider","middle","leaf","independent"};
    static const unsigned registration[]={2,3,0,1};
    CHECK(zarc_native_init(&f->rt,4,15,f,clock_ms,resource)==ZARC_OK);
    for (unsigned i=0;i<4;++i) {
        f->s[i].f=f; f->s[i].id=i+1;
    }
    for (unsigned n=0;n<4;++n) {
        unsigned i=registration[n];
        struct zarc_native_descriptor d={.id=i+1,.abi=ZARC_NATIVE_APP_ABI,
            .deadline_ms=10,.resources=(uint16_t)(1u<<i),.mandatory=true,
            .context=&f->s[i],.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
        strcpy(d.producer,names[i]);
        if (i==1 || i==2) { d.dependency_count=1; d.dependencies[0]=i; }
        CHECK(zarc_native_register(&f->rt,&d)==ZARC_OK);
    }
    CHECK(zarc_native_route_add(&f->rt,1,3,0)==ZARC_OK);
    CHECK(zarc_native_compose(&f->rt)==ZARC_OK);
    return 0;
}
static int verify_blocked_chain(struct fixture *f)
{
    CHECK(f->s[0].live && f->s[1].live && f->s[2].live);
    CHECK(!f->s[3].live);
    CHECK(f->rt.faulted && !f->rt.running && f->rt.epoch==1);
    CHECK(zarc_native_start(&f->rt)==ZARC_CONFLICT);
    CHECK(zarc_native_access(&f->rt,1,0,42)==ZARC_UNAVAILABLE);
    CHECK(zarc_native_access(&f->rt,3,2,42)==ZARC_UNAVAILABLE);
    return 0;
}
static int shutdown_retry(void)
{
    struct fixture f={0};
    CHECK(setup(&f)==0);
    CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    CHECK(f.used==4 && f.log[0]==1 && f.log[1]==2 && f.log[2]==3 && f.log[3]==4);
    f.s[2].fail_stop=true;
    CHECK(zarc_native_stop(&f.rt)==ZARC_UNAVAILABLE);
    CHECK(verify_blocked_chain(&f)==0);
    CHECK(f.used==6 && f.log[4]==14 && f.log[5]==13);
    CHECK(zarc_native_stop(&f.rt)==ZARC_UNAVAILABLE);
    CHECK(verify_blocked_chain(&f)==0);
    CHECK(f.used==7 && f.log[6]==13);
    f.s[2].fail_stop=false;
    CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    CHECK(f.used==10 && f.log[7]==13 && f.log[8]==12 && f.log[9]==11);
    CHECK(!f.rt.started && !f.rt.faulted && f.rt.epoch==2);
    for (unsigned i=0;i<4;++i) CHECK(!f.s[i].live);
    CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    CHECK(zarc_native_access(&f.rt,4,3,42)==ZARC_OK && f.effects==1);
    CHECK(zarc_native_stop(&f.rt)==ZARC_OK && f.rt.epoch==3);
    return 0;
}
static int startup_rollback(void)
{
    struct fixture f={0};
    CHECK(setup(&f)==0);
    f.s[2].fail_start=true; f.s[2].fail_stop=true;
    CHECK(zarc_native_start(&f.rt)==ZARC_UNAVAILABLE);
    CHECK(verify_blocked_chain(&f)==0);
    /* Mandatory failed startup attempts cleanup once; retry is explicit. */
    CHECK(f.used==4 && f.log[0]==1 && f.log[1]==2 && f.log[2]==3 && f.log[3]==13);
    f.s[2].fail_stop=false; f.s[2].fail_start=false;
    CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    CHECK(f.used==7 && f.log[4]==13 && f.log[5]==12 && f.log[6]==11);
    CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    return 0;
}
static int dispatch_rollback(void)
{
    struct fixture f={0};
    CHECK(setup(&f)==0 && zarc_native_start(&f.rt)==ZARC_OK);
    struct zarc_native_observation o={.version=1,.epoch=1,.generation=1,.tick=10,.value=42,.quality=ZARC_OBSERVATION_GOOD,.producer="provider"};
    uint8_t wire[72]; size_t n=0; f.now=10;
    CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    CHECK(zarc_native_dispatch(&f.rt,1,3,0,wire,n)==ZARC_OK && f.effects==1);
    f.s[2].fail_event=true; f.s[2].fail_stop=true;
    o.generation=2;
    CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    CHECK(zarc_native_dispatch(&f.rt,1,3,0,wire,n)==ZARC_UNAVAILABLE && f.effects==1);
    CHECK(verify_blocked_chain(&f)==0);
    CHECK(f.used==6 && f.log[4]==14 && f.log[5]==13);
    f.s[2].fail_event=false; f.s[2].fail_stop=false;
    CHECK(zarc_native_stop(&f.rt)==ZARC_OK && zarc_native_start(&f.rt)==ZARC_OK);
    CHECK(zarc_native_dispatch(&f.rt,1,3,0,wire,n)==ZARC_UNKNOWN && f.effects==1);
    o.epoch=2; o.generation=1;
    CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    CHECK(zarc_native_dispatch(&f.rt,1,3,0,wire,n)==ZARC_OK && f.effects==2);
    CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    return 0;
}
static int selection_admission(void)
{
    struct fixture f={0};
    struct zarc_native_selection_entry e[4]={0};
    const char *names[]={"provider","middle","leaf","independent"};
    struct zarc_native_selection_target target={
        .known_features=3,.available_features=1,.known_modes=3,.mode=1,
        .budget={300,600,300}};
    const struct zarc_native_route route={1,3,0};
    struct zarc_native_allocation totals={99,99,99};
    CHECK(zarc_native_init(&f.rt,4,15,&f,clock_ms,resource)==ZARC_OK);
    for (unsigned i=0;i<4;++i) {
        f.s[i].f=&f; f.s[i].id=i+1;
        e[i].descriptor=(struct zarc_native_descriptor){
            .id=i+1,.abi=ZARC_NATIVE_APP_ABI,.deadline_ms=10,
            .resources=(uint16_t)(1u<<i),.mandatory=i<3,
            .context=&f.s[i],.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
        strcpy(e[i].descriptor.producer,names[i]);
        e[i].selected=i<3; e[i].allocation_declared=true;
        e[i].allowed_modes=1; e[i].required_features=1;
        e[i].allocation=(struct zarc_native_allocation){100,200,100};
        if (i==1 || i==2) {
            e[i].descriptor.dependency_count=1; e[i].descriptor.dependencies[0]=i;
        }
    }
    e[0].selected=false;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_UNAVAILABLE);
    e[0].selected=true; e[1].required_features=4;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_INVALID);
    e[1].required_features=1; e[1].forbidden_features=1;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_INVALID);
    e[1].forbidden_features=0; e[1].allowed_modes=2;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_UNAVAILABLE);
    e[1].allowed_modes=1; e[1].allocation_declared=false;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_INVALID);
    e[1].allocation_declared=true; e[1].allocation.ram_bytes=101;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_FULL);
    e[1].allocation.ram_bytes=100; e[1].allocation.flash_bytes=201;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_FULL);
    e[1].allocation.flash_bytes=200; e[1].allocation.cpu_permille=101;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_FULL);
    e[1].allocation.cpu_permille=100; e[1].descriptor.resources=1;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_CONFLICT);
    e[1].descriptor.resources=2; e[2].descriptor.dependencies[0]=4;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_UNAVAILABLE);
    e[2].descriptor.dependencies[0]=2; e[0].descriptor.dependency_count=1;
    e[0].descriptor.dependencies[0]=3;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_CONFLICT);
    e[0].descriptor.dependency_count=0; e[3].descriptor.dependency_count=1;
    e[3].descriptor.dependencies[0]=9;
    CHECK(zarc_native_select(&f.rt,&target,e,4,&route,1,&totals)==ZARC_INVALID);
    e[3].descriptor.dependency_count=0;
    CHECK(!f.rt.count && !f.rt.logical.admitted && !f.used && totals.ram_bytes==99);
    struct zarc_native_placement placements[]={{3,1},{1,3},{2,1}};
    CHECK(zarc_native_select_placed(&f.rt,&target,e,4,&route,1,3,3,placements,3,&totals)==ZARC_INVALID);
    CHECK(zarc_native_select_placed(&f.rt,&target,e,4,&route,1,3,4,placements,3,&totals)==ZARC_INVALID);
    CHECK(zarc_native_select_placed(&f.rt,&target,e,4,&route,1,3,1,placements,2,&totals)==ZARC_UNAVAILABLE);
    placements[2].service_id=9;
    CHECK(zarc_native_select_placed(&f.rt,&target,e,4,&route,1,3,1,placements,3,&totals)==ZARC_INVALID);
    placements[2].service_id=4;
    CHECK(zarc_native_select_placed(&f.rt,&target,e,4,&route,1,3,1,placements,3,&totals)==ZARC_INVALID);
    placements[2].service_id=1;
    CHECK(zarc_native_select_placed(&f.rt,&target,e,4,&route,1,3,1,placements,3,&totals)==ZARC_CONFLICT);
    placements[2].service_id=2; placements[2].allowed_controllers=4;
    CHECK(zarc_native_select_placed(&f.rt,&target,e,4,&route,1,3,1,placements,3,&totals)==ZARC_INVALID);
    placements[2].allowed_controllers=2;
    CHECK(zarc_native_select_placed(&f.rt,&target,e,4,&route,1,3,1,placements,3,&totals)==ZARC_DENIED);
    CHECK(!f.rt.count && !f.rt.logical.admitted && !f.used && totals.ram_bytes==99);
    placements[2].allowed_controllers=1;
    e[1].allocation.cpu_permille=101;
    CHECK(zarc_native_select_placed(&f.rt,&target,e,4,&route,1,3,1,placements,3,&totals)==ZARC_FULL);
    CHECK(!f.rt.count && !f.rt.logical.admitted && !f.used && totals.ram_bytes==99);
    e[1].allocation.cpu_permille=100;
    CHECK(zarc_native_select_placed(&f.rt,&target,e,4,&route,1,3,1,placements,3,&totals)==ZARC_OK);
    CHECK(totals.ram_bytes==300 && totals.flash_bytes==600 && totals.cpu_permille==300);
    CHECK(f.rt.count==3 && f.rt.logical.admitted);
    CHECK(zarc_native_start(&f.rt)==ZARC_OK && f.used==3 && f.log[0]==1 && f.log[1]==2 && f.log[2]==3);
    CHECK(!f.s[3].live && zarc_native_access(&f.rt,4,3,42)==ZARC_DENIED);
    CHECK(zarc_native_stop(&f.rt)==ZARC_OK && f.used==6);
    CHECK(f.log[3]==13 && f.log[4]==12 && f.log[5]==11);
    return 0;
}
/* AUD-664: full-capacity composition. Every service and route slot is used so
 * an off-by-one in a capacity check fails here instead of in the field. */
static int capacity_setup(struct fixture *f,const struct zarc_native_route *routes,size_t routes_n)
{
    CHECK(zarc_native_init(&f->rt,ZARC_MAX_SERVICES,0xff,f,clock_ms,resource)==ZARC_OK);
    for (unsigned i=0;i<ZARC_MAX_SERVICES;++i) {
        char producer[8]="svc0";
        f->s[i].f=f; f->s[i].id=i+1;
        producer[3]=(char)('1'+i);
        struct zarc_native_descriptor d={.id=i+1,.abi=ZARC_NATIVE_APP_ABI,.deadline_ms=10,
            .resources=(uint16_t)(1u<<i),.mandatory=true,
            .context=&f->s[i],.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
        strcpy(d.producer,producer);
        CHECK(zarc_native_register(&f->rt,&d)==ZARC_OK);
    }
    for (size_t i=0;i<routes_n;++i)
        CHECK(zarc_native_route_add(&f->rt,routes[i].source,routes[i].destination,routes[i].resource)==ZARC_OK);
    CHECK(zarc_native_route_add(&f->rt,1,4,0)==ZARC_FULL);
    struct zarc_native_descriptor extra={.id=ZARC_MAX_SERVICES+1,.abi=ZARC_NATIVE_APP_ABI,
        .deadline_ms=10,.mandatory=false,.context=&f->s[0],
        .start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    strcpy(extra.producer,"overflow");
    CHECK(zarc_native_register(&f->rt,&extra)==ZARC_FULL);
    CHECK(zarc_native_compose(&f->rt)==ZARC_OK);
    return 0;
}
static int capacity_teardown(void)
{
    struct fixture f={0},g={0};
    struct zarc_native_route routes[ZARC_NATIVE_ROUTES];
    struct zarc_native_selection_entry e[ZARC_MAX_SERVICES]={0};
    const struct zarc_native_selection_target target={
        .known_features=3,.available_features=3,.known_modes=1,.mode=1,
        .budget={4000,4000,800}};
    struct zarc_native_allocation totals={0};
    struct zarc_native_selection_report report={0};
    unsigned n=0;
    for (unsigned i=0;i<ZARC_MAX_SERVICES;++i) {
        routes[n++]=(struct zarc_native_route){i+1,(i+1)%ZARC_MAX_SERVICES+1,(uint8_t)i};
        routes[n++]=(struct zarc_native_route){i+1,(i+2)%ZARC_MAX_SERVICES+1,(uint8_t)i};
    }
    CHECK(n==ZARC_NATIVE_ROUTES);
    CHECK(capacity_setup(&f,routes,n)==0);
    CHECK(f.rt.count==ZARC_MAX_SERVICES && f.rt.route_count==ZARC_NATIVE_ROUTES);
    CHECK(zarc_native_start(&f.rt)==ZARC_OK && f.used==ZARC_MAX_SERVICES);
    unsigned started=0,stopped=0;
    for (unsigned i=0;i<ZARC_MAX_SERVICES;++i) {
        CHECK(f.log[i]>=1 && f.log[i]<=ZARC_MAX_SERVICES);
        started|=1u<<(f.log[i]-1);
    }
    CHECK(started==(1u<<ZARC_MAX_SERVICES)-1u);
    CHECK(zarc_native_stop(&f.rt)==ZARC_OK && f.used==2*ZARC_MAX_SERVICES && f.rt.epoch==2);
    for (unsigned i=ZARC_MAX_SERVICES;i<2*ZARC_MAX_SERVICES;++i) {
        CHECK(f.log[i]>=11 && f.log[i]<=10+ZARC_MAX_SERVICES);
        stopped|=1u<<(f.log[i]-11);
    }
    CHECK(stopped==(1u<<ZARC_MAX_SERVICES)-1u && !f.rt.started && !f.rt.faulted);
    /* The same inventory through the transactional selection path retains the
     * full composition and reports its own stack requirement. */
    CHECK(zarc_native_init(&g.rt,ZARC_MAX_SERVICES,0xff,&g,clock_ms,resource)==ZARC_OK);
    for (unsigned i=0;i<ZARC_MAX_SERVICES;++i) {
        char producer[8]="svc0";
        g.s[i].f=&g; g.s[i].id=i+1;
        producer[3]=(char)('1'+i);
        e[i].descriptor=(struct zarc_native_descriptor){.id=i+1,.abi=ZARC_NATIVE_APP_ABI,
            .deadline_ms=10,.resources=(uint16_t)(1u<<i),.mandatory=true,
            .context=&g.s[i],.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
        strcpy(e[i].descriptor.producer,producer);
        e[i].selected=true; e[i].allocation_declared=true;
        e[i].allowed_modes=1; e[i].allocation=(struct zarc_native_allocation){100,200,100};
    }
    CHECK(zarc_native_select(&g.rt,&target,e,ZARC_MAX_SERVICES,routes,n,&totals)==ZARC_OK);
    CHECK(totals.ram_bytes==800 && totals.flash_bytes==1600 && totals.cpu_permille==800);
    CHECK(g.rt.count==ZARC_MAX_SERVICES && g.rt.route_count==ZARC_NATIVE_ROUTES);
    CHECK(zarc_native_selection_report_of(&g.rt,&report));
    CHECK(report.count==0 && !report.placed && !report.mixed_basis);
    CHECK(report.stack_bytes==sizeof(struct zarc_native_app));
    CHECK(report.totals.ram_bytes==800 && report.totals.flash_bytes==1600 && report.totals.cpu_permille==800);
    struct zarc_native_service_evidence service={0};
    CHECK(zarc_native_service_timing(&g.rt,ZARC_MAX_SERVICES,&service)==ZARC_OK);
    CHECK(zarc_native_start(&g.rt)==ZARC_OK && g.used==ZARC_MAX_SERVICES);
    CHECK(zarc_native_stop(&g.rt)==ZARC_OK && g.used==2*ZARC_MAX_SERVICES && g.rt.epoch==2);
    return 0;
}
int zarc_native_teardown_test(void)
{
    if (shutdown_retry() || startup_rollback() || dispatch_rollback() || selection_admission() || capacity_teardown()) return 1;
    puts("native teardown, selection and capacity: 5 scenarios PASS");
    return 0;
}

#ifndef ZARC_TEARDOWN_INTEGRATED
int main(void) { return zarc_native_teardown_test(); }
#endif
