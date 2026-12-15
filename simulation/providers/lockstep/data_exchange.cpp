// SPDX-License-Identifier: Apache-2.0
// Bounded classic-CAN virtual experiment; no physical bus or transport admission.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <future>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <stdexcept>
#include <string>
#include <vector>
#include "renode_api.h"
#include "silkit/SilKit.hpp"
#include "silkit/experimental/participant/ParticipantExtensions.hpp"

using namespace std::chrono_literals;
using namespace SilKit::Services::Orchestration;
using namespace SilKit::Services::PubSub;

constexpr uint64_t step_ns = 50000000;
constexpr int count = 10;
const std::vector<uint8_t> request_bytes{0x03, 0x21, 0x12, 0x34, 0x56, 0x78};
const std::vector<uint8_t> response_bytes{0x03, 0x22, 0x34, 0x56, 0x78, 0x00};

static void check(renode_error_t* error)
{
    if (!error) return;
    std::string message = error->message ? error->message : "Renode API error";
    renode_free_error(error);
    throw std::runtime_error(message);
}

struct Frame {
    uint64_t stamp;
    std::vector<uint8_t> wire;
};

class Inbox {
public:
    void put(Frame frame)
    {
        std::lock_guard<std::mutex> guard(lock);
        if (frames.size() >= 16) { overflow = true; return; }
        frames.push_back(std::move(frame));
    }
    // Same-grant reception can precede this participant's step. Retain it
    // until the following grant; only the past is deterministic.
    std::vector<Frame> take_before(uint64_t boundary)
    {
        std::lock_guard<std::mutex> guard(lock);
        if (overflow) throw std::runtime_error("bounded inbox overflow");
        std::vector<Frame> result;
        auto it = frames.begin();
        while (it != frames.end()) {
            if (it->stamp < boundary) {
                result.push_back(std::move(*it));
                it = frames.erase(it);
            } else {
                ++it;
            }
        }
        return result;
    }
    std::vector<Frame> take()
    {
        std::lock_guard<std::mutex> guard(lock);
        if (overflow) throw std::runtime_error("bounded inbox overflow");
        std::vector<Frame> result;
        result.swap(frames);
        return result;
    }
private:
    std::mutex lock;
    bool overflow = false;
    std::vector<Frame> frames;
};

struct NativeEvents {
    Inbox inbox;
    std::atomic<bool> invalid{false};
};

static void native_event(void* user, renode_can_event_data_t* event)
{
    auto& events = *static_cast<NativeEvents*>(user);
    // The test CAN bus contains only the native ECU and this external endpoint.
    // No exception may cross the C callback boundary.
    try {
        if (event->packet_id != 0x321 || event->packet_length != 4) {
            events.invalid = true;
            return;
        }
        Frame frame{renode_time_to_time_unit(event->time, TU_NANOSECONDS), {0x03, 0x21}};
        frame.wire.insert(frame.wire.end(), event->packet, event->packet + 4);
        events.inbox.put(std::move(frame));
    } catch (...) { events.invalid = true; }
}

class Emulator {
public:
    explicit Emulator(NativeEvents& events)
    {
        try {
            check(renode_connect("3345", &handle));
            check(renode_get_machine(handle, "h743-data", &machine));
            check(renode_get_can(machine, "external_client_bus", &can));
            check(renode_register_can_callback(can, &events, native_event));
        } catch (...) { close(); throw; }
    }
    ~Emulator() { close(); }
    Emulator(const Emulator&) = delete;
    Emulator& operator=(const Emulator&) = delete;
    uint64_t time_ns()
    {
        renode_time_t now = 0;
        check(renode_get_current_time(handle, &now));
        return renode_time_to_time_unit(now, TU_NANOSECONDS);
    }
    void advance()
    {
        renode_time_t duration = 0;
        check(renode_create_time(step_ns, TU_NANOSECONDS, &duration));
        check(renode_run_for(handle, duration));
    }
    void deliver(const std::vector<uint8_t>& wire)
    {
        if (wire != response_bytes) throw std::runtime_error("unexpected native response");
        std::vector<uint8_t> payload(wire.begin()+2, wire.end());
        check(renode_send_can_message(can, payload.data(), static_cast<int>(payload.size()), 0x322));
    }
private:
    void close()
    {
        if (handle) {
            auto* error = renode_disconnect(&handle);
            if (error) renode_free_error(error);
        }
        std::free(can); can = nullptr;
        std::free(machine); machine = nullptr;
    }
    renode_t* handle = nullptr;
    renode_machine_t* machine = nullptr;
    renode_can_t* can = nullptr;
};

