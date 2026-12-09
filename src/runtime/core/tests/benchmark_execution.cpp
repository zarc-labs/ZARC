/* SPDX-License-Identifier: MIT */
#include "zarc/execution.hpp"
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <vector>

using namespace zarc;

#define ZARC_STRINGIFY_IMPL(x) #x
#define ZARC_STRINGIFY(x) ZARC_STRINGIFY_IMPL(x)

#ifndef ZARC_BENCHMARK_REVISION
#define ZARC_BENCHMARK_REVISION "NOT RECORDED"
#endif
#ifndef ZARC_BENCHMARK_BUILD_TYPE
#define ZARC_BENCHMARK_BUILD_TYPE "NOT RECORDED"
#endif

struct Peer : Provider {
    std::uint32_t capabilities() const noexcept override { return cap_all; }
    bool configure(std::uint32_t,std::uint64_t) noexcept override { return true; }
    bool initialize() noexcept override { return true; }
    bool receive(const Message&) noexcept override { return true; }
    bool step(std::uint64_t) noexcept override { return true; }
    bool reset() noexcept override { return true; }
    bool shutdown() noexcept override { return true; }
};

namespace {

constexpr std::uint64_t iterations = 100000;
constexpr std::uint64_t warmup = 1000;

const char *compiler_identity()
{
#if defined(__clang__)
    return "clang " __clang_version__;
#elif defined(_MSC_VER)
    return "msvc " ZARC_STRINGIFY(_MSC_VER);
#elif defined(__GNUC__)
    return "gcc " __VERSION__;
#else
    return "unrecorded compiler";
#endif
}

/* One sample is a full measurement run; the caller keeps samples separate so the
 * report can show variability instead of a single aggregate number. */
double run_sample(Execution &e, std::uint64_t &cursor, bool &ok)
{
    const auto start = std::chrono::steady_clock::now();
    for (std::uint64_t i = 0; i < iterations; ++i) {
        const std::uint64_t id = ++cursor;
        if (e.submit(1, 1, {id, id, 1, 1, 0}) != Result::ok || e.advance(id) != Result::ok) {
            ok = false;
            return 0;
        }
    }
    const auto elapsed = std::chrono::steady_clock::now() - start;
    return std::chrono::duration<double, std::nano>(elapsed).count() / double(iterations);
}

}

int main(int argc, char **argv)
{
    const unsigned samples = argc > 1 ? static_cast<unsigned>(std::strtoul(argv[1], nullptr, 10)) : 5u;
    if (samples == 0) return 1;
    Peer peer;
    Execution e({1, 64, 1});
    if (e.add(1, 1, peer) != Result::ok || e.start() != Result::ok) return 1;
    std::uint64_t cursor = 0;
    bool ok = true;
    for (std::uint64_t i = 0; i < warmup && ok; ++i) {
        const std::uint64_t id = ++cursor;
        if (e.submit(1, 1, {id, id, 1, 1, 0}) != Result::ok || e.advance(id) != Result::ok) ok = false;
    }
    std::vector<double> observed;
    observed.reserve(samples);
    for (unsigned s = 0; s < samples && ok; ++s) observed.push_back(run_sample(e, cursor, ok));
    if (!ok) return 2;
    std::sort(observed.begin(), observed.end());
    const auto health = e.health();
    const std::uint64_t expected_grants = warmup + iterations * samples;
    if (health.grants != expected_grants) {
        std::cerr << "grant accounting mismatch: " << health.grants << " != " << expected_grants << '\n';
        return 4;
    }
    if (health.high_water == 0 || health.high_water > 64) {
        std::cerr << "queue high-water outside the reached capacity: " << health.high_water << '\n';
        return 5;
    }
    const double median = observed[observed.size() / 2];
    std::cout << "revision=" << ZARC_BENCHMARK_REVISION
              << " build_type=" << ZARC_BENCHMARK_BUILD_TYPE
              << " compiler=" << compiler_identity()
              << " object_bytes=" << sizeof(e)
              << " samples=" << samples
              << " iterations_per_sample=" << iterations
              << " warmup_iterations=" << warmup
              << " grants=" << health.grants
              << " queue_high_water=" << health.high_water
              << " ns_per_submit_grant_min=" << observed.front()
              << " median=" << median
              << " max=" << observed.back()
              << " spread=" << (observed.back() - observed.front()) << '\n';
    return e.shutdown() == Result::ok ? 0 : 3;
}
