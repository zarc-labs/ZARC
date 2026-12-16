/* SPDX-License-Identifier: Apache-2.0 */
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
    struct service s[4];
    unsigned log[32], used;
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
    if (id>=4 || !f->s[id].live || value!=42) return 1;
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
    struct zarc_native_selection_report report={0};
    report.count=99;
    report.route_count=99;
    CHECK(zarc_native_select_placed_report(&f.rt,&target,e,4,&route,1,3,1,placements,2,&report)==ZARC_UNAVAILABLE);
    CHECK(report.count==99 && report.route_count==99 && !f.rt.count);
    CHECK(zarc_native_select_placed_report(&f.rt,&target,e,4,&route,1,3,1,placements,3,&report)==ZARC_OK);
    CHECK(report.totals.ram_bytes==300 && report.totals.flash_bytes==600 && report.totals.cpu_permille==300);
    CHECK(report.candidate_bytes==sizeof f.rt && report.route_count==1);
    CHECK(report.routes[0].source==route.source && report.routes[0].destination==route.destination &&
          report.routes[0].resource==route.resource);
    CHECK(report.target.available_features==1 && report.target.budget.ram_bytes==300 &&
          report.controller==1 && report.known_controllers==3 && report.count==4);
    CHECK(report.entries[0].service_id==1 && report.entries[0].allowed_controllers==3 &&
          report.entries[0].selected && !report.entries[3].selected && !report.entries[3].allowed_controllers);
    CHECK(report.entries[0].abi==e[0].descriptor.abi &&
          report.entries[0].deadline_ms==e[0].descriptor.deadline_ms &&
          report.entries[0].resources==e[0].descriptor.resources &&
          report.entries[0].mandatory==e[0].descriptor.mandatory);
    CHECK(report.entries[1].dependency_count==1 && report.entries[1].dependencies[0]==1);
    CHECK(f.rt.count==3 && f.rt.logical.admitted);
    CHECK(zarc_native_start(&f.rt)==ZARC_OK && f.used==3 && f.log[0]==1 && f.log[1]==2 && f.log[2]==3);
    CHECK(!f.s[3].live && zarc_native_access(&f.rt,4,3,42)==ZARC_DENIED);
    CHECK(zarc_native_stop(&f.rt)==ZARC_OK && f.used==6);
    CHECK(f.log[3]==13 && f.log[4]==12 && f.log[5]==11);
    return 0;
}
static int maximum_composition(void)
{
    struct zarc_native_app rt={0};
    struct fixture f={0};
    struct service services[ZARC_MAX_SERVICES]={0};
    CHECK(zarc_native_init(&rt,ZARC_MAX_SERVICES,UINT16_MAX,&f,clock_ms,resource)==ZARC_OK);
    for (unsigned i=0;i<ZARC_MAX_SERVICES;++i) {
        services[i].f=&f;
        services[i].id=i+1;
        struct zarc_native_descriptor d={.id=i+1,.abi=ZARC_NATIVE_APP_ABI,
            .deadline_ms=10,.resources=(uint16_t)(1u<<i),.mandatory=true,
            .context=&services[i],.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
        (void)snprintf(d.producer,sizeof d.producer,"service%u",i+1);
        CHECK(zarc_native_register(&rt,&d)==ZARC_OK);
    }
    struct zarc_native_descriptor extra=rt.app[0];
    extra.id=ZARC_MAX_SERVICES+1;
    extra.resources=0;
    strcpy(extra.producer,"extra");
    CHECK(zarc_native_register(&rt,&extra)==ZARC_FULL);
    CHECK(zarc_native_compose(&rt)==ZARC_OK && rt.count==ZARC_MAX_SERVICES);
    CHECK(zarc_native_start(&rt)==ZARC_OK && zarc_native_ready(&rt));
    CHECK(zarc_native_stop(&rt)==ZARC_OK && !rt.started && rt.logical.admitted);
    CHECK(f.used==2*ZARC_MAX_SERVICES);
    for (unsigned i=0;i<ZARC_MAX_SERVICES;++i) CHECK(!services[i].live);
    return 0;
}
int zarc_native_teardown_test(void)
{
    if (shutdown_retry() || startup_rollback() || dispatch_rollback() ||
        selection_admission() || maximum_composition()) return 1;
    puts("native teardown and selection: 5 scenarios PASS");
    return 0;
}

#ifndef ZARC_TEARDOWN_INTEGRATED
int main(void) { return zarc_native_teardown_test(); }
#endif
