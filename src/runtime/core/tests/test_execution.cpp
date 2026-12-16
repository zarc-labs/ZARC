/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/execution_wire.hpp"
#include "test_check.h"
#include <atomic>
#include <thread>
#include <cstdio>
#include <cstring>
using namespace zarc;
namespace {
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
struct OrderedPeer : Peer {
    OrderedPeer* required{};
    bool fail_receive{}, fail_cleanup{};
    std::uint32_t caps=cap_all;
    std::uint32_t capabilities() const noexcept override { return caps; }
    bool step(std::uint64_t t) noexcept override {
        return (!required || required->time==t) && Peer::step(t);
    }
    bool receive(const Message& m) noexcept override {
        return !fail_receive && Peer::receive(m);
    }
    bool shutdown() noexcept override {
        if (fail_cleanup) return false;
        return Peer::shutdown();
    }
};
} // namespace
static void test_queue_lifecycle() {
    OrderedPeer parent,child,independent;
    child.required=&parent;
    Execution e({3,4,7,true});
    const std::uint32_t dep=2;
    ZARC_TEST_CHECK(e.add(1,1,child,&dep,1,2)==Result::ok);
    ZARC_TEST_CHECK(e.add(3,4,independent,nullptr,0,1)==Result::ok);
    ZARC_TEST_CHECK(e.add(2,2,parent,nullptr,0,1)==Result::ok);
    parent.caps=cap_step;
    ZARC_TEST_CHECK(e.start()==Result::unavailable && !child.live && !parent.live && !independent.live);
    parent.caps=cap_all;
    ZARC_TEST_CHECK(e.start()==Result::ok);
    ZARC_TEST_CHECK(e.submit(1,1,{2,1,1,2,1})==Result::ok);
    ZARC_TEST_CHECK(e.submit(1,1,{2,2,1,2,2})==Result::ok);
    ZARC_TEST_CHECK(e.submit(1,1,{2,3,1,2,3})==Result::full);
    ProviderQueueHealth eq{};
    ZARC_TEST_CHECK(e.queue_health(1,eq)==Result::ok && eq.epoch==1 && eq.queued==2 && eq.high_water==2 && eq.refused_full==1 && eq.capacity==2);
    ZARC_TEST_CHECK(e.queue_health(99,eq)==Result::unavailable && eq.queued==2);
    ZARC_TEST_CHECK(e.cancel(1,2,1)==Result::invalid);
    ZARC_TEST_CHECK(e.cancel(1,1,1)==Result::ok && e.cancel(1,1,1)==Result::unavailable);
    ZARC_TEST_CHECK(e.submit(1,1,{2,1,1,2,1})==Result::invalid);
    ZARC_TEST_CHECK(e.submit(1,1,{3,3,1,2,3})==Result::ok);
    ZARC_TEST_CHECK(e.seal(1,1,3)==Result::ok && e.cancel(1,1,2)==Result::conflict);
    ZARC_TEST_CHECK(e.seal(2,1,3)==Result::ok && e.seal(3,1,3)==Result::ok);
    ZARC_TEST_CHECK(e.advance(3)==Result::ok && parent.n==2 && parent.seen[0].value==2 && parent.seen[1].value==3);
    ProviderStats stats{},dest{};
    ZARC_TEST_CHECK(e.provider_stats(1,stats)==Result::ok && stats.pending==0 && stats.high_water==2);
    ZARC_TEST_CHECK(stats.accepted==3 && stats.delivered==2 && stats.cancelled==1 && stats.uncertain==0 && stats.saturated==1);
    ZARC_TEST_CHECK(e.provider_stats(2,dest)==Result::ok && dest.last_kind==CallbackKind::receive && dest.last_epoch==1 && dest.last_logical_time==3);
    ZARC_TEST_CHECK(dest.last_end_ns>=dest.last_begin_ns && dest.last_callback_ok && !dest.last_overdue);
    ZARC_TEST_CHECK(dest.last_budget_ns==0 && dest.last_queue_depth==1);
    ZARC_TEST_CHECK(e.submit(1,1,{4,4,1,2,4})==Result::ok && e.submit(3,4,{4,1,3,2,7})==Result::ok);
    ZARC_TEST_CHECK(e.reset()==Result::ok && e.provider_stats(1,stats)==Result::ok && stats.cancelled==2 && !stats.pending);
    ZARC_TEST_CHECK(e.queue_health(1,eq)==Result::ok && eq.epoch==2 && !eq.queued && !eq.high_water && !eq.refused_full && eq.capacity==2);
    ZARC_TEST_CHECK(e.provider_stats(3,stats)==Result::ok && stats.cancelled==1 && !stats.pending);
    ZARC_TEST_CHECK(e.submit(1,1,{1,1,1,2,9,2})==Result::ok);
    ZARC_TEST_CHECK(e.submit(2,2,{1,1,2,1,8,2})==Result::ok);
    ZARC_TEST_CHECK(e.submit(3,4,{2,1,3,1,7,2})==Result::ok);
    ZARC_TEST_CHECK(e.seal(1,2,2)==Result::ok && e.seal(2,2,2)==Result::ok && e.seal(3,2,2)==Result::ok);
    child.fail_receive=true;
    ZARC_TEST_CHECK(e.advance(2)==Result::fault && e.health().time==0 && e.health().queued==1);
    ZARC_TEST_CHECK(e.provider_stats(1,stats)==Result::ok && stats.delivered==3 && !stats.pending);
    ZARC_TEST_CHECK(e.provider_stats(2,stats)==Result::ok && stats.uncertain==1 && !stats.pending);
    QueueEvidence q{};
    ZARC_TEST_CHECK(e.queue_evidence(1,q)==Result::ok && q.admitted==5 && q.committed==2 && q.cancelled==2 && q.unresolved==1 && q.full==1 && !q.queued);
    ZARC_TEST_CHECK(e.queue_evidence(0,q)==Result::ok && q.admitted==8 && q.committed==2 && q.cancelled==3 && q.unresolved==2 && q.queued==1 && q.high_water==3);
    ZARC_TEST_CHECK(e.queue_evidence(99,q)==Result::unavailable && q.admitted==8);
    child.fail_cleanup=true;
    ZARC_TEST_CHECK(e.shutdown()==Result::fault && parent.live && child.live && !independent.live);
    ZARC_TEST_CHECK(e.provider_stats(3,stats)==Result::ok && stats.cancelled==2 && !stats.pending);
    child.fail_cleanup=false;
    ZARC_TEST_CHECK(e.shutdown()==Result::ok && !parent.live && !child.live && e.health().epoch==3);
    ZARC_TEST_CHECK(e.queue_evidence(0,q)==Result::ok && q.admitted==8 && q.committed==2 && q.cancelled==4 && q.unresolved==2 && !q.queued && q.high_water==3);
    // Preserve #426: a capability change must not execute a logical grant.
    child.fail_receive=false;
    ZARC_TEST_CHECK(e.start()==Result::ok);
    const auto callbacks=e.health().callbacks;
    parent.caps=cap_step;
    ZARC_TEST_CHECK(e.advance(1)==Result::fault && e.health().time==0 && e.health().callbacks==callbacks);
    parent.caps=cap_all;
    ZARC_TEST_CHECK(e.shutdown()==Result::ok);
}
int zarc_execution_teardown_test();
static void test_execution_scenarios() {
    Peer a,b,c;
    Execution e({2,3,3});
    ZARC_TEST_CHECK(e.add(2,2,b)==Result::ok);
    ZARC_TEST_CHECK(e.add(1,2,a)==Result::conflict);
    ZARC_TEST_CHECK(e.add(1,1,a)==Result::ok);
    ZARC_TEST_CHECK(e.add(3,0,c)==Result::full);
    ZARC_TEST_CHECK(!e.available(1) && e.start()==Result::ok && e.available(1));
    ZARC_TEST_CHECK(e.authorized(1,1) && !e.authorized(1,2));
    ZARC_TEST_CHECK(e.submit(1,2,{5,1,1,2,7})==Result::denied);
    ZARC_TEST_CHECK(e.submit(1,1,{5,2,1,2,7})==Result::invalid);
    std::thread t1([&]{ZARC_TEST_CHECK(e.submit(2,2,{5,1,2,2,8})==Result::ok);});
    std::thread t2([&]{ZARC_TEST_CHECK(e.submit(1,1,{5,1,1,2,7})==Result::ok);});
    t1.join(); t2.join();
    ZARC_TEST_CHECK(e.submit(1,1,{3,2,1,2,6})==Result::ok);
    ZARC_TEST_CHECK(e.submit(1,1,{6,3,1,2,9})==Result::full);
    ZARC_TEST_CHECK(e.advance(7)==Result::ok);
    ZARC_TEST_CHECK(b.n==3 && b.seen[0].value==6 && b.seen[1].value==7 && b.seen[2].value==8);
    auto h=e.health(); ZARC_TEST_CHECK(h.time==7 && h.grants==3 && h.high_water==3 && !h.queued);
    ZARC_TEST_CHECK(e.submit(1,1,{7,3,1,2,9})==Result::invalid);
    ZARC_TEST_CHECK(e.submit(1,1,{8,3,1,2,9})==Result::ok);
    ZARC_TEST_CHECK(e.reset()==Result::ok && e.health().time==0 && e.health().queued==0);
    b.bad=true;
    ZARC_TEST_CHECK(e.advance(5)==Result::fault && e.health().time==0 && !e.authorized(1,1));
    ZARC_TEST_CHECK(e.advance(6)==Result::unavailable && e.reset()==Result::unavailable);
    b.bad=false;
    ZARC_TEST_CHECK(e.shutdown()==Result::ok && e.start()==Result::ok && e.shutdown()==Result::ok);
    Execution invalid({17,3,3}); ZARC_TEST_CHECK(invalid.add(1,1,a)==Result::invalid);
    Execution startup({2,3,3}); ZARC_TEST_CHECK(startup.add(1,1,a)==Result::ok && startup.add(2,2,b)==Result::ok);
    b.bad=true; ZARC_TEST_CHECK(startup.start()==Result::fault && !startup.available(1) && !a.live && !b.live);
    b.bad=false; ZARC_TEST_CHECK(startup.shutdown()==Result::ok);
    Peer d;
    Execution sealed({1,3,1,true}); d.monitor=&sealed;
    ZARC_TEST_CHECK(sealed.add(1,1,d)==Result::ok && sealed.start()==Result::ok);
    std::array<std::uint8_t,execution_wire_size> wire{};
    Message m{2,1,1,1,0x12345678,1}, decoded{};
    ZARC_TEST_CHECK(encode_message(m,wire.data(),wire.size()));
    ZARC_TEST_CHECK(wire[0]==1 && wire[4]==1 && wire[12]==2 && wire[20]==1 && wire[28]==1 && wire[32]==1);
    ZARC_TEST_CHECK(wire[36]==0x78 && wire[39]==0x12);
    ZARC_TEST_CHECK(decode_message(wire.data(),wire.size(),decoded) && decoded.value==m.value);
    ZARC_TEST_CHECK(!decode_message(wire.data(),wire.size()-1,decoded));
    wire[1]=1; ZARC_TEST_CHECK(!decode_message(wire.data(),wire.size(),decoded)); wire[1]=0;
    ZARC_TEST_CHECK(submit_wire(sealed,2,1,wire.data(),wire.size())==Result::denied);
    ZARC_TEST_CHECK(submit_wire(sealed,1,1,wire.data(),wire.size())==Result::ok);
    ZARC_TEST_CHECK(sealed.advance(2)==Result::unavailable);
    ZARC_TEST_CHECK(sealed.seal(1,1,2)==Result::ok);
    ZARC_TEST_CHECK(sealed.submit(1,1,{2,2,1,1,0,1})==Result::invalid);
    ZARC_TEST_CHECK(sealed.advance(2)==Result::ok && d.n==1 && sealed.health().callbacks==4);
    ZARC_TEST_CHECK(sealed.reset()==Result::ok && sealed.health().epoch==2);
    ZARC_TEST_CHECK(submit_wire(sealed,1,1,wire.data(),wire.size())==Result::invalid);
    ZARC_TEST_CHECK(sealed.seal(1,1,2)==Result::invalid);
    m.epoch=2; ZARC_TEST_CHECK(encode_message(m,wire.data(),wire.size()));
    ZARC_TEST_CHECK(submit_wire(sealed,1,1,wire.data(),wire.size())==Result::ok);
    ZARC_TEST_CHECK(sealed.seal(1,2,2)==Result::ok && sealed.advance(2)==Result::ok);
    ZARC_TEST_CHECK(sealed.shutdown()==Result::ok && !sealed.health().busy);
    Peer child,parent,other;
    std::array<int,8> lifecycle{}; std::size_t cursor=0;
    child.tag=1; parent.tag=2; child.log=parent.log=&lifecycle;
    child.cursor=parent.cursor=&cursor;
    const std::uint32_t dep=2, cycle=1;
    Execution graph({2,3,3});
    ZARC_TEST_CHECK(graph.add(1,1,child,&dep,1,1)==Result::ok);
    ZARC_TEST_CHECK(graph.start()==Result::conflict && cursor==0);
    ZARC_TEST_CHECK(graph.add(2,2,parent)==Result::ok && graph.start()==Result::ok);
    ZARC_TEST_CHECK(cursor==2 && lifecycle[0]==2 && lifecycle[1]==1);
    ZARC_TEST_CHECK(graph.submit(1,1,{2,1,1,2,1})==Result::ok);
    ZARC_TEST_CHECK(graph.submit(1,1,{2,2,1,2,2})==Result::full);
    ZARC_TEST_CHECK(graph.submit(2,2,{2,1,2,1,3})==Result::ok);
    ZARC_TEST_CHECK(graph.advance(2)==Result::ok && graph.submit(1,1,{3,2,1,2,2})==Result::ok);
    ZARC_TEST_CHECK(graph.shutdown()==Result::ok && lifecycle[2]==-1 && lifecycle[3]==-2);
    Execution cyclic({2,3,3});
    ZARC_TEST_CHECK(cyclic.add(1,1,child,&dep,1)==Result::ok && cyclic.add(2,2,parent,&cycle,1)==Result::ok);
    ZARC_TEST_CHECK(cyclic.start()==Result::conflict && cursor==4);
    Execution timed({1,3,1});
    ZARC_TEST_CHECK(timed.add(1,1,other)==Result::ok);
    ZARC_TEST_CHECK(timed.set_callback_budget(2,100000000)==Result::invalid);
    ZARC_TEST_CHECK(timed.set_callback_budget(1,0)==Result::invalid);
    ZARC_TEST_CHECK(timed.set_callback_budget(1,100000000)==Result::ok && timed.start()==Result::ok);
    ZARC_TEST_CHECK(timed.set_callback_budget(1,1)==Result::conflict);
    other.slow=true;
    ZARC_TEST_CHECK(timed.advance(1)==Result::fault && timed.health().time==0);
    ZARC_TEST_CHECK(timed.health().deadline_misses==1 && timed.health().max_callback_ns>=100000000);
    ProviderStats measured{};
    ZARC_TEST_CHECK(timed.provider_stats(1,measured)==Result::ok && measured.last_kind==CallbackKind::step);
    ZARC_TEST_CHECK(measured.last_overdue && measured.last_callback_ok && measured.deadline_misses==1);
    ZARC_TEST_CHECK(measured.last_budget_ns==100000000 && measured.max_callback_ns>=measured.last_budget_ns);
    ZARC_TEST_CHECK(measured.last_end_ns-measured.last_begin_ns>=100000000 && measured.last_logical_time==1);
    ZARC_TEST_CHECK(measured.last_budget_ns==100000000 && measured.last_queue_depth==0);
    CallbackSample last{};
    ZARC_TEST_CHECK(timed.last_callback(last) && last.kind==CallbackKind::step && last.provider==1 &&
           last.logical_time==1 && last.epoch==1 && !last.source && !last.sequence &&
           last.callback_ok && !last.deadline_met && last.budget_ns==100000000 &&
           last.complete_ns-last.release_ns>=last.budget_ns);
    other.slow=false; ZARC_TEST_CHECK(timed.shutdown()==Result::ok);
    Peer watched;
    std::atomic<bool> release{false}; watched.gate=&release;
    Execution monitor({1,3,1});
    ZARC_TEST_CHECK(monitor.add(1,1,watched)==Result::ok);
    ZARC_TEST_CHECK(monitor.set_callback_budget(1,100000000)==Result::ok && monitor.start()==Result::ok);
    std::thread worker([&]{ZARC_TEST_CHECK(monitor.advance(1)==Result::fault);});
    const auto until=std::chrono::steady_clock::now()+std::chrono::seconds(2);
    bool overdue=false;
    while (std::chrono::steady_clock::now()<until) {
        const auto progress=monitor.health();
        if (progress.callback_active && progress.callback_overdue) {
            ZARC_TEST_CHECK(progress.busy && progress.time==0 && progress.active_callback_ns>100000000);
            overdue=true; break;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    release=true; worker.join();
    ZARC_TEST_CHECK(overdue && monitor.health().deadline_misses==1 && !monitor.health().callback_active);
    ZARC_TEST_CHECK(monitor.shutdown()==Result::ok);
    struct ClockOnly : Peer {
        std::uint32_t capabilities() const noexcept override { return cap_step; }
    } clock;
    Execution restricted({2,3,3});
    ZARC_TEST_CHECK(restricted.add(1,1,clock)==Result::unavailable);
    ZARC_TEST_CHECK(restricted.set_policy({cap_step,true,true})==Result::ok);
    ZARC_TEST_CHECK(restricted.add(1,1,clock,nullptr,0,1)==Result::ok);
    ZARC_TEST_CHECK(restricted.add(2,2,b,nullptr,0,3)==Result::full);
    ZARC_TEST_CHECK(restricted.add(2,2,b,nullptr,0,2)==Result::ok);
    ZARC_TEST_CHECK(restricted.allow_route(1,2,1)==Result::unavailable);
    ZARC_TEST_CHECK(restricted.allow_route(2,2,2)==Result::ok);
    ProviderInfo info{}; ZARC_TEST_CHECK(restricted.discover(1,info)==Result::ok && info.capabilities==cap_step && !info.available);
    ZARC_TEST_CHECK(restricted.start()==Result::ok && restricted.discover(1,info)==Result::ok && info.available);
    ZARC_TEST_CHECK(restricted.reset()==Result::unavailable && restricted.health().state==State::ready);
    ZARC_TEST_CHECK(restricted.submit(2,2,{1,1,2,1,3})==Result::unavailable);
    ZARC_TEST_CHECK(restricted.submit(2,2,{1,1,2,2,3})==Result::ok);
    ZARC_TEST_CHECK(restricted.advance(1)==Result::ok && restricted.shutdown()==Result::ok);
    Execution routes({2,3,3});
    ZARC_TEST_CHECK(routes.set_policy({cap_all,true,true})==Result::ok);
    ZARC_TEST_CHECK(routes.add(1,1,a,nullptr,0,2)==Result::ok && routes.add(2,2,b,nullptr,0,1)==Result::ok);
    ZARC_TEST_CHECK(routes.allow_route(1,2,1)==Result::ok && routes.allow_route(2,1,2)==Result::ok);
    ZARC_TEST_CHECK(routes.start()==Result::ok);
    ZARC_TEST_CHECK(routes.submit(1,1,{1,1,1,1,5})==Result::denied);
    ZARC_TEST_CHECK(routes.submit(1,1,{1,1,1,2,6})==Result::ok);
    ZARC_TEST_CHECK(routes.submit(1,1,{2,2,1,2,7})==Result::ok);
    ZARC_TEST_CHECK(routes.submit(1,1,{3,3,1,2,8})==Result::full);
    ZARC_TEST_CHECK(routes.submit(2,2,{3,1,2,1,9})==Result::ok);
    ZARC_TEST_CHECK(routes.advance(3)==Result::ok && routes.shutdown()==Result::ok);
}

static void test_teardown_scenarios() { ZARC_TEST_CHECK(zarc_execution_teardown_test()==0); }
int main(int argc,char** argv) {
    const struct { const char* name; void (*run)(); } cases[]={
        {"teardown",test_teardown_scenarios},
        {"queue-lifecycle",test_queue_lifecycle},
        {"execution-scenarios",test_execution_scenarios}
    };
    if (argc>2) return 2;
    bool matched=false;
    for (const auto& test:cases) {
        if (argc==2 && std::strcmp(argv[1],test.name)) continue;
        matched=true;
        std::printf("ZARC-EXECUTION-CASE START %s\n",test.name);
        std::fflush(stdout);
        test.run();
        std::printf("ZARC-EXECUTION-CASE PASS %s\n",test.name);
    }
    return matched?0:2;
}
