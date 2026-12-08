/* SPDX-License-Identifier: MIT */
#include "provider.hpp"
#include <cassert>
using namespace zarc;
static void run(const std::vector<std::string>& command) {
    QemuGuest guest(command,std::chrono::seconds(10));
    Execution e({1,4,1,true});
    assert(e.add(1,1,guest)==Result::ok && e.start()==Result::ok);
    assert(e.submit(1,1,{100,1,1,1,42,1})==Result::ok);
    assert(e.seal(1,1,100)==Result::ok && e.advance(100)==Result::ok);
    assert(e.health().time==100 && e.health().grants==1);
    const auto epoch=guest.link_epoch(),tx=guest.last_transaction();
    LinkSession::Outcome outcome{};
    assert(guest.link_available() && guest.transaction_outcome(epoch,tx,outcome)==LinkSession::Status::ok && outcome.value==1);
    assert(guest.receive({100,1,1,1,42,1}) && guest.last_transaction()==tx);
    assert(!guest.receive({100,1,1,1,43,1}) && guest.last_transaction()==tx);
    std::uint32_t transformed=0;
    assert(guest.observe_transformed({100,1,1,1,42,1},transformed) && transformed==42u*256u);
    assert(!guest.observe_transformed({100,2,1,1,42,1},transformed));
    assert(!guest.observe_transformed({100,1,1,1,99,1},transformed));
    assert(guest.transaction_outcome(epoch,tx,outcome)==LinkSession::Status::unknown);
    assert(e.reset()==Result::ok && e.health().epoch==2);
    assert(guest.link_epoch()!=epoch && !guest.observe_transformed({100,1,1,1,42,1},transformed));
    assert(guest.transaction_outcome(epoch,tx,outcome)==LinkSession::Status::unavailable);
    assert(e.submit(1,1,{100,1,1,1,43,1})==Result::invalid);
    assert(e.submit(1,1,{100,1,1,1,43,2})==Result::ok);
    assert(e.seal(1,2,100)==Result::ok && e.advance(100)==Result::ok);
    assert(e.shutdown()==Result::ok && !guest.link_available());
}
static void run_pair(const std::vector<std::string>& command) {
    QemuGuest a(command,std::chrono::seconds(10)),b(command,std::chrono::seconds(10));
    Execution e({2,4,3,true});
    const std::uint32_t dependency=1;
    assert(e.add(2,2,b,&dependency,1,2)==Result::ok);
    assert(e.add(1,1,a,nullptr,0,2)==Result::ok && e.start()==Result::ok);
    assert(e.submit(2,2,{20,1,2,1,21,1})==Result::ok);
    assert(e.submit(1,1,{20,1,1,2,11,1})==Result::ok);
    assert(e.submit(1,1,{10,2,1,2,12,1})==Result::ok);
    assert(e.seal(1,1,20)==Result::ok && e.advance(20)==Result::unavailable);
    assert(e.seal(2,1,20)==Result::ok && e.advance(20)==Result::ok);
    const auto h=e.health(); assert(h.grants==2 && h.time==20 && h.high_water==3 && h.queued==0);
    assert(e.reset()==Result::ok && e.health().epoch==2);
    assert(e.submit(2,2,{10,1,2,1,31,2})==Result::ok);
    assert(e.seal(1,2,10)==Result::ok && e.seal(2,2,10)==Result::ok && e.advance(10)==Result::ok);
    assert(e.shutdown()==Result::ok);
}
int main(int argc,char** argv) {
    if (argc==4 && std::string(argv[1])=="--qemu") { const auto command=QemuGuest::cortex_m3(argv[2],argv[3]); run(command); run_pair(command); return 0; }
    if (argc!=2) return 2;
    run({argv[1]}); run_pair({argv[1]});
    QemuGuest bad({argv[1],"bad"}); Execution e({1,2,1});
    assert(e.add(1,1,bad)==Result::ok && e.start()==Result::ok);
    assert(e.advance(100)==Result::fault && e.health().time==0 && !bad.link_available());
    assert(e.shutdown()==Result::ok);
    QemuGuest missing({"/nonexistent-zarc-executable"}); Execution other({1,2,1});
    assert(other.add(1,1,missing)==Result::ok && other.start()==Result::fault);
    assert(other.shutdown()==Result::ok);
    QemuGuest hang({argv[1],"hang"},std::chrono::milliseconds(500)); Execution blocked({1,2,1});
    assert(blocked.add(1,1,hang)==Result::ok && blocked.start()==Result::ok);
    const auto start=std::chrono::steady_clock::now();
    assert(blocked.advance(100)==Result::fault && blocked.health().time==0 && !hang.link_available());
    assert(std::chrono::steady_clock::now()-start<std::chrono::seconds(2));
    assert(blocked.shutdown()==Result::fault && blocked.shutdown()==Result::ok);
    ProcessBudget budget{64u*1024u*1024u,1024u*1024u,2,32,4096};
    QemuGuest limited({argv[1],"limits"},std::chrono::seconds(2),budget);
    Execution allocated({1,2,1});
    assert(allocated.add(1,1,limited)==Result::ok && allocated.start()==Result::ok);
    assert(allocated.advance(1)==Result::ok && allocated.shutdown()==Result::ok);
    const auto usage=limited.usage(); assert(usage.valid && usage.max_rss_kib>0);
    budget.cpu_seconds=1;
    QemuGuest cpu({argv[1],"cpu"},std::chrono::seconds(3),budget);
    Execution bounded({1,2,1});
    assert(bounded.add(1,1,cpu)==Result::ok && bounded.start()==Result::ok);
    assert(bounded.advance(1)==Result::fault && bounded.health().time==0);
    assert(bounded.shutdown()==Result::fault && bounded.shutdown()==Result::ok);
    const auto consumed=cpu.usage(); assert(consumed.valid && WIFSIGNALED(consumed.wait_status));
    assert(consumed.user_us+consumed.system_us>=500000);
    QemuGuest idle({argv[1]},std::chrono::seconds(2),{},1000);
    assert(idle.configure(1,1) && idle.initialize());
    const auto old=idle.link_epoch();
    std::this_thread::sleep_for(std::chrono::milliseconds(1100));
    assert(!idle.link_available() && !idle.step(1));
    assert(idle.shutdown() && idle.initialize() && idle.link_epoch()!=old && idle.step(1) && idle.shutdown());
    ProcessBudget invalid{}; invalid.address_bytes=1;
    QemuGuest denied({argv[1]},std::chrono::seconds(1),invalid);
    Execution bad_budget({1,2,1});
    assert(bad_budget.add(1,1,denied)==Result::ok && bad_budget.start()==Result::fault);
    assert(bad_budget.shutdown()==Result::ok);
}
