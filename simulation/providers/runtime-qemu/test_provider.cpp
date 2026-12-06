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
    assert(e.reset()==Result::ok && e.health().epoch==2);
    assert(e.submit(1,1,{100,1,1,1,43,1})==Result::invalid);
    assert(e.submit(1,1,{100,1,1,1,43,2})==Result::ok);
    assert(e.seal(1,2,100)==Result::ok && e.advance(100)==Result::ok);
    assert(e.shutdown()==Result::ok);
}
int main(int argc,char** argv) {
    if (argc==4 && std::string(argv[1])=="--qemu") { run(QemuGuest::cortex_m3(argv[2],argv[3])); return 0; }
    if (argc!=2) return 2;
    run({argv[1]});
    QemuGuest bad({argv[1],"bad"}); Execution e({1,2,1});
    assert(e.add(1,1,bad)==Result::ok && e.start()==Result::ok);
    assert(e.advance(100)==Result::fault && e.health().time==0);
    assert(e.shutdown()==Result::ok);
    QemuGuest missing({"/nonexistent-zarc-executable"}); Execution other({1,2,1});
    assert(other.add(1,1,missing)==Result::ok && other.start()==Result::fault);
    assert(other.shutdown()==Result::ok);
    QemuGuest hang({argv[1],"hang"},std::chrono::milliseconds(500)); Execution blocked({1,2,1});
    assert(blocked.add(1,1,hang)==Result::ok && blocked.start()==Result::ok);
    const auto start=std::chrono::steady_clock::now();
    assert(blocked.advance(100)==Result::fault && blocked.health().time==0);
    assert(std::chrono::steady_clock::now()-start<std::chrono::seconds(2));
    assert(blocked.shutdown()==Result::fault && blocked.shutdown()==Result::ok);
}
