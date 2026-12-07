/* SPDX-License-Identifier: MIT */
#include "zarc/link_session.hpp"
#include <cassert>
using S=zarc::LinkSession;
using R=S::Status;
static void epoch_and_snapshot_refusals() {
    S s({2,2,2,4,10},{1,0,1});
    assert(s.connect({1,0,1},0)==R::ok);
    const auto old=s.epoch(); s.close();
    assert(s.connect({1,0,1},1)==R::ok);
    const auto e=s.epoch();
    assert(s.submit(e,1)==R::ok);
    // A previous epoch's heartbeat is not a clock update for the new link.
    assert(s.heartbeat(old,100)==R::unavailable && s.available());
    assert(s.complete(e,{1,7})==R::ok);
    S::Event v{99,99};
    assert(s.begin_snapshot(e)==R::ok && s.event(e,{2,8})==R::ok);
    // Snapshot and buffered event with the same generation must agree.
    assert(s.snapshot(e,{2,9})==R::conflict && !s.observe(v) && v.value==99);
    assert(s.begin_snapshot(e)==R::ok && s.snapshot(e,{1,8})==R::unknown);
    assert(s.snapshot(e,{2,8})==R::ok && s.observe(v) && v.value==8);
    assert(s.heartbeat(e,11)==R::unavailable && !s.available() && !s.observe(v));
}
static void retention_metrics_and_cancel() {
    S s({2,1,1,3,10},{1,0,1});
    assert(s.connect({1,0,1},0)==R::ok);
    auto e=s.epoch(); S::Outcome out{99,99};
    assert(s.submit(e,1)==R::ok && s.submit(e,2)==R::ok && s.submit(e,3)==R::busy);
    assert(s.cancel(e,1)==R::ok && s.cancel(e,1)==R::unknown);
    assert(s.complete(e,{1,123})==R::unknown && s.outcome(e,1,out)==R::unknown && out.id==99);
    assert(s.submit(e,3)==R::ok && s.complete(e,{2,22})==R::ok);
    assert(s.complete(e,{3,33})==R::ok && s.outcome(e,2,out)==R::unknown);
    assert(s.submit(e,4)==R::ok && s.tick(3)==R::ok && s.complete(e,{4,44})==R::unknown);
    assert(s.begin_snapshot(e)==R::ok && s.event(e,{1,11})==R::ok && s.event(e,{2,22})==R::busy);
    assert(s.submit(e,5)==R::ok);
    auto m=s.metrics();
    assert(m.pending==1 && m.retained==1 && m.buffered==0 && m.pending_high_water==2 && m.buffered_high_water==1);
    assert(m.cancelled==1 && m.expired==1 && m.evicted==1 && m.observation_losses==1 && m.pending_full==1 && m.buffered_full==1);
    s.close(); m=s.metrics(); assert(!m.pending && !m.retained && m.abandoned==1);
    assert(s.connect({1,0,1},4)==R::ok && s.epoch()!=e);
    m=s.metrics(); assert(!m.abandoned && !m.cancelled && !m.pending_high_water);
    assert(s.submit(s.epoch(),1)==R::ok && s.tick(3)==R::invalid && !s.available());
    assert(s.metrics().abandoned==1);
}
int main() {
    epoch_and_snapshot_refusals();
    retention_metrics_and_cancel();
    S s({2,1,2,3,10},{1,1,4});
    assert(s.configured());
    assert(s.connect({2,0,9},0)==R::invalid);
    assert(s.connect({1,5,9},0)==R::invalid);
    assert(s.connect({1,2,3},0)==R::ok && s.minor()==3);
    const auto e=s.epoch(); S::Event v{99,99}; S::Outcome o{99,99};
    S independent({1,1,1,30,30},{1,0,1});
    assert(independent.connect({1,0,1},0)==R::ok);
    assert(independent.begin_snapshot(independent.epoch())==R::ok);
    assert(independent.snapshot(independent.epoch(),{7,77})==R::ok);
    assert(!s.observe(v) && v.generation==99);
    assert(s.begin_snapshot(e)==R::ok);
    assert(s.event(e,{11,101})==R::ok && s.event(e,{12,102})==R::ok);
    assert(!s.observe(v));
    assert(s.snapshot(e,{10,100})==R::ok && s.observe(v) && v.generation==12 && v.value==102);
    assert(s.event(e,{14,0})==R::unknown && !s.observe(v));
    assert(s.begin_snapshot(e)==R::ok && s.event(e,{20,1})==R::ok);
    assert(s.snapshot(e,{18,0})==R::unknown && !s.observe(v));
    assert(s.begin_snapshot(e)==R::ok && s.event(e,{20,1})==R::ok && s.event(e,{21,2})==R::ok);
    assert(s.event(e,{22,3})==R::busy && !s.observe(v));
    assert(s.submit(e,1)==R::ok && s.submit(e,2)==R::ok && s.submit(e,3)==R::busy);
    assert(s.complete(e,{1,11})==R::ok && s.outcome(e,1,o)==R::ok && o.value==11);
    assert(s.submit(e,1)==R::conflict && s.submit(e,3)==R::ok);
    assert(s.complete(e,{2,22})==R::ok && s.outcome(e,1,o)==R::unknown && o.value==11);
    assert(s.tick(3)==R::ok && s.complete(e,{3,33})==R::unknown);
    assert(s.begin_snapshot(e)==R::ok && s.snapshot(e,{21,1})==R::unknown && !s.observe(v) && s.snapshot(e,{22,1})==R::ok);
    assert(s.heartbeat(e,9)==R::ok && s.tick(18)==R::ok && s.observe(v));
    assert(s.tick(19)==R::ok && !s.available() && !s.observe(v));
    assert(s.outcome(e,2,o)==R::unavailable && s.submit(e,4)==R::unavailable);
    assert(independent.tick(19)==R::ok && independent.observe(v) && v.value==77);
    assert(s.connect({1,0,4},20)==R::ok && s.epoch()!=e);
    assert(s.event(e,{2,2})==R::unavailable && !s.observe(v));
    assert(s.begin_snapshot(s.epoch())==R::ok && s.snapshot(s.epoch(),{5,5})==R::ok && s.observe(v));
    assert(s.tick(19)==R::invalid); s.close(); assert(!s.observe(v));
    S bad({0,1,1,1,1},{1,0,0}); assert(!bad.configured());
    for (unsigned i=0;i<100000;++i) {
        assert(s.connect({1,0,4},20+i)==R::ok);
        assert(s.submit(s.epoch(),1)==R::ok && s.complete(s.epoch(),{1,i})==R::ok);
        assert(s.outcome(s.epoch(),1,o)==R::ok && o.value==i); s.close();
    }
}
