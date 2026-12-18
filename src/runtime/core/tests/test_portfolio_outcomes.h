/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_TEST_PORTFOLIO_OUTCOMES_H
#define ZARC_TEST_PORTFOLIO_OUTCOMES_H
#include "zarc/portfolio_evidence.h"
#include "zarc/portfolio_lifecycle.h"

/* CHECK is supplied by the existing portable C regression runner. */
static int portfolio_pilot_test(void)
{
    struct zarc_pilot candidate={0},baseline={0};
    struct zarc_pilot_plan p={1,2,3,4,5,6,7,8,9,10};
    CHECK(zarc_pilot_bind(&candidate,&p,false)==ZARC_DENIED);
    CHECK(zarc_pilot_bind(&candidate,&p,true)==ZARC_OK);
    CHECK(zarc_pilot_first_build(&candidate)==ZARC_PORT_OPEN);
    CHECK(zarc_pilot_begin(&candidate,ZARC_PILOT_BUILD,100)==ZARC_OK);
    CHECK(zarc_pilot_attempt(&candidate,200,100,2,false,false)==ZARC_OK);
    CHECK(zarc_pilot_begin(&candidate,ZARC_PILOT_PORT,200)==ZARC_CONFLICT);
    CHECK(zarc_pilot_attempt(&candidate,199,0,0,true,true)==ZARC_INVALID);
    CHECK(zarc_pilot_attempt(&candidate,1800100,500,3,true,true)==ZARC_OK);
    CHECK(candidate.tasks[ZARC_PILOT_BUILD].failures==1 &&
          candidate.tasks[ZARC_PILOT_BUILD].manual_steps==5);
    CHECK(zarc_pilot_first_build(&candidate)==ZARC_PORT_MET);
    CHECK(zarc_pilot_begin(&candidate,ZARC_PILOT_PORT,1800100)==ZARC_OK);
    CHECK(zarc_pilot_attempt(&candidate,1800200,100,1,true,true)==ZARC_OK);
    CHECK(!zarc_pilot_compare_port(&candidate,&baseline,true).comparable);
    p.pilot=11; p.participant=12; p.configuration=13;
    CHECK(zarc_pilot_bind(&baseline,&p,true)==ZARC_OK);
    CHECK(zarc_pilot_begin(&baseline,ZARC_PILOT_PORT,0)==ZARC_OK);
    CHECK(zarc_pilot_attempt(&baseline,200,200,2,true,true)==ZARC_OK);
    CHECK(zarc_pilot_compare_port(&candidate,&baseline,false).verdict==ZARC_PORT_OPEN);
    struct zarc_pilot_comparison c=zarc_pilot_compare_port(&candidate,&baseline,true);
    CHECK(c.comparable && c.verdict==ZARC_PORT_MET &&
          c.candidate_person_ms==100 && c.baseline_person_ms==200);
    CHECK(zarc_pilot_begin(&baseline,ZARC_PILOT_BUILD,200)==ZARC_OK);
    CHECK(zarc_pilot_attempt(&baseline,1800201,200,1,true,true)==ZARC_OK);
    CHECK(zarc_pilot_first_build(&baseline)==ZARC_PORT_MISSED);
    CHECK(zarc_pilot_begin(&candidate,ZARC_PILOT_DIAGNOSIS,1800200)==ZARC_OK);
    CHECK(zarc_pilot_attempt(&candidate,1800201,UINT64_MAX,0,false,false)==ZARC_OK);
    CHECK(zarc_pilot_attempt(&candidate,1800202,1,1,true,true)==ZARC_FULL);
    CHECK(candidate.tasks[ZARC_PILOT_DIAGNOSIS].attempts==1);
    return 0;
}
static int portfolio_ownership_test(void)
{
    struct zarc_ownership_review r={.capability=1,.need=2,.profile=3,
        .configuration=4,.owner=5,.reviewer=6,.exit_path=7,.benefit_metric=8,
        .legal_technical_review=9,.benefit_evidence=10,.independent_review=11};
    CHECK(zarc_ownership_justified(&r,true)==ZARC_PORT_OPEN);
    for (unsigned i=0;i<ZARC_ALT_COUNT;++i) {
        r.alternatives[i].evidence=12+i;
        r.alternatives[i].result=ZARC_ALT_GAP;
    }
    CHECK(zarc_ownership_justified(&r,false)==ZARC_PORT_OPEN);
    CHECK(zarc_ownership_justified(&r,true)==ZARC_PORT_MET);
    r.alternatives[ZARC_ALT_UPSTREAM].result=ZARC_ALT_ADEQUATE;
    CHECK(zarc_ownership_justified(&r,true)==ZARC_PORT_MISSED);
    return 0;
}
static int portfolio_modes_test(void)
{
    struct zarc_mode_plan p={.target=1,.configuration=2,.function=3,.mode=4,
        .required=(1u<<ZARC_MODE_CASE_NORMAL)|(1u<<ZARC_MODE_CASE_HOST_LOSS),.allocation_evidence=5};
    p.budget[ZARC_MODE_CASE_NORMAL]=(struct zarc_mode_budget){10,20,30,false};
    p.budget[ZARC_MODE_CASE_HOST_LOSS]=(struct zarc_mode_budget){10,20,30,true};
    struct zarc_mode_campaign c={0};
    CHECK(zarc_mode_bind(&c,&p,false)==ZARC_DENIED);
    CHECK(zarc_mode_bind(&c,&p,true)==ZARC_OK);
    struct zarc_mode_sample s={.target=1,.configuration=2,.function=3,.mode=4,
        .scenario=ZARC_MODE_CASE_NORMAL,.latency_us=10,.ram_bytes=20,.energy_uj=30,
        .evidence=6,.physical=true,.measurements_valid=true,.function_ok=true,.autonomous=true};
    CHECK(zarc_mode_observe(&c,&s)==ZARC_OK && zarc_mode_result(&c)==ZARC_PORT_OPEN);
    CHECK(zarc_mode_observe(&c,&s)==ZARC_CONFLICT);
    s.scenario=ZARC_MODE_CASE_HOST_LOSS; s.physical=false; s.evidence=7;
    CHECK(zarc_mode_observe(&c,&s)==ZARC_OK && zarc_mode_result(&c)==ZARC_PORT_OPEN);
    memset(&c,0,sizeof c);
    CHECK(zarc_mode_bind(&c,&p,true)==ZARC_OK);
    s.physical=true;
    CHECK(zarc_mode_observe(&c,&s)==ZARC_OK);
    s.scenario=ZARC_MODE_CASE_NORMAL;
    CHECK(zarc_mode_observe(&c,&s)==ZARC_OK && zarc_mode_result(&c)==ZARC_PORT_MET);
    memset(&c,0,sizeof c);
    CHECK(zarc_mode_bind(&c,&p,true)==ZARC_OK);
    s.scenario=ZARC_MODE_CASE_HOST_LOSS; s.autonomous=false;
    CHECK(zarc_mode_observe(&c,&s)==ZARC_OK && zarc_mode_result(&c)==ZARC_PORT_MISSED);
    return 0;
}
static int portfolio_lifecycle_test(void)
{
    /* Large bounded audit ledger remains in static fixture storage. */
    static struct zarc_port_ledger l;
    memset(&l,0,sizeof l);
    struct zarc_port_identity a={.target=1,.part=2,.serial=3,.software={4},.configuration={5}};
    struct zarc_port_identity b=a; b.software[0]=6;
    struct zarc_port_event e={.action=ZARC_PORT_PROVISION,.actor=7,.access_scope=8,
        .passed_tests=1,.time_ms=1,.evidence=9,.decision=10,.revision=1,.after=a,
        .authorized=true,.compatible=true,.coordinator_online=true,.healthy=true};
    CHECK(zarc_port_provision(&l,&e,11,3,100)==ZARC_UNAVAILABLE && !l.count);
    e.passed_tests=3;
    CHECK(zarc_port_provision(&l,&e,11,3,100)==ZARC_OK && l.count==1);
    CHECK(zarc_port_provision(&l,&e,11,3,100)==ZARC_CONFLICT);
    e.action=ZARC_PORT_STAGE; e.before=a; e.after=b; e.revision=2; e.time_ms=2;
    e.coordinator_online=false;
    CHECK(zarc_port_record(&l,&e)==ZARC_DENIED && l.units[0].phase==ZARC_PORT_UNIT_READY);
    e.offline_approved=true; e.compatible=false;
    CHECK(zarc_port_record(&l,&e)==ZARC_DENIED);
    e.compatible=true;
    CHECK(zarc_port_record(&l,&e)==ZARC_OK && l.units[0].phase==ZARC_PORT_UNIT_STAGED);
    e.action=ZARC_PORT_ACTIVATION; e.time_ms=3;
    CHECK(zarc_port_record(&l,&e)==ZARC_OK && l.units[0].phase==ZARC_PORT_UNIT_HEALTH_PENDING);
    e.action=ZARC_PORT_INTERRUPT; e.time_ms=4;
    CHECK(zarc_port_record(&l,&e)==ZARC_OK && l.units[0].phase==ZARC_PORT_UNIT_RECOVERY_REQUIRED);
    e.action=ZARC_PORT_RECOVER; e.after=a; e.revision=1; e.time_ms=5;
    CHECK(zarc_port_record(&l,&e)==ZARC_OK && l.units[0].phase==ZARC_PORT_UNIT_READY);
    e.action=ZARC_PORT_STAGE; e.after=b; e.revision=3; e.time_ms=6;
    CHECK(zarc_port_record(&l,&e)==ZARC_OK);
    e.action=ZARC_PORT_ACTIVATION;
    CHECK(zarc_port_record(&l,&e)==ZARC_OK);
    e.action=ZARC_PORT_HEALTH; e.passed_tests=1;
    CHECK(zarc_port_record(&l,&e)==ZARC_UNAVAILABLE && l.units[0].phase==ZARC_PORT_UNIT_RECOVERY_REQUIRED);
    e.action=ZARC_PORT_RECOVER; e.after=a; e.revision=1; e.passed_tests=3;
    CHECK(zarc_port_record(&l,&e)==ZARC_OK);
    e.action=ZARC_PORT_SERVICE; e.time_ms=7;
    CHECK(zarc_port_record(&l,&e)==ZARC_OK);
    e.action=ZARC_PORT_REPLACE; e.after=a; e.after.serial=12; e.revision=1; e.time_ms=8;
    e.access_scope=99;
    CHECK(zarc_port_record(&l,&e)==ZARC_DENIED && l.count==1);
    e.access_scope=8;
    CHECK(zarc_port_record(&l,&e)==ZARC_OK && l.count==2 &&
          l.units[0].phase==ZARC_PORT_UNIT_REPLACED);
    e.before=e.after; e.action=ZARC_PORT_END_SUPPORT; e.time_ms=100;
    CHECK(zarc_port_record(&l,&e)==ZARC_OK && l.units[1].phase==ZARC_PORT_UNIT_END_SUPPORT);
    CHECK(l.results[0]==ZARC_UNAVAILABLE && l.results[1]==ZARC_OK &&
          l.results[2]==ZARC_CONFLICT);
    return 0;
}
static int portfolio_outcomes_test(void)
{
    CHECK(portfolio_pilot_test()==0);
    CHECK(portfolio_ownership_test()==0);
    CHECK(portfolio_modes_test()==0);
    CHECK(portfolio_lifecycle_test()==0);
    return 0;
}
#endif
