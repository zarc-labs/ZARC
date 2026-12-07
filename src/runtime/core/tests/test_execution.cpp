/* SPDX-License-Identifier: MIT */
#include "zarc/execution_wire.hpp"
#include <cassert>
#include <atomic>
#include <thread>
using namespace zarc;
struct Peer : Provider {
    std::uint32_t capabilities() const noexcept override { return cap_all; }
    std::array<Message,64> seen{};
    std::size_t n{};
    std::uint64_t time{};
    bool bad{}, live{};
    Execution* monitor{};
    bool slow{};
    std::atomic<bool>* gate{};
    int tag{};
    std::array<int,8>* log{};
    std::size_t* cursor{};
    bool configure(std::uint32_t, std::uint64_t) noexcept override { return !bad; }
    bool initialize() noexcept override { live=true; if (log) (*log)[(*cursor)++]=tag; return !bad; }
    bool receive(const Message& m) noexcept override {
        if (!live || m.time!=time || n==seen.size()) return false;
        seen[n++]=m; return true;
    }
    bool step(std::uint64_t t) noexcept override { if (gate) while (!gate->load()) std::this_thread::yield(); if (slow) std::this_thread::sleep_for(std::chrono::milliseconds(150)); if (monitor && (!monitor->health().busy || monitor->advance(t)!=Result::conflict)) return false; if (bad || !live || t<=time) return false; time=t; return true; }
    bool reset() noexcept override { n=0; time=0; return !bad; }
    bool shutdown() noexcept override { live=false; n=0; time=0; if (log) (*log)[(*cursor)++]=-tag; return !bad; }
};
int main() {
    Peer a,b,c;
    Execution e({2,3,3});
    assert(e.add(2,2,b)==Result::ok);
    assert(e.add(1,2,a)==Result::conflict);
    assert(e.add(1,1,a)==Result::ok);
    assert(e.add(3,0,c)==Result::full);
    assert(!e.available(1) && e.start()==Result::ok && e.available(1));
    assert(e.authorized(1,1) && !e.authorized(1,2));
    assert(e.submit(1,2,{5,1,1,2,7})==Result::denied);
    assert(e.submit(1,1,{5,2,1,2,7})==Result::invalid);
    std::thread t1([&]{assert(e.submit(2,2,{5,1,2,2,8})==Result::ok);});
    std::thread t2([&]{assert(e.submit(1,1,{5,1,1,2,7})==Result::ok);});
    t1.join(); t2.join();
    assert(e.submit(1,1,{3,2,1,2,6})==Result::ok);
    assert(e.submit(1,1,{6,3,1,2,9})==Result::full);
    assert(e.advance(7)==Result::ok);
    assert(b.n==3 && b.seen[0].value==6 && b.seen[1].value==7 && b.seen[2].value==8);
    auto h=e.health(); assert(h.time==7 && h.grants==3 && h.high_water==3 && !h.queued);
    assert(e.submit(1,1,{7,3,1,2,9})==Result::invalid);
    assert(e.submit(1,1,{8,3,1,2,9})==Result::ok);
    assert(e.reset()==Result::ok && e.health().time==0 && e.health().queued==0);
    b.bad=true;
    assert(e.advance(5)==Result::fault && e.health().time==0 && !e.authorized(1,1));
    assert(e.advance(6)==Result::unavailable && e.reset()==Result::unavailable);
    b.bad=false;
    assert(e.shutdown()==Result::ok && e.start()==Result::ok && e.shutdown()==Result::ok);
    Execution invalid({17,3,3}); assert(invalid.add(1,1,a)==Result::invalid);
    Execution startup({2,3,3}); assert(startup.add(1,1,a)==Result::ok && startup.add(2,2,b)==Result::ok);
    b.bad=true; assert(startup.start()==Result::fault && !startup.available(1) && !a.live && !b.live);
    b.bad=false; assert(startup.shutdown()==Result::ok);
    Peer d;
    Execution sealed({1,3,1,true}); d.monitor=&sealed;
    assert(sealed.add(1,1,d)==Result::ok && sealed.start()==Result::ok);
    std::array<std::uint8_t,execution_wire_size> wire{};
    Message m{2,1,1,1,0x12345678,1}, decoded{};
    assert(encode_message(m,wire.data(),wire.size()));
    assert(wire[0]==1 && wire[4]==1 && wire[12]==2 && wire[20]==1 && wire[28]==1 && wire[32]==1);
    assert(wire[36]==0x78 && wire[39]==0x12);
    assert(decode_message(wire.data(),wire.size(),decoded) && decoded.value==m.value);
    assert(!decode_message(wire.data(),wire.size()-1,decoded));
    wire[1]=1; assert(!decode_message(wire.data(),wire.size(),decoded)); wire[1]=0;
    assert(submit_wire(sealed,2,1,wire.data(),wire.size())==Result::denied);
    assert(submit_wire(sealed,1,1,wire.data(),wire.size())==Result::ok);
    assert(sealed.advance(2)==Result::unavailable);
    assert(sealed.seal(1,1,2)==Result::ok);
    assert(sealed.submit(1,1,{2,2,1,1,0,1})==Result::invalid);
    assert(sealed.advance(2)==Result::ok && d.n==1 && sealed.health().callbacks==4);
    assert(sealed.reset()==Result::ok && sealed.health().epoch==2);
    assert(submit_wire(sealed,1,1,wire.data(),wire.size())==Result::invalid);
    assert(sealed.seal(1,1,2)==Result::invalid);
    m.epoch=2; assert(encode_message(m,wire.data(),wire.size()));
    assert(submit_wire(sealed,1,1,wire.data(),wire.size())==Result::ok);
    assert(sealed.seal(1,2,2)==Result::ok && sealed.advance(2)==Result::ok);
    assert(sealed.shutdown()==Result::ok && !sealed.health().busy);
    Peer child,parent,other;
    std::array<int,8> lifecycle{}; std::size_t cursor=0;
    child.tag=1; parent.tag=2; child.log=parent.log=&lifecycle;
    child.cursor=parent.cursor=&cursor;
    const std::uint32_t dep=2, cycle=1;
    Execution graph({2,3,3});
    assert(graph.add(1,1,child,&dep,1,1)==Result::ok);
    assert(graph.start()==Result::conflict && cursor==0);
    assert(graph.add(2,2,parent)==Result::ok && graph.start()==Result::ok);
    assert(cursor==2 && lifecycle[0]==2 && lifecycle[1]==1);
    assert(graph.submit(1,1,{2,1,1,2,1})==Result::ok);
    assert(graph.submit(1,1,{2,2,1,2,2})==Result::full);
    assert(graph.submit(2,2,{2,1,2,1,3})==Result::ok);
    assert(graph.advance(2)==Result::ok && graph.submit(1,1,{3,2,1,2,2})==Result::ok);
    assert(graph.shutdown()==Result::ok && lifecycle[2]==-1 && lifecycle[3]==-2);
    Execution cyclic({2,3,3});
    assert(cyclic.add(1,1,child,&dep,1)==Result::ok && cyclic.add(2,2,parent,&cycle,1)==Result::ok);
    assert(cyclic.start()==Result::conflict && cursor==4);
    Execution timed({1,3,1,false,100000000});
    assert(timed.add(1,1,other)==Result::ok && timed.start()==Result::ok);
    other.slow=true;
    assert(timed.advance(1)==Result::fault && timed.health().time==0);
    assert(timed.health().deadline_misses==1 && timed.health().max_callback_ns>=100000000);
    other.slow=false; assert(timed.shutdown()==Result::ok);
    Peer watched;
    std::atomic<bool> release{false}; watched.gate=&release;
    Execution monitor({1,3,1,false,100000000});
    assert(monitor.add(1,1,watched)==Result::ok && monitor.start()==Result::ok);
    std::thread worker([&]{assert(monitor.advance(1)==Result::fault);});
    const auto until=std::chrono::steady_clock::now()+std::chrono::seconds(2);
    bool overdue=false;
    while (std::chrono::steady_clock::now()<until) {
        const auto progress=monitor.health();
        if (progress.callback_active && progress.callback_overdue) {
            assert(progress.busy && progress.time==0 && progress.active_callback_ns>100000000);
            overdue=true; break;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    release=true; worker.join();
    assert(overdue && monitor.health().deadline_misses==1 && !monitor.health().callback_active);
    assert(monitor.shutdown()==Result::ok);
    struct ClockOnly : Peer {
        std::uint32_t capabilities() const noexcept override { return cap_step; }
    } clock;
    Execution restricted({2,3,3});
    assert(restricted.add(1,1,clock)==Result::unavailable);
    assert(restricted.set_policy({cap_step,true,true})==Result::ok);
    assert(restricted.add(1,1,clock,nullptr,0,1)==Result::ok);
    assert(restricted.add(2,2,b,nullptr,0,3)==Result::full);
    assert(restricted.add(2,2,b,nullptr,0,2)==Result::ok);
    assert(restricted.allow_route(1,2,1)==Result::unavailable);
    assert(restricted.allow_route(2,2,2)==Result::ok);
    ProviderInfo info{}; assert(restricted.discover(1,info)==Result::ok && info.capabilities==cap_step && !info.available);
    assert(restricted.start()==Result::ok && restricted.discover(1,info)==Result::ok && info.available);
    assert(restricted.reset()==Result::unavailable && restricted.health().state==State::ready);
    assert(restricted.submit(2,2,{1,1,2,1,3})==Result::unavailable);
    assert(restricted.submit(2,2,{1,1,2,2,3})==Result::ok);
    assert(restricted.advance(1)==Result::ok && restricted.shutdown()==Result::ok);
    Execution routes({2,3,3});
    assert(routes.set_policy({cap_all,true,true})==Result::ok);
    assert(routes.add(1,1,a,nullptr,0,2)==Result::ok && routes.add(2,2,b,nullptr,0,1)==Result::ok);
    assert(routes.allow_route(1,2,1)==Result::ok && routes.allow_route(2,1,2)==Result::ok);
    assert(routes.start()==Result::ok);
    assert(routes.submit(1,1,{1,1,1,1,5})==Result::denied);
    assert(routes.submit(1,1,{1,1,1,2,6})==Result::ok);
    assert(routes.submit(1,1,{2,2,1,2,7})==Result::ok);
    assert(routes.submit(1,1,{3,3,1,2,8})==Result::full);
    assert(routes.submit(2,2,{3,1,2,1,9})==Result::ok);
    assert(routes.advance(3)==Result::ok && routes.shutdown()==Result::ok);
    // Dependencies must acknowledge a grant before their dependents run.
    struct Ordered : Peer {
        Peer* dependency{};
        bool init_fail{}, stop_fail{};
        std::uint32_t caps{cap_all};
        std::uint32_t capabilities() const noexcept override { return caps; }
        bool initialize() noexcept override { live=true; return !init_fail; }
        bool step(std::uint64_t t) noexcept override {
            return (!dependency || (dependency->live && dependency->time==t)) && Peer::step(t);
        }
        bool shutdown() noexcept override {
            if (stop_fail) return false;
            return Peer::shutdown();
        }
    } dependent,provider,independent;
    dependent.dependency=&provider;
    Execution ordered({3,3,7});
    assert(ordered.add(1,1,dependent,&dep,1)==Result::ok);
    assert(ordered.add(2,2,provider)==Result::ok);
    assert(ordered.add(3,4,independent)==Result::ok);
    // Changed declaration is not the selected, admitted provider profile.
    provider.caps=cap_step;
    assert(ordered.start()==Result::unavailable && !provider.live && !dependent.live && !independent.live);
    provider.caps=cap_all;
    assert(ordered.start()==Result::ok);
    assert(ordered.advance(5)==Result::ok && ordered.health().grants==1);
    // Failed cleanup must retain the dependency until its dependent stops.
    dependent.stop_fail=true;
    assert(ordered.shutdown()==Result::fault);
    assert(dependent.live && provider.live && !independent.live);
    assert(!ordered.authorized(2,2) && ordered.start()==Result::invalid);
    dependent.stop_fail=false;
    assert(ordered.shutdown()==Result::ok && !dependent.live && !provider.live);
    // Apply the same rule to startup rollback, including a partial init.
    dependent.init_fail=dependent.stop_fail=true;
    assert(ordered.start()==Result::fault);
    assert(dependent.live && provider.live && !independent.live);
    dependent.init_fail=dependent.stop_fail=false;
    assert(ordered.shutdown()==Result::ok && !dependent.live && !provider.live);
    assert(ordered.start()==Result::ok && ordered.advance(1)==Result::ok && ordered.shutdown()==Result::ok);

    // Queue evidence survives epoch reset and distinguishes unknown effects
    // from undispatched work that was cancelled by an orderly shutdown.
    Peer tx,rx;
    Execution ledger({2,3,3});
    assert(ledger.set_policy({cap_all,true,true})==Result::ok);
    assert(ledger.add(1,1,tx,nullptr,0,2)==Result::ok);
    assert(ledger.add(2,2,rx,nullptr,0,1)==Result::ok);
    assert(ledger.allow_route(1,2,1)==Result::ok);
    assert(ledger.allow_route(2,1,2)==Result::ok && ledger.start()==Result::ok);
    assert(ledger.submit(1,1,{1,1,1,2,1})==Result::ok);
    assert(ledger.submit(1,1,{2,2,1,2,2})==Result::ok);
    assert(ledger.submit(1,1,{3,3,1,2,3})==Result::full);
    assert(ledger.submit(2,2,{3,1,2,1,4})==Result::ok);
    QueueEvidence q{}, source{};
    assert(ledger.queue_evidence(0,q)==Result::ok && q.admitted==3 && q.queued==3 && q.high_water==3 && q.full==1);
    assert(ledger.queue_evidence(1,source)==Result::ok && source.high_water==2 && source.full==1);
    assert(ledger.queue_evidence(99,source)==Result::unavailable && source.high_water==2);
    assert(ledger.advance(1)==Result::ok && ledger.reset()==Result::ok);
    assert(ledger.queue_evidence(0,q)==Result::ok && q.committed==1 && q.cancelled==2 && !q.queued && q.high_water==3);
    assert(ledger.queue_evidence(2,source)==Result::ok && source.cancelled==1 && source.high_water==1);
    assert(ledger.submit(1,1,{1,1,1,2,5,2})==Result::ok);
    rx.bad=true; assert(ledger.advance(1)==Result::fault);
    assert(ledger.queue_evidence(0,q)==Result::ok && q.queued==1 && q.unresolved==0);
    rx.bad=false; assert(ledger.shutdown()==Result::ok);
    assert(ledger.queue_evidence(0,q)==Result::ok && q.admitted==4 && q.committed==1 && q.cancelled==2 && q.unresolved==1 && !q.queued);
    assert(ledger.start()==Result::ok);
    assert(ledger.submit(1,1,{1,1,1,2,6,3})==Result::ok && ledger.shutdown()==Result::ok);
    assert(ledger.queue_evidence(0,q)==Result::ok && q.admitted==5 && q.committed==1 && q.cancelled==3 && q.unresolved==1 && !q.queued);

}
