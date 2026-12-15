/* SPDX-License-Identifier: Apache-2.0 */
// Selected isolated CAN scalar exchange; QEMU time is guest logical time only.
#include "zarc/execution_wire.hpp"
#include "../runtime-qemu/provider.hpp"
#include "renode_api.h"
#include "silkit/SilKit.hpp"
#include "silkit/experimental/participant/ParticipantExtensions.hpp"
#include <array>
#include <atomic>
#include <chrono>
#include <future>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <vector>
using namespace std::chrono_literals;
using namespace SilKit::Services::Orchestration;
using namespace SilKit::Services::PubSub;
namespace {
constexpr std::uint64_t quantum=50000000;
constexpr std::size_t grants=16;
constexpr std::uint32_t request_value=0x12345678, response_value=0x34567800;
using Wire=std::array<std::uint8_t,zarc::execution_wire_size>;
bool ok(renode_error_t* e) noexcept { if (!e) return true; renode_free_error(e); return false; }
struct Frame { std::uint64_t stamp{}; Wire wire{}; };
class Inbox {
    std::mutex mutex_; Frame frame_{}; bool present_{};
public:
    std::atomic<bool> invalid{false};
    void put(const DataMessageEvent& e) noexcept {
        std::lock_guard<std::mutex> lock(mutex_);
        if (present_ || e.timestamp.count()<0 || e.data.size()!=frame_.wire.size()) { invalid=true; return; }
        frame_.stamp=static_cast<std::uint64_t>(e.timestamp.count());
        for (std::size_t i=0;i<frame_.wire.size();++i) frame_.wire[i]=e.data[i];
        present_=true;
    }
    bool take_before(std::uint64_t now,Frame& out) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!present_ || frame_.stamp>=now) return false;
        out=frame_; present_=false; return true;
    }
    bool empty() { std::lock_guard<std::mutex> lock(mutex_); return !present_; }
};
class RenodeCan final : public zarc::Provider {
    renode_t* handle_{}; renode_machine_t* machine_{}; renode_can_t* can_{};
    std::uint64_t time_{}; std::mutex inbox_;
    std::uint64_t native_stamp_{}; std::uint32_t value_{}; bool pending_{};
    std::atomic<bool> invalid_{false};
    static void event(void* user,renode_can_event_data_t* e) noexcept {
        auto& self=*static_cast<RenodeCan*>(user);
        std::lock_guard<std::mutex> lock(self.inbox_);
        if (!e || e->packet_id!=0x321 || e->packet_length!=4 || self.pending_) { self.invalid_=true; return; }
        self.native_stamp_=renode_time_to_time_unit(e->time,TU_NANOSECONDS);
        self.value_=0;
        for (unsigned i=0;i<4;++i) self.value_=(self.value_<<8)|e->packet[i];
        self.pending_=true;
    }
    bool read(std::uint64_t& t) noexcept {
        renode_time_t now=0;
        if (!handle_ || !ok(renode_get_current_time(handle_,&now))) return false;
        t=renode_time_to_time_unit(now,TU_NANOSECONDS); return true;
    }
public:
    std::uint32_t capabilities() const noexcept override { return zarc::cap_step|zarc::cap_message; }
    ~RenodeCan() override { shutdown(); }
    bool configure(std::uint32_t id,std::uint64_t resource) noexcept override {
        return id==1 && resource==1 && !handle_ && ok(renode_connect("3345",&handle_)) &&
            ok(renode_get_machine(handle_,"h743-data",&machine_)) &&
            ok(renode_get_can(machine_,"external_client_bus",&can_)) &&
            ok(renode_register_can_callback(can_,this,event));
    }
    bool initialize() noexcept override { return read(time_) && time_==0; }
    bool step(std::uint64_t target) noexcept override {
        std::uint64_t actual=0; renode_time_t interval=0;
        if (!read(actual) || actual!=time_ || target<=actual ||
            !ok(renode_create_time(target-actual,TU_NANOSECONDS,&interval)) ||
            !ok(renode_run_for(handle_,interval)) || !read(actual) || actual!=target || invalid_) return false;
        time_=target; return true;
    }
    bool receive(const zarc::Message& m) noexcept override {
        if (!can_ || m.time!=time_ || m.source!=2 || m.destination!=1 || m.value!=response_value || delivered) return false;
        std::array<std::uint8_t,4> bytes{};
        for (unsigned i=0;i<4;++i) bytes[i]=static_cast<std::uint8_t>(m.value>>(24-8*i));
        if (!ok(renode_send_can_message(can_,bytes.data(),static_cast<int>(bytes.size()),0x322))) return false;
        delivered=true; delivery_time=m.time; return true;
    }
    bool reset() noexcept override { return false; }
    bool shutdown() noexcept override {
        if (handle_ && !ok(renode_disconnect(&handle_))) return false;
        std::free(can_); can_=nullptr; std::free(machine_); machine_=nullptr; return true;
    }
    bool take(std::uint64_t& stamp,std::uint32_t& value) {
        std::lock_guard<std::mutex> lock(inbox_);
        if (!pending_) return false;
        stamp=native_stamp_; value=value_; pending_=false; return true;
    }
    bool invalid() const noexcept { return invalid_; }
    bool delivered{}; std::uint64_t delivery_time{};
};
}
int main(int argc,char** argv) {
    if (argc!=3) return 2;
    try {
        RenodeCan renode;
        zarc::QemuGuest qemu(zarc::QemuGuest::cortex_m3(argv[1],argv[2]),10s);
        zarc::Execution runtime({2,4,3,true});
        if (runtime.set_policy({zarc::cap_step|zarc::cap_message,true,true})!=zarc::Result::ok ||
            runtime.add(1,1,renode,nullptr,0,2)!=zarc::Result::ok ||
            runtime.add(2,2,qemu,nullptr,0,2)!=zarc::Result::ok ||
            runtime.allow_route(1,2,1)!=zarc::Result::ok || runtime.allow_route(2,1,2)!=zarc::Result::ok ||
            runtime.start()!=zarc::Result::ok) return 1;
        auto cfg=SilKit::Config::ParticipantConfigurationFromString("{}");
        auto controller=SilKit::CreateParticipant(cfg,"ZarcCombinedController","silkit://127.0.0.1:8501");
        auto bridge=SilKit::CreateParticipant(cfg,"ZarcCombinedBridge","silkit://127.0.0.1:8501");
        auto peer=SilKit::CreateParticipant(cfg,"ZarcCombinedPeer","silkit://127.0.0.1:8501");
        auto* sys=SilKit::Experimental::Participant::CreateSystemController(controller.get());
        auto* bl=bridge->CreateLifecycleService({OperationMode::Coordinated});
        auto* pl=peer->CreateLifecycleService({OperationMode::Coordinated});
        auto* bt=bl->CreateTimeSyncService(); auto* pt=pl->CreateTimeSyncService();
        const PubSubSpec req{"zarc.runtime.request","application/octet-stream"}, relay{"zarc.runtime.relay","application/octet-stream"};
        auto* publisher=bridge->CreateDataPublisher("Request",req);
        auto* forward=peer->CreateDataPublisher("Relay",relay);
        Inbox at_peer,at_bridge;
        peer->CreateDataSubscriber("Request",req,[&](auto*,const auto& event){at_peer.put(event);});
        bridge->CreateDataSubscriber("Relay",relay,[&](auto*,const auto& event){at_bridge.put(event);});
        std::atomic<std::size_t> completed{0}; std::atomic<bool> violation{false};
        std::size_t peer_count=0; bool published=false,relayed=false,transformed=false;
        std::uint64_t capture_time=0,request_grant=0,relay_grant=0,response_grant=0;
        Wire expected{};
        bt->SetSimulationStepHandler([&](auto now,auto duration){
            try {
                const auto i=completed.load(); const auto t=static_cast<std::uint64_t>(now.count());
                if (violation || now.count()<0 || duration!=50ms || t!=i*quantum ||
                    at_peer.invalid || at_bridge.invalid || renode.invalid()) throw 1;
                if (i==grants) { bl->Stop("selected common runtime campaign complete"); return; }
                const auto target=t+quantum; const auto epoch=runtime.health().epoch;
                Frame incoming{}; zarc::Message message{}; bool received=false;
                if (at_bridge.take_before(t,incoming)) {
                    if (!published || transformed || incoming.stamp+quantum!=t || incoming.wire!=expected ||
                        !zarc::decode_message(incoming.wire.data(),incoming.wire.size(),message) || message.time!=target ||
                        runtime.submit(1,1,message)!=zarc::Result::ok) throw 1;
                    received=true; relay_grant=t;
                }
                if (runtime.seal(1,epoch,target)!=zarc::Result::ok || runtime.seal(2,epoch,target)!=zarc::Result::ok ||
                    runtime.advance(target)!=zarc::Result::ok || runtime.health().time!=target) throw 1;
                if (received) {
                    std::uint32_t reply=0;
                    if (!qemu.observe_transformed(message,reply) || reply!=response_value ||
                        runtime.submit(2,2,{target+quantum,1,2,1,reply,epoch})!=zarc::Result::ok) throw 1;
                    transformed=true; response_grant=target+quantum;
                }
                std::uint64_t stamp=0; std::uint32_t value=0;
                if (renode.take(stamp,value)) {
                    if (published || stamp<t || stamp>target || value!=request_value || target+3*quantum>grants*quantum ||
                        !zarc::encode_message({target+2*quantum,1,1,2,value,epoch},expected.data(),expected.size())) throw 1;
                    capture_time=stamp; request_grant=t;
                    publisher->Publish(std::vector<std::uint8_t>(expected.begin(),expected.end())); published=true;
                }
                completed.store(i+1);
            } catch (...) { violation=true; bl->Stop("runtime boundary failed"); }
        },50ms);
        pt->SetSimulationStepHandler([&](auto now,auto duration){
            try {
                const auto t=static_cast<std::uint64_t>(now.count());
                if (now.count()<0 || duration!=50ms || t!=peer_count*quantum || completed.load()<peer_count) throw 1;
                if (peer_count==grants) return;
                ++peer_count; Frame frame{};
                if (at_peer.take_before(t,frame)) {
                    zarc::Message message{};
                    if (relayed || frame.stamp+quantum!=t || !zarc::decode_message(frame.wire.data(),frame.wire.size(),message) ||
                        message.source!=1 || message.destination!=2 || message.value!=request_value ||
                        message.time!=t+2*quantum) throw 1;
                    forward->Publish(std::vector<std::uint8_t>(frame.wire.begin(),frame.wire.end())); relayed=true;
                }
            } catch (...) { violation=true; }
        },50ms);
        sys->SetWorkflowConfiguration({{"ZarcCombinedBridge","ZarcCombinedPeer"}});
        auto a=bl->StartLifecycle(); auto b=pl->StartLifecycle();
        // One fixture wall-clock deadline for both lifecycle futures.
        // External campaign supervision remains necessary if SDK teardown stalls.
        const auto lifecycle_deadline=std::chrono::steady_clock::now()+60s;
        if (a.wait_until(lifecycle_deadline)!=std::future_status::ready ||
            b.wait_until(lifecycle_deadline)!=std::future_status::ready) {
            std::cerr<<"ZARC lifecycle completion timeout\n";
            return 1;
        }
        const auto as=a.get(),bs=b.get();
        const auto h=runtime.health();
        const bool valid=as==ParticipantState::Shutdown && bs==ParticipantState::Shutdown && !violation &&
            completed.load()==grants && peer_count==grants && h.grants==grants && h.time==grants*quantum &&
            !h.queued && published && relayed && transformed && renode.delivered && !renode.invalid() &&
            !at_peer.invalid && !at_bridge.invalid && at_peer.empty() && at_bridge.empty() &&
            relay_grant==request_grant+2*quantum && response_grant==relay_grant+2*quantum &&
            renode.delivery_time==response_grant;
        const bool stopped=runtime.shutdown()==zarc::Result::ok;
        if (!valid || !stopped) return 1;
        std::cout<<"ZARC-COMBINED "<<capture_time<<" "<<request_grant<<" "<<relay_grant<<" "<<response_grant<<"\n";
        std::cout<<"ZARC-COMBINED PASS\n"; return 0;
    } catch (const std::exception& e) { std::cerr<<e.what()<<"\n"; return 1; }
}
