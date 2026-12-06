/* SPDX-License-Identifier: MIT */
#include "zarc/execution_wire.hpp"
#include <cassert>
#include <thread>
using namespace zarc;
struct Peer : Provider {
    std::array<Message,64> seen{};
    std::size_t n{};
    std::uint64_t time{};
    bool bad{}, live{};
    Execution* monitor{};
    bool configure(std::uint32_t, std::uint64_t) noexcept override { return !bad; }
    bool initialize() noexcept override { live=true; return !bad; }
    bool receive(const Message& m) noexcept override {
        if (!live || m.time!=time || n==seen.size()) return false;
        seen[n++]=m; return true;
    }
    bool step(std::uint64_t t) noexcept override { if (monitor && (!monitor->health().busy || monitor->advance(t)!=Result::conflict)) return false; if (bad || !live || t<=time) return false; time=t; return true; }
    bool reset() noexcept override { n=0; time=0; return !bad; }
    bool shutdown() noexcept override { live=false; n=0; time=0; return !bad; }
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
    b.bad=true; assert(startup.start()==Result::fault && !startup.available(1));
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
}
