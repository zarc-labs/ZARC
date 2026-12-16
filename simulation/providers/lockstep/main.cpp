// SPDX-License-Identifier: Apache-2.0
// Test-only adapter: advances an isolated Renode emulator, no physical bus.
#include <atomic>
#include <chrono>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include "renode_api.h"
#include "silkit/SilKit.hpp"
#include "silkit/experimental/participant/ParticipantExtensions.hpp"

using namespace std::chrono_literals;
using namespace SilKit::Services::Orchestration;

static void check(renode_error_t* err)
{
    if (!err) return;
    std::string message=err->message?err->message:"Renode API error";
    renode_free_error(err);
    throw std::runtime_error(message);
}
class Emulator {
public:
    explicit Emulator(const char* port) { check(renode_connect(port,&handle)); }
    ~Emulator() { if (handle) { auto* e=renode_disconnect(&handle); if(e) renode_free_error(e); } }
    Emulator(const Emulator&)=delete;
    Emulator& operator=(const Emulator&)=delete;
    uint64_t time_ns() {
        renode_time_t now=0;
        check(renode_get_current_time(handle,&now));
        return renode_time_to_time_unit(now,TU_NANOSECONDS);
    }
    void advance(uint64_t ns) {
        renode_time_t step=0;
        check(renode_create_time(ns,TU_NANOSECONDS,&step));
        check(renode_run_for(handle,step));
    }
private:
    renode_t* handle=nullptr;
};

int main()
{
    constexpr auto step=50ms;
    constexpr int count=10;
    constexpr uint64_t step_ns=50000000;
    try {
        Emulator emulator("3344");
        const auto origin=emulator.time_ns();
        if (origin!=0) throw std::runtime_error("emulator not at initial clock");
        auto cfg=SilKit::Config::ParticipantConfigurationFromString("{}");
        auto controller=SilKit::CreateParticipant(cfg,"ZarcClockController","silkit://127.0.0.1:8501");
        auto bridge=SilKit::CreateParticipant(cfg,"ZarcRenode","silkit://127.0.0.1:8501");
        auto peer=SilKit::CreateParticipant(cfg,"ZarcPeer","silkit://127.0.0.1:8501");
        auto* sys=SilKit::Experimental::Participant::CreateSystemController(controller.get());
        auto* bl=bridge->CreateLifecycleService({OperationMode::Coordinated});
        auto* pl=peer->CreateLifecycleService({OperationMode::Coordinated});
        auto* bt=bl->CreateTimeSyncService();
        auto* pt=pl->CreateTimeSyncService();
        std::atomic<int> completed{-1};
        std::atomic<bool> violation{false};
        std::vector<uint64_t> grants,observations,peer_grants;
        bt->SetSimulationStepHandler([&](auto now,auto duration){
            const auto ns=now.count();
            if (ns<0 || duration!=step || ns%step_ns!=0)
                throw std::runtime_error("invalid SIL Kit grant");
            int index=static_cast<int>(ns/step_ns);
            if (index==count) {
                bl->Stop("bounded Renode grant campaign completed");return;
            }
            if (index!=static_cast<int>(grants.size()) || index<0 || index>=count)
                throw std::runtime_error("non-contiguous grant");
            uint64_t expected=origin+static_cast<uint64_t>(ns);
            if(emulator.time_ns()!=expected) throw std::runtime_error("Renode clock ahead or behind grant");
            emulator.advance(step_ns);
            uint64_t after=emulator.time_ns();
            if(after!=expected+step_ns) throw std::runtime_error("Renode did not complete exact virtual step");
            grants.push_back(ns);observations.push_back(after);
            completed.store(index);
        },step);
        pt->SetSimulationStepHandler([&](auto now,auto duration){
            const auto ns=now.count();
            if (ns<0 || duration!=step || ns%step_ns!=0) {violation=true;return;}
            auto index=static_cast<int>(ns/step_ns);
            if(index>0 && completed.load()<index-1) violation=true;
            peer_grants.push_back(static_cast<uint64_t>(ns));
        },step);
        sys->SetWorkflowConfiguration({{"ZarcRenode","ZarcPeer"}});
        auto a=bl->StartLifecycle();
        auto b=pl->StartLifecycle();
        auto as=a.get(),bs=b.get();
        if(as!=ParticipantState::Shutdown || bs!=ParticipantState::Shutdown ||
           violation || grants.size()!=count || observations.size()!=count ||
           peer_grants.size()<count || peer_grants.size()>count+1 ||
           emulator.time_ns()!=count*step_ns) return 1;
        // Shutdown may deliver one terminal grant without advancing Renode.
        if(peer_grants.size()==count+1 && peer_grants.back()!=count*step_ns) return 1;
        for(int i=0;i<count;i++) {
            if(grants[i]!=i*step_ns || peer_grants[i]!=grants[i] ||
               observations[i]!=(i+1)*step_ns) return 1;
            std::cout<<"ZARC-LOCKSTEP "<<i<<" "<<grants[i]<<" "<<observations[i]<<" "<<peer_grants[i]<<"\n";
        }
        std::cout<<"ZARC-LOCKSTEP CLOCK PASS\n";
        return 0;
    } catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
}
