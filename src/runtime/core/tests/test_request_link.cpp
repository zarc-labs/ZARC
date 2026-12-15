/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/request_link.hpp"
#include "zarc/native_app.h"
#include "test_check.h"
#include <cstring>
using zarc::RequestLink;
using zarc::LinkSession;
struct Fixture {
    zarc_native_app runtime{};
    std::uint32_t now=0, value=0, calls=0, cost=0;
    bool allowed=true, refuse=false, ambiguous=false;
};
static std::uint32_t clock_ms(void* context) noexcept { return static_cast<Fixture*>(context)->now; }
static int broker(void* context,std::uint8_t resource,std::uint32_t value) {
    auto& f=*static_cast<Fixture*>(context);
    if (resource!=0 || f.refuse) return 1;
    f.value=value; return 0;
}
static int lifecycle(void*) { return 0; }
static int observation(void*,const zarc_native_observation*) { return 0; }
static bool authorize(void* context,const zarc_request&) noexcept { return static_cast<Fixture*>(context)->allowed; }
static zarc_result handle(void* context,const zarc_request& request) noexcept {
    auto& f=*static_cast<Fixture*>(context); ++f.calls; f.now+=f.cost;
    auto result=zarc_native_access(&f.runtime,1,0,request.value);
    return f.ambiguous?ZARC_UNKNOWN:result;
}
static void setup(Fixture& f) {
    zarc_native_descriptor d{}; d.id=1; d.abi=1; d.deadline_ms=10; d.resources=1; d.mandatory=true;
    std::strcpy(d.producer,"local"); d.start=d.stop=d.pause=d.resume=lifecycle; d.event=observation;
    ZARC_TEST_CHECK(zarc_native_init(&f.runtime,1,1,&f,clock_ms,broker)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_register(&f.runtime,&d)==ZARC_OK && zarc_native_compose(&f.runtime)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_start(&f.runtime)==ZARC_OK);
}
static RequestLink::Receipt send(RequestLink& link,RequestLink::Peer peer,std::uint64_t epoch,const zarc_request& request) {
    std::uint8_t bytes[ZARC_WIRE_SIZE]; ZARC_TEST_CHECK(zarc_encode(&request,bytes,sizeof bytes)==ZARC_OK);
    return link.request(peer,epoch,bytes,sizeof bytes);
}
int main() {
    Fixture f,g; setup(f); setup(g);
    RequestLink link({1,2,2,5,20},{1,0,4},&f,clock_ms,authorize,handle);
    RequestLink independent({1,1,1,5,100},{1,0,0},&g,clock_ms,authorize,handle);
    RequestLink::Peer peer{1,11}, other{2,11};
    ZARC_TEST_CHECK(link.connect(peer,{2,0,0},7)==ZARC_INCOMPATIBLE);
    ZARC_TEST_CHECK(link.connect(peer,{1,2,3},7)==ZARC_OK && link.minor()==3);
    auto epoch=link.epoch(); ZARC_TEST_CHECK(independent.connect(other,{1,0,0},8)==ZARC_OK);
    zarc_request r{1,1,42,0,7,1,100,11};
    ZARC_TEST_CHECK(send(link,other,epoch,r).admission==ZARC_DENIED && f.calls==0);
    r.principal=12; ZARC_TEST_CHECK(send(link,peer,epoch,r).admission==ZARC_DENIED && f.calls==0); r.principal=11;
    f.allowed=false; ZARC_TEST_CHECK(send(link,peer,epoch,r).admission==ZARC_DENIED && f.calls==0); f.allowed=true;
    std::uint8_t short_wire[1]={1}; ZARC_TEST_CHECK(link.request(peer,epoch,short_wire,sizeof short_wire).admission==ZARC_INVALID);
    auto receipt=send(link,peer,epoch,r);
    ZARC_TEST_CHECK(receipt.admission==ZARC_OK && !receipt.repeat && receipt.completion_known && receipt.completion==zarc::RequestLink::Completion::known && receipt.handler_result==ZARC_OK && f.value==42 && f.calls==1);
    receipt=send(link,peer,epoch,r); ZARC_TEST_CHECK(receipt.admission==ZARC_OK && receipt.repeat && receipt.handler_result==ZARC_OK && f.calls==1);
    r.value=23; ZARC_TEST_CHECK(send(link,peer,epoch,r).admission==ZARC_CONFLICT && f.calls==1);
    r.id=2; f.refuse=true; receipt=send(link,peer,epoch,r);
    ZARC_TEST_CHECK(receipt.admission==ZARC_OK && receipt.completion_known && receipt.handler_result==ZARC_UNAVAILABLE && f.value==42 && f.calls==2);
    f.refuse=false; receipt=send(link,peer,epoch,r);
    ZARC_TEST_CHECK(receipt.repeat && receipt.handler_result==ZARC_UNAVAILABLE && f.calls==2);
    r.id=3; receipt=send(link,peer,epoch,r); ZARC_TEST_CHECK(receipt.completion_known && f.calls==3 && f.value==23);
    r.id=1; r.value=42; ZARC_TEST_CHECK(send(link,peer,epoch,r).admission==ZARC_UNKNOWN && f.calls==3);
    r.id=4; f.cost=5; receipt=send(link,peer,epoch,r);
    ZARC_TEST_CHECK(receipt.admission==ZARC_OK && !receipt.completion_known && receipt.handler_result==ZARC_UNKNOWN && f.calls==4);
    f.cost=0; ZARC_TEST_CHECK(send(link,peer,epoch,r).admission==ZARC_UNKNOWN && f.calls==4);
    r.id=5; r.valid_until_ms=4; ZARC_TEST_CHECK(send(link,peer,epoch,r).admission==ZARC_EXPIRED && f.calls==4);
    r.valid_until_ms=6; f.cost=2; receipt=send(link,peer,epoch,r);
    ZARC_TEST_CHECK(receipt.admission==ZARC_OK && !receipt.completion_known && f.calls==5);
    f.cost=0; r.id=6; r.valid_until_ms=100; f.ambiguous=true;
    receipt=send(link,peer,epoch,r); ZARC_TEST_CHECK(receipt.admission==ZARC_OK && !receipt.completion_known && f.calls==6); f.ambiguous=false;
    // Independently bound observation stream: conflicting equal generation
    // must not be revalidated by an alternate same-generation snapshot.
    LinkSession::Event observed{99,99};
    ZARC_TEST_CHECK(link.begin_snapshot(peer,epoch)==ZARC_OK && link.snapshot(peer,epoch,{5,50})==ZARC_OK);
    ZARC_TEST_CHECK(link.observe(observed) && observed.value==50);
    ZARC_TEST_CHECK(link.event(peer,epoch,{5,51})==ZARC_CONFLICT && !link.observe(observed));
    ZARC_TEST_CHECK(link.begin_snapshot(peer,epoch)==ZARC_OK && link.snapshot(peer,epoch,{5,50})==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(link.snapshot(peer,epoch,{6,60})==ZARC_OK);
    ZARC_TEST_CHECK(link.begin_snapshot(peer,epoch)==ZARC_OK && link.event(peer,epoch,{7,70})==ZARC_OK);
    ZARC_TEST_CHECK(link.snapshot(peer,epoch,{7,71})==ZARC_CONFLICT && !link.observe(observed));
    ZARC_TEST_CHECK(link.begin_snapshot(peer,epoch)==ZARC_OK && link.snapshot(peer,epoch,{8,80})==ZARC_OK);
    f.now=9; ZARC_TEST_CHECK(link.heartbeat(peer,epoch)==ZARC_OK);
    f.now=28; ZARC_TEST_CHECK(link.tick()==ZARC_OK); f.now=29;
    ZARC_TEST_CHECK(link.tick()==ZARC_UNAVAILABLE && !link.observe(observed));
    ZARC_TEST_CHECK(send(link,peer,epoch,r).admission!=ZARC_OK && f.calls==6);
    r.session=8; r.id=1; auto independent_result=send(independent,other,independent.epoch(),r);
    ZARC_TEST_CHECK(independent_result.completion_known && g.calls==1);
    ZARC_TEST_CHECK(link.connect(peer,{1,0,4},7)==ZARC_INVALID);
    ZARC_TEST_CHECK(link.connect(peer,{1,0,4},9)==ZARC_OK && link.epoch()!=epoch);
    ZARC_TEST_CHECK(send(link,peer,epoch,r).admission==ZARC_DENIED);
    r.session=9; ZARC_TEST_CHECK(send(link,peer,link.epoch(),r).completion_known && f.calls==7);
    ZARC_TEST_CHECK(link.disconnect(peer,link.epoch())==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_stop(&f.runtime)==ZARC_OK && zarc_native_stop(&g.runtime)==ZARC_OK);
}