static std::string hex_payload(const std::vector<uint8_t>& wire)
{
    static constexpr char hex[] = "0123456789abcdef";
    std::string value;
    for (size_t i = 2; i < wire.size(); ++i) {
        value += hex[wire[i] >> 4];
        value += hex[wire[i] & 15];
    }
    return value;
}

static void receive(Inbox& inbox, std::atomic<bool>& invalid, const DataMessageEvent& event)
{
    if (event.timestamp.count() < 0 || event.data.size() != 6) {
        invalid = true; return;
    }
    inbox.put({static_cast<uint64_t>(event.timestamp.count()),
               std::vector<uint8_t>(event.data.begin(), event.data.end())});
}

int main()
{
    try {
        NativeEvents native;
        Emulator emulator(native);
        if (emulator.time_ns() != 0) throw std::runtime_error("nonzero initial native clock");
        Inbox peer_inbox, bridge_inbox;
        std::atomic<bool> invalid{false};
        std::atomic<int> completed{-1};
        std::vector<uint64_t> grants, peer_grants;
        std::vector<Frame> native_requests, received_requests, received_responses;
        uint64_t request_grant = 0, peer_grant = 0, delivery_grant = 0;
        auto cfg = SilKit::Config::ParticipantConfigurationFromString("{}");
        auto controller = SilKit::CreateParticipant(cfg,"ZarcDataController","silkit://127.0.0.1:8501");
        auto bridge = SilKit::CreateParticipant(cfg,"ZarcDataRenode","silkit://127.0.0.1:8501");
        auto peer = SilKit::CreateParticipant(cfg,"ZarcDataPeer","silkit://127.0.0.1:8501");
        auto* sys = SilKit::Experimental::Participant::CreateSystemController(controller.get());
        auto* bl = bridge->CreateLifecycleService({OperationMode::Coordinated});
        auto* pl = peer->CreateLifecycleService({OperationMode::Coordinated});
        auto* bt = bl->CreateTimeSyncService();
        auto* pt = pl->CreateTimeSyncService();
        const PubSubSpec req{"zarc.lockstep.can.request","application/octet-stream"};
        const PubSubSpec resp{"zarc.lockstep.can.response","application/octet-stream"};
        auto* request_publisher = bridge->CreateDataPublisher("Request", req);
        auto* response_publisher = peer->CreateDataPublisher("Response", resp);
        peer->CreateDataSubscriber("Request",req,[&](auto*,const auto& event){
            receive(peer_inbox,invalid,event);
        });
        bridge->CreateDataSubscriber("Response",resp,[&](auto*,const auto& event){
            receive(bridge_inbox,invalid,event);
        });
        bt->SetSimulationStepHandler([&](auto now,auto duration){
            auto ns = now.count();
            if (ns < 0 || duration != 50ms || ns % step_ns != 0)
                throw std::runtime_error("bad bridge grant");
            auto index = static_cast<int>(ns/step_ns);
            if (index == count) {
                bl->Stop("bounded data campaign completed"); return;
            }
            if (index != static_cast<int>(grants.size()) || index < 0 || index >= count ||
                emulator.time_ns() != static_cast<uint64_t>(ns))
                throw std::runtime_error("native time or grant mismatch");
            for (const auto& frame : bridge_inbox.take_before(static_cast<uint64_t>(ns))) {
                // Consume only prior-grant messages, not same-step arrivals.
                if (frame.stamp + step_ns != static_cast<uint64_t>(ns) ||
                    frame.wire != response_bytes || !received_responses.empty() ||
                    native_requests.size() != 1)
                    throw std::runtime_error("response identity or grant mismatch");
                emulator.deliver(frame.wire);
                received_responses.push_back(frame);
                delivery_grant = ns;
            }
            emulator.advance();
            if (emulator.time_ns() != static_cast<uint64_t>(ns)+step_ns)
                throw std::runtime_error("incorrect native step");
            for (const auto& frame : native.inbox.take()) {
                if (frame.wire != request_bytes || !native_requests.empty() ||
                    frame.stamp < static_cast<uint64_t>(ns) ||
                    frame.stamp > static_cast<uint64_t>(ns)+step_ns)
                    throw std::runtime_error("unexpected native request or observation time");
                native_requests.push_back(frame);
                request_grant = ns;
                request_publisher->Publish(frame.wire);
            }
            grants.push_back(ns);
            completed.store(index);
        },50ms);
        pt->SetSimulationStepHandler([&](auto now,auto duration){
            auto ns = now.count();
            if (ns < 0 || duration != 50ms || ns % step_ns != 0) {
                invalid = true; return;
            }
            int index = static_cast<int>(ns/step_ns);
            if (index == count) return;
            if (index != static_cast<int>(peer_grants.size()) ||
                (index > 0 && completed.load() < index-1)) {
                invalid = true; return;
            }
            peer_grants.push_back(ns);
            for (const auto& frame : peer_inbox.take_before(static_cast<uint64_t>(ns))) {
                if (frame.stamp + step_ns != static_cast<uint64_t>(ns) ||
                    frame.wire != request_bytes || !received_requests.empty())
                    throw std::runtime_error("request identity or grant mismatch");
                received_requests.push_back(frame);
                peer_grant = ns;
                // Derive the actual reply from the received four bytes.
                std::vector<uint8_t> reply{0x03,0x22,frame.wire[3],frame.wire[4],frame.wire[5],0x00};
                response_publisher->Publish(reply);
            }
        },50ms);
        sys->SetWorkflowConfiguration({{"ZarcDataRenode","ZarcDataPeer"}});
        auto a=bl->StartLifecycle();
        auto b=pl->StartLifecycle();
        // One fixture wall-clock deadline for both lifecycle futures.
        // External campaign supervision remains necessary if SDK teardown stalls.
        const auto lifecycle_deadline=std::chrono::steady_clock::now()+60s;
        if (a.wait_until(lifecycle_deadline)!=std::future_status::ready ||
            b.wait_until(lifecycle_deadline)!=std::future_status::ready) {
            std::cerr<<"ZARC lifecycle completion timeout\n";
            return 1;
        }
        auto as=a.get(), bs=b.get();
        if (as != ParticipantState::Shutdown || bs != ParticipantState::Shutdown ||
            invalid || native.invalid || grants.size()!=count || peer_grants.size()!=count ||
            native_requests.size()!=1 || received_requests.size()!=1 || received_responses.size()!=1 ||
            !native.inbox.take().empty() || !peer_inbox.take().empty() || !bridge_inbox.take().empty() ||
            emulator.time_ns()!=count*step_ns ||
            received_requests[0].stamp != request_grant ||
            received_responses[0].stamp != peer_grant ||
            peer_grant != request_grant+step_ns || delivery_grant != peer_grant+step_ns)
            return 1;
        for (int i=0;i<count;i++) {
            if (grants[i] != i*step_ns || peer_grants[i]!=grants[i]) return 1;
            std::cout << "ZARC-DATA GRANT " << i << " " << grants[i] << " " << (i+1)*step_ns << " " << peer_grants[i] << "\n";
        }
        std::cout << "ZARC-DATA REQUEST " << native_requests[0].stamp << " " << request_grant << " " << peer_grant << " 321 " << hex_payload(native_requests[0].wire) << "\n";
        std::cout << "ZARC-DATA RESPONSE " << received_responses[0].stamp << " " << delivery_grant << " 322 " << hex_payload(received_responses[0].wire) << "\n";
        std::cout << "ZARC-DATA EXCHANGE PASS\n";
        return 0;
    } catch(const std::exception& e) { std::cerr << e.what() << "\n"; return 1; }
}
