/* SPDX-License-Identifier: MIT */
#include "zarc/execution.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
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
static int measure(std::int64_t& elapsed) {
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
    elapsed=ns;
    std::cout << "object_bytes=" << sizeof(e) << " grants=" << health.grants
              << " queue_high_water=" << health.high_water << " elapsed_ns=" << ns
              << " ns_per_submit_grant=" << double(ns)/count << '\n';
    return e.shutdown()==Result::ok ? 0 : 3;
}

// Fresh runtime per repetition. Keep individual observations and report the
// median and range, not a single sample or a target timing guarantee.
int main() {
    constexpr std::size_t repetitions=5;
    std::array<std::int64_t,repetitions> samples{};
    std::cout<<"benchmark_repetitions="<<repetitions
             <<" compiler="<<
#if defined(__clang__)
                "clang "<<__clang_version__
#elif defined(__GNUC__)
                "gcc "<<__VERSION__
#elif defined(_MSC_VER)
                "msvc "<<_MSC_VER
#else
                "unknown"
#endif
             <<" cplusplus="<<__cplusplus<<" pointer_bytes="<<sizeof(void*)
#ifdef NDEBUG
             <<" assertions=disabled"
#else
             <<" assertions=enabled"
#endif
             <<" revision_and_environment=external_runner_metadata\n";
    for (auto& sample:samples) {
        const int result=measure(sample);
        if (result) return result;
    }
    std::sort(samples.begin(),samples.end());
    std::cout<<"min_elapsed_ns="<<samples.front()
             <<" median_elapsed_ns="<<samples[repetitions/2]
             <<" max_elapsed_ns="<<samples.back()<<'\n';
    return 0;
}
