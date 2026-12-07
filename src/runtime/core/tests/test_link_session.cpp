/* SPDX-License-Identifier: MIT */
#include "zarc/link_session.hpp"
#include <cassert>
using S=zarc::LinkSession;
using R=S::Status;
int main() {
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
