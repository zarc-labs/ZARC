// SPDX-License-Identifier: Apache-2.0
// Two coordinated participants; no claim that Renode is lockstep-coupled.
#include <atomic>
#include <chrono>
#include <iostream>
#include <thread>
#include <vector>
#include "silkit/SilKit.hpp"
#include "silkit/experimental/participant/ParticipantExtensions.hpp"

using namespace std::chrono_literals;
using namespace SilKit::Services::Orchestration;

int main()
{
    try {
        auto cfg=SilKit::Config::ParticipantConfigurationFromString("{}");
        auto controller=SilKit::CreateParticipant(cfg,"ZarcController","silkit://127.0.0.1:8501");
        auto fast=SilKit::CreateParticipant(cfg,"ZarcFast","silkit://127.0.0.1:8501");
        auto slow=SilKit::CreateParticipant(cfg,"ZarcSlow","silkit://127.0.0.1:8501");
        auto* sys=SilKit::Experimental::Participant::CreateSystemController(controller.get());
        auto* fl=fast->CreateLifecycleService({OperationMode::Coordinated});
        auto* sl=slow->CreateLifecycleService({OperationMode::Coordinated});
        auto* ft=fl->CreateTimeSyncService();
        auto* st=sl->CreateTimeSyncService();
        std::atomic<int> slow_completed{-1};
        std::atomic<bool> violation{false};
        std::vector<long long> fast_times, slow_times;
        ft->SetSimulationStepHandler([&](auto now,auto duration){
            auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(now).count();
            if (duration!=1ms || now!=std::chrono::milliseconds(ms) ||
                (ms>0 && slow_completed.load()<ms-1)) violation=true;
            fast_times.push_back(ms);
            if (ms>=12) fl->Stop("bounded grant probe completed");
        },1ms);
        st->SetSimulationStepHandler([&](auto now,auto duration){
            auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(now).count();
            if (duration!=1ms || now!=std::chrono::milliseconds(ms)) violation=true;
            slow_times.push_back(ms);
            std::this_thread::sleep_for(2ms);
            slow_completed.store(static_cast<int>(ms));
        },1ms);
        sys->SetWorkflowConfiguration({{"ZarcFast","ZarcSlow"}});
        auto f=fl->StartLifecycle();
        auto s=sl->StartLifecycle();
        auto fs=f.get(), ss=s.get();
        if (fs!=ParticipantState::Shutdown || ss!=ParticipantState::Shutdown ||
            violation || fast_times.size()!=13 || slow_times.size()<12 ||
            slow_times.size()>13) return 1;
        // The stopping participant sees the terminal grant; its peer may not.
        if (fast_times.back()!=12 || (slow_times.size()==13 && slow_times.back()!=12)) return 1;
        for (int i=0;i<12;i++) {
            if (fast_times[i]!=i || slow_times[i]!=i) return 1;
            std::cout<<"ZARC-TIME "<<i<<" "<<fast_times[i]<<" "<<slow_times[i]<<"\n";
        }
        std::cout<<"ZARC-TIME COORDINATED GRANTS PASS\n";
        return 0;
    } catch (const std::exception& e) { std::cerr<<e.what()<<"\n"; return 1; }
}
