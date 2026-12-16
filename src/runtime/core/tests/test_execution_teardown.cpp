/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/execution.hpp"
#include "test_check.h"
#include <cstdio>

namespace {
using namespace zarc;
struct Log {
    std::array<int,32> entries{};
    std::size_t count{};
    bool push(int value) noexcept {
        if (count==entries.size()) return false;
        entries[count++]=value;
        return true;
    }
};
struct Peer final : Provider {
    Log& log;
    int id;
    bool live{}, fail_init{}, fail_stop{};
    unsigned received{};
    std::uint64_t time{};
    Peer(Log& l,int i) : log(l),id(i) {}
    std::uint32_t capabilities() const noexcept override { return cap_all; }
    bool configure(std::uint32_t expected,std::uint64_t r) noexcept override {
        return expected==static_cast<std::uint32_t>(id) && r==(1ull<<(id-1));
    }
    bool initialize() noexcept override {
        if (live || !log.push(id)) return false;
        live=true;
        return !fail_init;
    }
    bool receive(const Message& m) noexcept override {
        if (!live || time!=m.time) return false;
        ++received; return true;
    }
    bool step(std::uint64_t t) noexcept override {
        if (!live || t<=time) return false;
        time=t; return true;
    }
    bool reset() noexcept override { time=0; received=0; return live; }
    bool shutdown() noexcept override {
        if (!live || !log.push(-id)) return false;
        if (fail_stop) return false;
        live=false; time=0; return true;
    }
};
struct Fixture {
    Log log;
    Peer provider{log,1}, middle{log,2}, leaf{log,3}, independent{log,4};
    Execution execution{{4,4,15}};
    Fixture() {
        const std::uint32_t one=1,two=2;
        ZARC_TEST_CHECK(execution.add(3,4,leaf,&two,1)==Result::ok);
        ZARC_TEST_CHECK(execution.add(4,8,independent)==Result::ok);
        ZARC_TEST_CHECK(execution.add(1,1,provider)==Result::ok);
        ZARC_TEST_CHECK(execution.add(2,2,middle,&one,1)==Result::ok);
    }
    void blocked() {
        ZARC_TEST_CHECK(provider.live && middle.live && leaf.live && !independent.live);
        const auto h=execution.health();
        ZARC_TEST_CHECK(h.state==State::fault && !h.busy && h.epoch==1);
        ZARC_TEST_CHECK(execution.start()==Result::invalid);
        ZARC_TEST_CHECK(!execution.available(1) && !execution.authorized(3,4));
        ZARC_TEST_CHECK(execution.submit(1,1,{2,1,1,3,42,1})==Result::unavailable);
    }
};
void shutdown_retry() {
    Fixture f;
    auto& e=f.execution;
    ZARC_TEST_CHECK(e.start()==Result::ok && f.log.count==4);
    for (std::size_t i=0;i<4;++i) ZARC_TEST_CHECK(f.log.entries[i]==static_cast<int>(i+1));
    for (std::uint64_t i=1;i<=4;++i) ZARC_TEST_CHECK(e.submit(1,1,{i,i,1,3,42,1})==Result::ok);
    ZARC_TEST_CHECK(e.submit(1,1,{5,5,1,3,42,1})==Result::full);
    ZARC_TEST_CHECK(e.advance(2)==Result::ok && f.leaf.received==2);
    const auto loaded=e.health();
    ZARC_TEST_CHECK(loaded.queued==2 && loaded.high_water==4 && loaded.time==2);
    f.leaf.fail_stop=true;
    ZARC_TEST_CHECK(e.shutdown()==Result::fault);
    f.blocked();
    ZARC_TEST_CHECK(f.log.count==6 && f.log.entries[4]==-4 && f.log.entries[5]==-3);
    ZARC_TEST_CHECK(e.shutdown()==Result::fault);
    f.blocked();
    ZARC_TEST_CHECK(f.log.count==7 && f.log.entries[6]==-3);
    f.leaf.fail_stop=false;
    ZARC_TEST_CHECK(e.shutdown()==Result::ok);
    ZARC_TEST_CHECK(f.log.count==10 && f.log.entries[7]==-3 && f.log.entries[8]==-2 && f.log.entries[9]==-1);
    const auto stopped=e.health();
    ZARC_TEST_CHECK(stopped.state==State::stopped && stopped.epoch==2 && stopped.queued==0);
    const auto stopped_log=f.log.count;
    ZARC_TEST_CHECK(e.shutdown()==Result::ok);
    ZARC_TEST_CHECK(e.health().epoch==stopped.epoch && f.log.count==stopped_log);
    ZARC_TEST_CHECK(e.start()==Result::ok);
    ZARC_TEST_CHECK(e.submit(1,1,{1,1,1,3,42,1})==Result::invalid);
    ZARC_TEST_CHECK(e.submit(1,1,{1,1,1,3,42,2})==Result::ok && e.advance(1)==Result::ok);
    ZARC_TEST_CHECK(e.shutdown()==Result::ok);
    std::printf("host execution: queue_capacity=4 high_water=%zu queued_before_stop=%zu logical_time=%llu max_callback_ns=%llu deadline_misses=%llu execution_bytes=%zu\n",
        loaded.high_water,loaded.queued,static_cast<unsigned long long>(loaded.time),
        static_cast<unsigned long long>(loaded.max_callback_ns),
        static_cast<unsigned long long>(loaded.deadline_misses),sizeof(Execution));
}
void startup_rollback() {
    Fixture f;
    f.leaf.fail_init=true; f.leaf.fail_stop=true;
    ZARC_TEST_CHECK(f.execution.start()==Result::fault);
    f.blocked();
    ZARC_TEST_CHECK(f.log.count==4 && f.log.entries[0]==1 && f.log.entries[1]==2 && f.log.entries[2]==3 && f.log.entries[3]==-3);
    f.leaf.fail_init=false; f.leaf.fail_stop=false;
    ZARC_TEST_CHECK(f.execution.shutdown()==Result::ok);
    ZARC_TEST_CHECK(f.log.count==7 && f.log.entries[4]==-3 && f.log.entries[5]==-2 && f.log.entries[6]==-1);
    ZARC_TEST_CHECK(f.execution.start()==Result::ok && f.execution.shutdown()==Result::ok);
}
// Unlike the first rollback fixture, the independent provider starts before
// the failing dependency leaf and must be released while its peers remain live.
void startup_rollback_independent() {
    Log log;
    Peer independent{log,1}, leaf{log,2}, middle{log,3}, provider{log,4};
    Execution e({4,4,15});
    const std::uint32_t three=3,four=4;
    ZARC_TEST_CHECK(e.add(2,2,leaf,&three,1)==Result::ok);
    ZARC_TEST_CHECK(e.add(3,4,middle,&four,1)==Result::ok);
    ZARC_TEST_CHECK(e.add(4,8,provider)==Result::ok);
    ZARC_TEST_CHECK(e.add(1,1,independent)==Result::ok);
    leaf.fail_init=true; leaf.fail_stop=true;
    ZARC_TEST_CHECK(e.start()==Result::fault);
    ZARC_TEST_CHECK(leaf.live && middle.live && provider.live && !independent.live);
    const std::array<int,6> first{{1,4,3,2,-2,-1}};
    ZARC_TEST_CHECK(log.count==first.size());
    for (std::size_t i=0;i<first.size();++i) ZARC_TEST_CHECK(log.entries[i]==first[i]);
    ZARC_TEST_CHECK(e.health().state==State::fault && !e.available(4));
    leaf.fail_stop=false; leaf.fail_init=false;
    ZARC_TEST_CHECK(e.shutdown()==Result::ok && log.count==9);
    ZARC_TEST_CHECK(log.entries[6]==-2 && log.entries[7]==-3 && log.entries[8]==-4);
    ZARC_TEST_CHECK(!leaf.live && !middle.live && !provider.live && !independent.live);
    ZARC_TEST_CHECK(e.start()==Result::ok && e.shutdown()==Result::ok);
}
}
int zarc_execution_teardown_test() {
    shutdown_retry();
    startup_rollback();
    startup_rollback_independent();
    std::puts("execution teardown: 3 scenarios PASS");
    return 0;
}

#ifndef ZARC_TEARDOWN_INTEGRATED
int main() { return zarc_execution_teardown_test(); }
#endif
