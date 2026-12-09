/* SPDX-License-Identifier: MIT */
#include "zarc/execution.hpp"
#include <chrono>
#include <iostream>
using namespace zarc;
struct Peer : Provider {
    std::uint32_t capabilities() const noexcept override { return cap_all; }
    bool configure(std::uint32_t,std::uint64_t) noexcept override { return true; }
    bool initialize() noexcept override { return true; }
    bool receive(const Message&) noexcept override { return true; }
    bool step(std::uint64_t) noexcept override { return true; }
    bool reset() noexcept override { return true; }
    bool shutdown() noexcept override { return true; }
};
int main() {
    Peer peer; Execution e({1,64,1});
    if (e.add(1,1,peer)!=Result::ok || e.start()!=Result::ok) return 1;
    constexpr std::uint64_t count=100000;
    const auto start=std::chrono::steady_clock::now();
    for (std::uint64_t i=1;i<=count;++i)
        if (e.submit(1,1,{i,i,1,1,0})!=Result::ok || e.advance(i)!=Result::ok) return 2;
    const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-start).count();
    const auto health=e.health();
    if (health.grants!=count || health.high_water!=1 || health.queued!=0 || health.time!=count)
        return 4;
    std::cout << "object_bytes=" << sizeof(e) << " grants=" << health.grants
              << " queue_high_water=" << health.high_water << " elapsed_ns=" << ns
              << " ns_per_submit_grant=" << double(ns)/count << '\n';
    return e.shutdown()==Result::ok ? 0 : 3;
}
