/* SPDX-License-Identifier: MIT */
#include "provider.hpp"
#include "../../../src/runtime/core/tests/test_check.h"
using namespace zarc;
static void run(const std::vector<std::string>& command) {
    QemuGuest guest(command,std::chrono::seconds(10));
    Execution e({1,4,1,true});
    ZARC_TEST_CHECK(e.add(1,1,guest)==Result::ok && e.start()==Result::ok);
    ZARC_TEST_CHECK(e.submit(1,1,{100,1,1,1,42,1})==Result::ok);
    ZARC_TEST_CHECK(e.seal(1,1,100)==Result::ok && e.advance(100)==Result::ok);
    ZARC_TEST_CHECK(e.health().time==100 && e.health().grants==1);
    const auto epoch=guest.link_epoch(),tx=guest.last_transaction();
    LinkSession::Outcome outcome{};
    ZARC_TEST_CHECK(guest.link_available() && guest.transaction_outcome(epoch,tx,outcome)==LinkSession::Status::ok && outcome.value==1);
    ZARC_TEST_CHECK(guest.receive({100,1,1,1,42,1}) && guest.last_transaction()==tx);
    ZARC_TEST_CHECK(!guest.receive({100,1,1,1,43,1}) && guest.last_transaction()==tx);
    std::uint32_t transformed=0;
    ZARC_TEST_CHECK(guest.observe_transformed({100,1,1,1,42,1},transformed) && transformed==42u*256u);
    ZARC_TEST_CHECK(!guest.observe_transformed({100,2,1,1,42,1},transformed));
    ZARC_TEST_CHECK(!guest.observe_transformed({100,1,1,1,99,1},transformed));
    ZARC_TEST_CHECK(guest.transaction_outcome(epoch,tx,outcome)==LinkSession::Status::unknown);
    ZARC_TEST_CHECK(e.reset()==Result::ok && e.health().epoch==2);
    ZARC_TEST_CHECK(guest.link_epoch()!=epoch && !guest.observe_transformed({100,1,1,1,42,1},transformed));
    ZARC_TEST_CHECK(guest.transaction_outcome(epoch,tx,outcome)==LinkSession::Status::unavailable);
    ZARC_TEST_CHECK(e.submit(1,1,{100,1,1,1,43,1})==Result::invalid);
    ZARC_TEST_CHECK(e.submit(1,1,{100,1,1,1,43,2})==Result::ok);
    ZARC_TEST_CHECK(e.seal(1,2,100)==Result::ok && e.advance(100)==Result::ok);
    ZARC_TEST_CHECK(e.shutdown()==Result::ok && !guest.link_available());
}
static void run_pair(const std::vector<std::string>& command) {
    QemuGuest a(command,std::chrono::seconds(10)),b(command,std::chrono::seconds(10));
    Execution e({2,4,3,true});
    const std::uint32_t dependency=1;
    ZARC_TEST_CHECK(e.add(2,2,b,&dependency,1,2)==Result::ok);
    ZARC_TEST_CHECK(e.add(1,1,a,nullptr,0,2)==Result::ok && e.start()==Result::ok);
    ZARC_TEST_CHECK(e.submit(2,2,{20,1,2,1,21,1})==Result::ok);
    ZARC_TEST_CHECK(e.submit(1,1,{20,1,1,2,11,1})==Result::ok);
    ZARC_TEST_CHECK(e.submit(1,1,{10,2,1,2,12,1})==Result::ok);
    ZARC_TEST_CHECK(e.seal(1,1,20)==Result::ok && e.advance(20)==Result::unavailable);
    ZARC_TEST_CHECK(e.seal(2,1,20)==Result::ok && e.advance(20)==Result::ok);
    const auto h=e.health(); ZARC_TEST_CHECK(h.grants==2 && h.time==20 && h.high_water==3 && h.queued==0);
    ZARC_TEST_CHECK(e.reset()==Result::ok && e.health().epoch==2);
    ZARC_TEST_CHECK(e.submit(2,2,{10,1,2,1,31,2})==Result::ok);
    ZARC_TEST_CHECK(e.seal(1,2,10)==Result::ok && e.seal(2,2,10)==Result::ok && e.advance(10)==Result::ok);
    ZARC_TEST_CHECK(e.shutdown()==Result::ok);
}
// Independent guest restart must not advance, stop or reset its peer.
static void run_independent_lifecycle(const std::vector<std::string>& command) {
    QemuGuest a(command,std::chrono::seconds(10)),b(command,std::chrono::seconds(10));
    ZARC_TEST_CHECK(a.configure(1,1) && b.configure(2,2));
    ZARC_TEST_CHECK(a.initialize() && b.initialize());
    const auto a_epoch=a.link_epoch(),b_epoch=b.link_epoch();
    ZARC_TEST_CHECK(a.step(10) && b.step(10));
    const Message retained{10,1,1,2,42,1};
    ZARC_TEST_CHECK(b.receive(retained));
    std::uint32_t value=0;
    ZARC_TEST_CHECK(b.observe_transformed(retained,value) && value==10752u);
    ZARC_TEST_CHECK(a.reset() && a.link_epoch()!=a_epoch && b.link_epoch()==b_epoch);
    ZARC_TEST_CHECK(b.observe_transformed(retained,value) && value==10752u);
    ZARC_TEST_CHECK(a.step(1) && b.step(20));
    ZARC_TEST_CHECK(a.shutdown() && !a.link_available() && b.link_available());
    ZARC_TEST_CHECK(b.step(30) && b.shutdown());
}
int main(int argc,char** argv) {
    if (argc==4 && std::string(argv[1])=="--qemu") { const auto command=QemuGuest::cortex_m3(argv[2],argv[3]); run(command); run_pair(command); run_independent_lifecycle(command); return 0; }
    if (argc!=2) return 2;
    run({argv[1]}); run_pair({argv[1]}); run_independent_lifecycle({argv[1]});
    QemuGuest bad({argv[1],"bad"}); Execution e({1,2,1});
    ZARC_TEST_CHECK(e.add(1,1,bad)==Result::ok && e.start()==Result::ok);
    ZARC_TEST_CHECK(e.advance(100)==Result::fault && e.health().time==0 && !bad.link_available());
    ZARC_TEST_CHECK(e.shutdown()==Result::ok);
    QemuGuest missing({"/nonexistent-zarc-executable"}); Execution other({1,2,1});
    ZARC_TEST_CHECK(other.add(1,1,missing)==Result::ok && other.start()==Result::fault);
    ZARC_TEST_CHECK(other.shutdown()==Result::ok);
    QemuGuest hang({argv[1],"hang"},std::chrono::milliseconds(500)); Execution blocked({1,2,1});
    ZARC_TEST_CHECK(blocked.add(1,1,hang)==Result::ok && blocked.start()==Result::ok);
    const auto start=std::chrono::steady_clock::now();
    ZARC_TEST_CHECK(blocked.advance(100)==Result::fault && blocked.health().time==0 && !hang.link_available());
    ZARC_TEST_CHECK(std::chrono::steady_clock::now()-start<std::chrono::seconds(2));
    ZARC_TEST_CHECK(blocked.shutdown()==Result::fault && blocked.shutdown()==Result::ok);
    ProcessBudget budget{64u*1024u*1024u,1024u*1024u,2,32,4096};
    QemuGuest limited({argv[1],"limits"},std::chrono::seconds(2),budget);
    Execution allocated({1,2,1});
    ZARC_TEST_CHECK(allocated.add(1,1,limited)==Result::ok && allocated.start()==Result::ok);
    ZARC_TEST_CHECK(allocated.advance(1)==Result::ok && allocated.shutdown()==Result::ok);
    const auto usage=limited.usage(); ZARC_TEST_CHECK(usage.valid && usage.max_rss_kib>0);
    budget.cpu_seconds=1;
    QemuGuest cpu({argv[1],"cpu"},std::chrono::seconds(3),budget);
    Execution bounded({1,2,1});
    ZARC_TEST_CHECK(bounded.add(1,1,cpu)==Result::ok && bounded.start()==Result::ok);
    ZARC_TEST_CHECK(bounded.advance(1)==Result::fault && bounded.health().time==0);
    ZARC_TEST_CHECK(bounded.shutdown()==Result::fault && bounded.shutdown()==Result::ok);
    const auto consumed=cpu.usage(); ZARC_TEST_CHECK(consumed.valid && WIFSIGNALED(consumed.wait_status));
    ZARC_TEST_CHECK(consumed.user_us+consumed.system_us>=500000);
    QemuGuest idle({argv[1]},std::chrono::seconds(2),{},1000);
    ZARC_TEST_CHECK(idle.configure(1,1) && idle.initialize());
    const auto old=idle.link_epoch();
    std::this_thread::sleep_for(std::chrono::milliseconds(1100));
    ZARC_TEST_CHECK(!idle.link_available() && !idle.step(1));
    ZARC_TEST_CHECK(idle.shutdown() && idle.initialize() && idle.link_epoch()!=old && idle.step(1) && idle.shutdown());
    ProcessBudget invalid{}; invalid.address_bytes=1;
    QemuGuest denied({argv[1]},std::chrono::seconds(1),invalid);
    Execution bad_budget({1,2,1});
    ZARC_TEST_CHECK(bad_budget.add(1,1,denied)==Result::ok && bad_budget.start()==Result::fault);
    ZARC_TEST_CHECK(bad_budget.shutdown()==Result::ok);
}
