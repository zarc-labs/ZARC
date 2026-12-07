/* SPDX-License-Identifier: MIT */
#include "receiver_link.h"
#include <assert.h>
static uint32_t now=1000;
static uint32_t clock_ms(void) { return now; }
int main(void) {
    const enum zarc_result expected[]={ZARC_OK,ZARC_OK,ZARC_CONFLICT,ZARC_INCOMPATIBLE,
        ZARC_EXPIRED,ZARC_DENIED,ZARC_INVALID,ZARC_OK};
    assert(zarc_fixture_link_begin(clock_ms)==ZARC_OK);
    for (unsigned i=0;i<8;++i) {
        struct zarc_request r={1,1,50,0,7,1,10000,11};
        if(i==2) r.value=25;
        if(i>=4) r.id=2;
        if(i==4) r.valid_until_ms=0;
        if(i==5) r.principal=13;
        if(i==7) r.value=25;
        uint8_t wire[ZARC_WIRE_SIZE]; assert(zarc_encode(&r,wire,sizeof wire)==ZARC_OK);
        if(i==3) wire[0]=2;
        bool repeat=false,known=false; enum zarc_result outcome=ZARC_UNKNOWN;
        assert(zarc_fixture_link_request(wire,i==6?sizeof wire-1:sizeof wire,&repeat,&known,&outcome)==expected[i]);
        assert(repeat==(i==1)); assert(known==(i==0 || i==1 || i==7));
        assert(outcome==(known?ZARC_OK:ZARC_UNKNOWN)); ++now;
    }
    assert(zarc_fixture_link_handled()==2 && zarc_fixture_link_value()==25);
    zarc_fixture_link_end();
    struct zarc_request r={1,1,20,0,7,3,10000,11};
    uint8_t wire[ZARC_WIRE_SIZE]; assert(zarc_encode(&r,wire,sizeof wire)==ZARC_OK);
    bool repeat,known; enum zarc_result outcome;
    assert(zarc_fixture_link_request(wire,sizeof wire,&repeat,&known,&outcome)!=ZARC_OK);
    assert(zarc_fixture_link_handled()==2);
    return 0;
}
