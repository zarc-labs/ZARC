/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/execution.hpp"
#include "zarc/native_profile.h"
#include <ctime>
#if ZARC_PROFILE_ENABLED
#include <fstream>
#endif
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
#if ZARC_PROFILE_ENABLED
static std::uint64_t profile_tick() {
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count());
}
static bool collect(zarc_native_profile& p,std::ofstream& sink) {
    while (const auto* row=zarc_profile_peek(&p)) {
        // Canonical 28-byte little-endian record, no native padding.
        unsigned char bytes[28]{};
        const std::uint64_t words[]={row->ordinal,row->begin,row->end,row->tag};
        for (unsigned j=0;j<4;++j)
            for (unsigned i=0;i<(j==3?4u:8u);++i)
                bytes[8*j+i]=static_cast<unsigned char>(words[j]>>(8*i));
        if (!sink.write(reinterpret_cast<const char*>(bytes),sizeof bytes)) return false;
        if (zarc_profile_commit(&p,row->ordinal,sizeof bytes)!=ZARC_OK) return false;
    }
    return true;
}
#endif
static int measure(std::int64_t& elapsed
#if ZARC_PROFILE_ENABLED
    ,std::ofstream& sink
#endif
) {
    Peer peer; Execution e({1,64,1});
    if (e.add(1,1,peer)!=Result::ok || e.start()!=Result::ok) return 1;
    constexpr std::uint64_t count=100000;
    const auto cpu_start=std::clock();
    const auto start=std::chrono::steady_clock::now();
#if ZARC_PROFILE_ENABLED
    zarc_native_profile profile{};
#endif
    for (std::uint64_t i=1;i<=count;++i) {
#if ZARC_PROFILE_ENABLED
        if (zarc_profile_begin(&profile,1,profile_tick())!=ZARC_OK) return 5;
#endif
        if (e.submit(1,1,{i,i,1,1,0})!=Result::ok || e.advance(i)!=Result::ok) return 2;
#if ZARC_PROFILE_ENABLED
        if (zarc_profile_end(&profile,profile_tick())!=ZARC_OK) return 5;
        if (profile.count==ZARC_PROFILE_CAPACITY && !collect(profile,sink)) return 5;
#endif
    }
#if ZARC_PROFILE_ENABLED
    if (!collect(profile,sink) || !sink.flush() || profile.fault ||
        profile.collected!=count || profile.dropped) return 5;
#endif
    const auto cpu_end=std::clock();
    const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-start).count();
    const auto health=e.health();
    if (health.grants!=count || health.high_water!=1 || health.queued!=0 || health.time!=count)
        return 4;
    elapsed=ns;
    if (cpu_start==static_cast<std::clock_t>(-1) ||
        cpu_end==static_cast<std::clock_t>(-1) || cpu_end<cpu_start) return 6;
    std::cout<<"profile_enabled="<<ZARC_PROFILE_ENABLED
             <<" cpu_clock_ticks="<<(cpu_end-cpu_start)
             <<" cpu_ticks_per_second="<<CLOCKS_PER_SEC
#if ZARC_PROFILE_ENABLED
             <<" trace_storage_bytes="<<sizeof(profile)
             <<" collection_bytes="<<profile.bytes
#else
             <<" trace_storage_bytes=0 collection_bytes=0"
#endif
             <<'\n';
    std::cout << "object_bytes=" << sizeof(e) << " grants=" << health.grants
              << " queue_high_water=" << health.high_water << " elapsed_ns=" << ns
              << " ns_per_submit_grant=" << double(ns)/count << '\n';
    return e.shutdown()==Result::ok ? 0 : 3;
}

// Fresh runtime per repetition. Keep individual observations and report the
// median and range, not a single sample or a target timing guarantee.
int main(int argc,char** argv) {
#if ZARC_PROFILE_ENABLED
    if (argc!=2) { std::cerr<<"profile build requires a trace output path\n"; return 7; }
    std::ofstream sink(argv[1],std::ios::binary|std::ios::trunc);
    if (!sink) return 7;
#else
    (void)argv;
    if (argc!=1) return 7;
#endif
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
        const int result=measure(sample
#if ZARC_PROFILE_ENABLED
            ,sink
#endif
        );
        if (result) return result;
    }
    std::sort(samples.begin(),samples.end());
    std::cout<<"min_elapsed_ns="<<samples.front()
             <<" median_elapsed_ns="<<samples[repetitions/2]
             <<" max_elapsed_ns="<<samples.back()<<'\n';
    return 0;
}
