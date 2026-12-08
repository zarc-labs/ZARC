/* SPDX-License-Identifier: MIT */
#include "zarc/link_session.hpp"
#include <cassert>
using S=zarc::LinkSession;
using R=S::Status;
static void test_timed_link() {
    S s({2,1,2,5,10},{1,0,2});
    S::Outcome result{99,99}; S::Event event{99,99};
    assert(s.connect({1,0,2},100)==R::ok);
    auto e=s.epoch();
    assert(s.begin_snapshot_at(e,100)==R::ok);
    assert(s.event_at(e,101,{2,20})==R::ok && s.event_at(e,101,{3,30})==R::ok);
    assert(s.event_at(e,101,{4,40})==R::busy);
    assert(s.observe_at(e,101,event)==R::unknown && event.value==99);
    assert(s.begin_snapshot_at(e,102)==R::ok && s.snapshot_at(e,102,{3,30})==R::unknown);
    assert(s.snapshot_at(e,102,{4,40})==R::ok && s.observe_at(e,102,event)==R::ok && event.value==40);
    assert(s.submit_until(e,1,102,102)==R::invalid);
    assert(s.submit_until(e,1,102,104)==R::ok && s.submit_until(e,2,102,200)==R::ok);
    assert(s.submit_until(e,3,102,105)==R::busy);
    assert(s.cancel_at(e,2,103)==R::ok && s.complete_at(e,103,{2,20})==R::unknown);
    assert(s.complete_at(e,104,{1,10})==R::unknown); // explicit deadline, not caller's late outcome
    assert(s.submit_until(e,3,104,200)==R::ok && s.complete_at(e,105,{3,30})==R::ok);
    assert(s.submit_until(e,4,105,200)==R::ok && s.complete_at(e,106,{4,40})==R::ok);
    assert(s.outcome_at(e,106,3,result)==R::unknown && result.value==99);
    assert(s.outcome_at(e,106,4,result)==R::ok && result.value==40);
    assert(s.submit_until(e,5,106,200)==R::ok);
    auto m=s.metrics();
    assert(m.pending==1 && m.retained==1 && !m.buffered && m.pending_high_water==2 && m.retained_high_water==1 && m.buffered_high_water==2);
    assert(m.expired==1 && m.cancelled==1 && m.evicted==1 && m.saturated==2 && m.lost_events==1 && m.discarded_events==2);
    assert(s.connect({1,0,2},109)==R::conflict);
    assert(s.connect({1,0,2},110)==R::ok && s.epoch()!=e); // reconnect exactly at timeout
    assert(s.metrics().disconnected_pending==1);
    assert(s.epoch_metrics().disconnected_pending==0 && s.epoch_metrics().pending_high_water==0);
    assert(s.metrics().pending_full==1 && s.metrics().buffered_full==1);
    assert(s.heartbeat(e,999)==R::unavailable); // stale epoch cannot expire the new link
    assert(s.close(e)==R::unavailable && s.available());
    assert(s.available() && s.submit_until(s.epoch(),1,110,115)==R::ok);
    assert(s.heartbeat(s.epoch(),119)==R::ok);
    assert(s.complete_at(s.epoch(),119,{1,123})==R::unknown);
    assert(s.metrics().expired==2);
    assert(s.observe_at(s.epoch(),119,event)==R::unknown);
    assert(s.begin_snapshot_at(s.epoch(),119)==R::ok && s.snapshot_at(s.epoch(),119,{1,1})==R::ok);
    assert(s.observe_at(s.epoch(),129,event)==R::unavailable && !s.available());
    S edge({1,1,1,5,10},{1,0,0});
    const auto max=std::numeric_limits<std::uint64_t>::max();
    assert(edge.connect({1,0,0},max-1)==R::ok);
    assert(edge.submit(edge.epoch(),1)==R::invalid);
    assert(edge.submit_until(edge.epoch(),1,max-1,max)==R::ok);
    assert(edge.complete_at(edge.epoch(),max,{1,1})==R::unknown);
    assert(edge.close(edge.epoch())==R::ok && !edge.available());
}
static void test_general_pending_results() {
    using Typed=zarc::BasicLinkSession<std::array<std::uint8_t,4>,std::array<std::uint8_t,8>>;
    using T=Typed::Status;
    Typed s({2,2,2,5,50,3},{1,0,2});
    assert(s.connect({1,0,1},10)==T::ok);
    const auto epoch=s.epoch();
    const Typed::Event base{1,{1,2,3,4}};
    const Typed::Event next{2,{4,3,2,1}};
    assert(s.begin_snapshot_at(epoch,10)==T::ok);
    assert(s.event_at(epoch,11,next)==T::ok);
    assert(s.snapshot_at(epoch,11,base)==T::ok);
    Typed::Event observed{};
    assert(s.observe_at(epoch,11,observed)==T::ok && observed.value==next.value);
    const Typed::Outcome first{1,{1,2,3,4,5,6,7,8}};
    const Typed::Outcome second{2,{8,7,6,5,4,3,2,1}};
    Typed::Outcome out{};
    assert(s.submit_until(epoch,1,11,20)==T::ok);
    assert(s.submit_until(epoch,2,11,20)==T::ok);
    assert(s.submit_until(epoch,3,11,20)==T::busy);
    assert(s.complete_at(epoch,12,first)==T::ok);
    assert(s.complete_at(epoch,13,second)==T::ok);
    assert(s.outcome_at(epoch,14,1,out)==T::ok && out.value==first.value);
    assert(s.outcome_at(epoch,15,1,out)==T::unknown && out.value==first.value);
    assert(s.outcome_at(epoch,15,2,out)==T::ok && out.value==second.value);
    assert(s.outcome_at(epoch,16,2,out)==T::unknown && out.value==second.value);
    assert(s.metrics().expired_retained==2 && s.metrics().retained==0);
    assert(s.submit_until(epoch,1,16,20)==T::conflict);
    // Capacity and time expiry remain independent under repeated saturation.
    for (std::uint64_t id=3;id<10003;++id) {
        assert(s.submit(epoch,id)==T::ok);
        assert(s.complete(epoch,{id,{1,2,3,4,5,6,7,8}})==T::ok);
    }
    const auto metrics=s.metrics();
    assert(metrics.retained==2 && metrics.retained_high_water==2 && metrics.evicted==9998);
    assert(s.outcome(epoch,3,out)==T::unknown);
    assert(s.close(epoch)==T::ok && s.outcome(epoch,10002,out)==T::unavailable);
    assert(s.connect({1,0,1},17)==T::ok);
    assert(s.outcome(s.epoch(),10002,out)==T::unknown);
}
static void test_clock_regression_and_epoch_metrics() {
    S s({1,1,1,5,50},{1,0,1});
    assert(s.connect({1,0,1},10)==R::ok);
    const auto old=s.epoch();
    assert(s.submit(old,1)==R::ok && s.submit(old,2)==R::busy);
    assert(s.tick(9)==R::invalid && !s.available());
    assert(s.metrics().clock_regressions==1 && s.metrics().disconnected_pending==1);
    assert(s.epoch_metrics().pending_full==1 && s.epoch_metrics().clock_regressions==1);
    assert(s.connect({1,0,1},9)==R::invalid && s.connect({1,0,1},10)==R::ok);
    assert(s.heartbeat(old,0)==R::unavailable && s.available());
    assert(s.epoch_metrics().pending_full==0 && s.epoch_metrics().clock_regressions==0);
    assert(s.metrics().pending_full==1 && s.metrics().clock_regressions==1);
    assert(s.heartbeat(s.epoch(),9)==R::invalid && !s.available());
}
int main() {
    test_clock_regression_and_epoch_metrics();
    test_timed_link();
    test_general_pending_results();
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
    // Delayed callbacks from a previous connection cannot age the live link.
    S delayed({2,2,2,3,10},{1,0,1});
    assert(delayed.connect({1,0,1},0)==R::ok);
    const auto old=delayed.epoch(); delayed.close();
    assert(delayed.connect({1,0,1},1)==R::ok);
    const auto live=delayed.epoch();
    assert(delayed.begin_snapshot(live)==R::ok);
    assert(delayed.snapshot(live,{1,42})==R::ok);
    assert(delayed.submit(live,1)==R::ok && delayed.submit(live,2)==R::ok);
    assert(delayed.complete(live,{1,17})==R::ok);
    assert(delayed.heartbeat(old,100)==R::unavailable);
    assert(delayed.available() && delayed.observe(v) && v.value==42);
    assert(delayed.outcome(live,1,o)==R::ok && o.value==17);
    assert(delayed.complete(live,{2,18})==R::ok);
    assert(delayed.heartbeat(live,2)==R::ok);
    assert(delayed.heartbeat(live,12)==R::unavailable && !delayed.available());

    // Snapshot and event must agree when they name the same generation.
    S reconcile({2,2,2,3,10},{1,0,1});
    assert(reconcile.connect({1,0,1},0)==R::ok);
    const auto re=reconcile.epoch();
    assert(reconcile.begin_snapshot(re)==R::ok);
    assert(reconcile.event(re,{10,100})==R::ok);
    assert(reconcile.snapshot(re,{10,101})==R::conflict && !reconcile.observe(v));
    assert(reconcile.begin_snapshot(re)==R::ok);
    assert(reconcile.snapshot(re,{10,100})==R::unknown && !reconcile.observe(v));
    assert(reconcile.snapshot(re,{11,101})==R::ok && reconcile.observe(v));
    assert(reconcile.event(re,{11,101})==R::ok && reconcile.observe(v));
    assert(reconcile.event(re,{11,102})==R::conflict && !reconcile.observe(v));
    assert(reconcile.begin_snapshot(re)==R::ok);
    assert(reconcile.snapshot(re,{12,102})==R::ok && reconcile.observe(v));
    assert(reconcile.begin_snapshot(re)==R::ok);
    assert(reconcile.snapshot(re,{12,103})==R::conflict && !reconcile.observe(v));
    assert(reconcile.begin_snapshot(re)==R::ok);
    assert(reconcile.event(re,{13,103})==R::ok);
    assert(reconcile.event(re,{13,103})==R::ok);
    assert(reconcile.event(re,{13,104})==R::conflict && !reconcile.observe(v));
    assert(reconcile.begin_snapshot(re)==R::ok);
    assert(reconcile.snapshot(re,{14,104})==R::ok && reconcile.observe(v));
    assert(reconcile.begin_snapshot(re)==R::ok);
    assert(reconcile.snapshot(re,{UINT64_MAX,105})==R::ok);
    assert(reconcile.event(re,{UINT64_MAX,106})==R::conflict);
    assert(reconcile.begin_snapshot(re)==R::ok);
    assert(reconcile.snapshot(re,{UINT64_MAX,105})==R::unknown);
    reconcile.close();
    assert(reconcile.connect({1,0,1},1)==R::ok);
    assert(reconcile.begin_snapshot(reconcile.epoch())==R::ok);
    assert(reconcile.snapshot(reconcile.epoch(),{1,1})==R::ok);

}
