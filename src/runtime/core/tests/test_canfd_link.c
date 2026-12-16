/* SPDX-License-Identifier: Apache-2.0 */
#include "receiver_link.h"
#include "test_check.h"
static uint32_t now=1000;
static uint32_t clock_ms(void) { return now; }
int main(void) {
    const enum zarc_result expected[]={ZARC_OK,ZARC_OK,ZARC_CONFLICT,ZARC_INCOMPATIBLE,
        ZARC_EXPIRED,ZARC_DENIED,ZARC_INVALID,ZARC_OK};
    ZARC_TEST_CHECK(zarc_fixture_link_begin(clock_ms)==ZARC_OK);
    for (unsigned i=0;i<8;++i) {
        struct zarc_request r={1,1,50,0,7,1,10000,11};
        if(i==2) r.value=25;
        if(i>=4) r.id=2;
        if(i==4) r.valid_until_ms=0;
        if(i==5) r.principal=13;
        if(i==7) r.value=25;
        uint8_t wire[ZARC_WIRE_SIZE]; ZARC_TEST_CHECK(zarc_encode(&r,wire,sizeof wire)==ZARC_OK);
        if(i==3) wire[0]=2;
        bool repeat=false,known=false; enum zarc_result outcome=ZARC_UNKNOWN;
        ZARC_TEST_CHECK(zarc_fixture_link_request(wire,i==6?sizeof wire-1:sizeof wire,&repeat,&known,&outcome)==expected[i]);
        ZARC_TEST_CHECK(repeat==(i==1)); ZARC_TEST_CHECK(known==(i==0 || i==1 || i==7));
        ZARC_TEST_CHECK(outcome==(known?ZARC_OK:ZARC_UNKNOWN)); ++now;
    }
    ZARC_TEST_CHECK(zarc_fixture_link_handled()==2 && zarc_fixture_link_value()==25);
    const uint64_t old_epoch=zarc_fixture_link_epoch();
    uint64_t generation=99; uint32_t observed=99;
    ZARC_TEST_CHECK(zarc_fixture_link_begin_snapshot(old_epoch)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_fixture_link_snapshot(old_epoch,1,25)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_fixture_link_observe(&generation,&observed) && generation==1 && observed==25);
    zarc_fixture_link_end();
    ZARC_TEST_CHECK(!zarc_fixture_link_observe(&generation,&observed));
    struct zarc_request r={1,1,20,0,7,3,10000,11};
    uint8_t wire[ZARC_WIRE_SIZE]; ZARC_TEST_CHECK(zarc_encode(&r,wire,sizeof wire)==ZARC_OK);
    bool repeat,known; enum zarc_result outcome;
    ZARC_TEST_CHECK(zarc_fixture_link_request(wire,sizeof wire,&repeat,&known,&outcome)!=ZARC_OK);
    ZARC_TEST_CHECK(zarc_fixture_link_handled()==2);
    ZARC_TEST_CHECK(zarc_fixture_link_begin(clock_ms)!=ZARC_OK); /* retired session */
    ZARC_TEST_CHECK(zarc_fixture_link_begin_session(clock_ms,8,2,0,0)==ZARC_INCOMPATIBLE);
    ZARC_TEST_CHECK(zarc_fixture_link_begin_session(clock_ms,8,1,0,0)==ZARC_OK);
    const uint64_t live=zarc_fixture_link_epoch();
    ZARC_TEST_CHECK(live!=old_epoch);
    ZARC_TEST_CHECK(zarc_fixture_link_request(wire,sizeof wire,&repeat,&known,&outcome)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_fixture_link_handled()==2 && zarc_fixture_link_value()==25);
    ZARC_TEST_CHECK(zarc_fixture_link_snapshot(old_epoch,2,30)==ZARC_DENIED);
    ZARC_TEST_CHECK(!zarc_fixture_link_observe(&generation,&observed));
    ZARC_TEST_CHECK(zarc_fixture_link_begin_snapshot(live)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_fixture_link_event(live,3,31)==ZARC_OK);
    ZARC_TEST_CHECK(!zarc_fixture_link_observe(&generation,&observed));
    ZARC_TEST_CHECK(zarc_fixture_link_snapshot(live,2,30)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_fixture_link_observe(&generation,&observed) && generation==3 && observed==31);
    ZARC_TEST_CHECK(zarc_fixture_link_event(live,5,50)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(!zarc_fixture_link_observe(&generation,&observed));
    ZARC_TEST_CHECK(zarc_fixture_link_begin_snapshot(live)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_fixture_link_snapshot(live,4,40)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(zarc_fixture_link_snapshot(live,5,50)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_fixture_link_observe(&generation,&observed) && generation==5 && observed==50);
    now+=15000;
    ZARC_TEST_CHECK(zarc_fixture_link_poll()==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(!zarc_fixture_link_observe(&generation,&observed));
    ZARC_TEST_CHECK(zarc_fixture_link_begin_session(clock_ms,9,1,0,0)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_fixture_link_heartbeat(live)==ZARC_DENIED);
    ZARC_TEST_CHECK(!zarc_fixture_link_observe(&generation,&observed));
    ZARC_TEST_CHECK(zarc_fixture_link_handled()==2 && zarc_fixture_link_value()==25);
    zarc_fixture_link_end();
    return 0;
}
