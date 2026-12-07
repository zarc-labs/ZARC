/* SPDX-License-Identifier: MIT */
#include "zarc/execution.hpp"
#include <cassert>
#include <thread>
#include <vector>
using namespace zarc;
struct Peer : Provider {
    explicit Peer(int i,std::vector<int>& l):id(i),log(l) {log.reserve(128);}
    int id; std::vector<int>& log;
    std::uint32_t caps=cap_all;
    bool live=false,stop_bad=false,receive_bad=false,slow=false;
    std::uint32_t capabilities() const noexcept override {return caps;}
    bool configure(std::uint32_t,std::uint64_t) noexcept override {return true;}
    bool initialize() noexcept override {log.push_back(id);live=true;return true;}
    bool receive(const Message&) noexcept override {log.push_back(id+100);return !receive_bad;}
    bool step(std::uint64_t) noexcept override {log.push_back(id+10);if(slow) std::this_thread::sleep_for(std::chrono::milliseconds(30));return live;}
    bool reset() noexcept override {return live;}
    bool shutdown() noexcept override {log.push_back(-id);if(stop_bad)return false;live=false;return true;}
};
int main() {
    std::vector<int> log; Peer a(1,log),b(2,log),c(3,log);
    Execution e({3,4,7}); const std::uint32_t dep=2;
    assert(e.set_policy({cap_all,true,true})==Result::ok);
    assert(e.add(1,1,a,&dep,1,1)==Result::ok);
    assert(e.add(2,2,b,nullptr,0,2)==Result::ok);
    assert(e.add(3,4,c,nullptr,0,1)==Result::ok);
    assert(e.allow_route(1,2,1)==Result::ok && e.allow_route(2,3,2)==Result::ok);
    assert(e.set_callback_budget(2,10000000)==Result::ok);
    b.caps=cap_step; assert(e.start()==Result::unavailable && log.empty()); b.caps=cap_all;
    assert(e.start()==Result::ok && log==std::vector<int>({2,1,3}));
    assert(e.set_callback_budget(2,1)==Result::conflict);
    assert(e.submit(1,1,{5,1,1,2,11})==Result::ok);
    assert(e.submit(1,1,{5,2,1,2,12})==Result::full);
    assert(e.submit(2,2,{5,1,2,3,21})==Result::ok);
    assert(e.submit(2,2,{6,2,2,3,22})==Result::ok);
    b.receive_bad=true;
    assert(e.advance(5)==Result::fault && e.health().time==0 && e.health().grants==0);
    assert(log==std::vector<int>({2,1,3,12,11,13,102}));
    assert(e.health().queued==2 && e.queue_measurements().unconfirmed==1);
    a.stop_bad=true;
    assert(e.shutdown()==Result::fault && a.live && b.live && !c.live);
    a.stop_bad=false; b.receive_bad=false;
    assert(e.shutdown()==Result::ok && !a.live && !b.live);
    auto qm=e.queue_measurements(); assert(qm.canceled==2 && qm.saturated==1 && qm.high_water==3);
    ProviderMeasurements m{}; assert(e.measurements(2,m)==Result::ok && m.queue_high_water==2 && m.callbacks>0);
    assert(e.start()==Result::ok); b.slow=true;
    assert(e.advance(1)==Result::fault && e.health().time==0);
    assert(e.measurements(2,m)==Result::ok && m.deadline_misses==1 && m.max_callback_ns>=m.budget_ns);
    b.slow=false; assert(e.shutdown()==Result::ok);
    assert(e.queue_measurements().canceled==2);
}
