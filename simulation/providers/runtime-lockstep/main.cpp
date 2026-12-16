/* SPDX-License-Identifier: Apache-2.0 */
// Clock-only candidate, real isolated Renode/SIL Kit SDKs, no physical bus.
#include "zarc/execution.hpp"
#include "renode_api.h"
#include "silkit/SilKit.hpp"
#include "silkit/experimental/participant/ParticipantExtensions.hpp"
#include <array>
#include <atomic>
#include <chrono>
#include <future>
#include <cstdio>
#include <iostream>
using namespace std::chrono_literals;
using namespace SilKit::Services::Orchestration;
namespace {
constexpr std::uint64_t quantum=50000000;
constexpr std::size_t count=10;
bool ok(renode_error_t* error) noexcept {
    if (!error) return true;
    std::fprintf(stderr,"Renode: %s\n",error->message?error->message:"API error");
    renode_free_error(error); return false;
}
class RenodeClock final : public zarc::Provider {
    renode_t* handle_{};
    std::uint64_t acknowledged_{};
public:
    std::uint32_t capabilities() const noexcept override { return zarc::cap_step; }
    ~RenodeClock() override { if (handle_) shutdown(); }
    bool configure(std::uint32_t id,std::uint64_t resources) noexcept override {
        return id==1 && resources==1 && !handle_ && ok(renode_connect("3344",&handle_));
    }
    bool read(std::uint64_t& time) noexcept {
        renode_time_t now=0;
        if (!handle_ || !ok(renode_get_current_time(handle_,&now))) return false;
        time=renode_time_to_time_unit(now,TU_NANOSECONDS); return true;
    }
    bool initialize() noexcept override {
        return read(acknowledged_) && acknowledged_==0;
    }
    bool step(std::uint64_t target) noexcept override {
        std::uint64_t actual=0;
        renode_time_t interval=0;
        if (!read(actual) || actual!=acknowledged_ || target<=actual ||
            !ok(renode_create_time(target-actual,TU_NANOSECONDS,&interval)) ||
            !ok(renode_run_for(handle_,interval)) || !read(actual) || actual!=target) return false;
        acknowledged_=actual; return true;
    }
    // This selected profile has no runtime reset or message transport mapping.
    bool receive(const zarc::Message&) noexcept override { return false; }
    bool reset() noexcept override { return false; }
    bool shutdown() noexcept override {
        if (!handle_) return true;
        return ok(renode_disconnect(&handle_));
    }
};
}
int main() {
    try {
        RenodeClock emulator;
        zarc::Execution runtime({1,1,1,true});
        if (runtime.set_policy({zarc::cap_step,false,false})!=zarc::Result::ok) return 1;
        if (runtime.add(1,1,emulator)!=zarc::Result::ok || runtime.start()!=zarc::Result::ok) return 1;
        auto cfg=SilKit::Config::ParticipantConfigurationFromString("{}");
        auto controller=SilKit::CreateParticipant(cfg,"ZarcRuntimeController","silkit://127.0.0.1:8501");
        auto bridge=SilKit::CreateParticipant(cfg,"ZarcRuntimeBridge","silkit://127.0.0.1:8501");
        auto peer=SilKit::CreateParticipant(cfg,"ZarcRuntimePeer","silkit://127.0.0.1:8501");
        auto* sys=SilKit::Experimental::Participant::CreateSystemController(controller.get());
        auto* bl=bridge->CreateLifecycleService({OperationMode::Coordinated});
        auto* pl=peer->CreateLifecycleService({OperationMode::Coordinated});
        auto* bt=bl->CreateTimeSyncService(); auto* pt=pl->CreateTimeSyncService();
        std::atomic<std::size_t> completed{0};
        std::atomic<bool> violation{false};
        std::array<std::uint64_t,count> bridge_grants{},peer_grants{};
        std::size_t peers=0;
        bt->SetSimulationStepHandler([&](auto now,auto duration){
            auto ns=now.count();
            const auto index=completed.load();
            if (violation || ns<0 || duration!=50ms ||
                static_cast<std::uint64_t>(ns)!=index*quantum) {
                violation=true; bl->Stop("invalid runtime grant"); return;
            }
            if (index==count) { bl->Stop("runtime clock campaign completed"); return; }
            const auto target=(index+1)*quantum;
            const auto before=runtime.health();
            if (index>count || before.time!=static_cast<std::uint64_t>(ns) ||
                runtime.seal(1,before.epoch,target)!=zarc::Result::ok ||
                runtime.advance(target)!=zarc::Result::ok || runtime.health().time!=target) {
                violation=true; bl->Stop("runtime grant refused"); return;
            }
            bridge_grants[index]=target;
            completed.store(index+1);
        },50ms);
        pt->SetSimulationStepHandler([&](auto now,auto duration){
            const auto ns=now.count();
            if (ns<0 || duration!=50ms || static_cast<std::uint64_t>(ns)!=peers*quantum ||
                completed.load()<peers) { violation=true; return; }
            if (peers==count) return;
            peer_grants[peers++]=static_cast<std::uint64_t>(ns);
        },50ms);
        sys->SetWorkflowConfiguration({{"ZarcRuntimeBridge","ZarcRuntimePeer"}});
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
        std::uint64_t final_clock=0;
        const auto h=runtime.health();
        const bool valid=as==ParticipantState::Shutdown && bs==ParticipantState::Shutdown &&
            !violation && completed.load()==count && peers==count && h.grants==count &&
            h.time==count*quantum && emulator.read(final_clock) && final_clock==h.time;
        const bool stopped=runtime.shutdown()==zarc::Result::ok;
        if (!valid || !stopped) return 1;
        for (std::size_t i=0;i<count;++i) {
            if (bridge_grants[i]!=(i+1)*quantum || peer_grants[i]!=i*quantum) return 1;
            std::cout<<"ZARC-RUNTIME-GRANT "<<i<<" "<<peer_grants[i]<<" "<<bridge_grants[i]<<"\n";
        }
        std::cout<<"ZARC-RUNTIME-LOCKSTEP PASS\n";
        return 0;
    } catch (const std::exception& e) { std::cerr<<e.what()<<"\n"; return 1; }
}
