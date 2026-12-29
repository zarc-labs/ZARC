// SPDX-License-Identifier: Apache-2.0
// Selected native S-CORE/LoLa data bridge for the upstream SCRAMPLE service.
#include "datatype.h"
#include "assert_handler.h"
#include "score/mw/com/runtime.h"
#include <score/hash.hpp>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <string>
#include <thread>
#include <utility>
using namespace std::chrono_literals;
namespace mw = score::mw::com;

static std::size_t digest(const mw::MapApiLanesStamped& data) {
    std::size_t value = 64738U;
    for (const auto& lane : data.lanes) {
        const auto& ids = lane.successor_lanes;
        value = score::cpp::hash_bytes_fnv1a(ids.data(), sizeof(ids[0]) * ids.size(), value);
    }
    return value;
}

static int publish(const mw::InstanceSpecifier& instance) {
    auto made = mw::IpcBridgeSkeleton::Create(instance);
    if (!made.has_value()) return 2;
    auto& skeleton = made.value();
    if (!skeleton.OfferService().has_value()) return 3;
    int status = 0;
    for (std::uint32_t n = 0; n < 30; ++n) {
        auto slot = skeleton.map_api_lanes_stamped_.Allocate();
        if (!slot.has_value()) { status = 4; break; }
        auto sample = std::move(slot).value();
        *sample = mw::MapApiLanesStamped{};
        sample->x = n;
        for (auto& lane : sample->lanes) lane.successor_lanes.fill(n);
        sample->hash_value = digest(*sample);
        if (!skeleton.map_api_lanes_stamped_.Send(std::move(sample)).has_value()) { status = 4; break; }
        std::cout << "ZARC_SCORE_TX " << n << std::endl;
        std::this_thread::sleep_for(200ms);
    }
    skeleton.StopOfferService();
    return status;
}

static int receive(const mw::InstanceSpecifier& instance) {
    auto deadline = std::chrono::steady_clock::now() + 15s;
    while (std::chrono::steady_clock::now() < deadline) {
        auto found = mw::IpcBridgeProxy::FindService(instance);
        if (!found.has_value()) return 5;
        auto& handles = found.value();
        if (handles.size() > 1) return 6;
        if (handles.empty()) { std::this_thread::sleep_for(50ms); continue; }
        auto made = mw::IpcBridgeProxy::Create(std::move(handles.front()));
        if (!made.has_value()) return 7;
        auto& event = made.value().map_api_lanes_stamped_;
        if (!event.Subscribe(4U).has_value()) return 8;
        std::uint32_t last = 0;
        std::size_t count = 0;
        bool valid = true;
        while (count < 5 && valid && std::chrono::steady_clock::now() < deadline) {
            auto result = event.GetNewSamples([&](mw::SamplePtr<mw::MapApiLanesStamped> sample) noexcept {
                if (!sample.get() || sample->hash_value != digest(*sample) ||
                    (count && sample->x <= last)) { valid = false; return; }
                last = sample->x;
                ++count;
                std::cout << "ZARC_SCORE_RX " << last << std::endl;
            }, 1U);
            if (!result.has_value()) { valid = false; break; }
            std::this_thread::sleep_for(25ms);
        }
        event.Unsubscribe();
        return valid && count == 5 ? 0 : 8;
    }
    return 9;
}

int main(int argc, char** argv) {
    if (argc != 3) return 1;
    const std::string mode(argv[1]);
    if (mode != "send" && mode != "recv") return 1;
    mw::SetupAssertHandler();
    score::StringLiteral args[] = {"-service_instance_manifest", argv[2]};
    mw::runtime::InitializeRuntime(2, args);
    auto instance = mw::InstanceSpecifier::Create("score/MapApiLanesStamped");
    if (!instance.has_value()) return 1;
    return mode == "send" ? publish(instance.value()) : receive(instance.value());
}
