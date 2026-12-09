/* SPDX-License-Identifier: MIT */
#include "observer.hpp"
#include <silkit/SilKit.hpp>
#include <silkit/experimental/participant/ParticipantExtensions.hpp>
#include <silkit/experimental/netsim/INetworkSimulator.hpp>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <future>
#include <iostream>
#include <memory>
#include <mutex>
#include <vector>

using namespace std::chrono_literals;
namespace fr=SilKit::Services::Flexray;
namespace net=SilKit::Experimental::NetworkSimulation;
namespace nf=net::Flexray;
namespace orch=SilKit::Services::Orchestration;
using zarc::flexray::Result;

class Controller final : public nf::ISimulatedFlexRayController {
public:
    void OnHostCommand(const nf::FlexrayHostCommand&) override {}
    void OnControllerConfig(const nf::FlexrayControllerConfig&) override {}
    void OnTxBufferConfigUpdate(const nf::FlexrayTxBufferConfigUpdate&) override {}
    void OnTxBufferUpdate(const nf::FlexrayTxBufferUpdate&) override {}
};

class Network final : public net::ISimulatedNetwork {
    std::mutex mutex_;
    Controller controller_;
    std::vector<net::ControllerDescriptor> targets_;
    std::shared_ptr<net::IEventProducer> producer_;
public:
    auto ProvideSimulatedController(net::ControllerDescriptor id) -> net::ISimulatedController* override {
        std::lock_guard<std::mutex> lock(mutex_);
        if(!targets_.empty()) throw std::runtime_error("one allocated FlexRay observer required");
        targets_.push_back(id);
        return &controller_;
    }
    void SimulatedControllerRemoved(net::ControllerDescriptor id) override {
        std::lock_guard<std::mutex> lock(mutex_);
        targets_.erase(std::remove(targets_.begin(),targets_.end(),id),targets_.end());
    }
    void SetEventProducer(std::unique_ptr<net::IEventProducer> p) override {
        std::lock_guard<std::mutex> lock(mutex_);
        producer_=std::move(p);
    }
    template<class Event> void emit(const Event& event) {
        std::vector<net::ControllerDescriptor> targets;
        std::shared_ptr<net::IEventProducer> producer;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            targets=targets_;
            producer=producer_;
        }
        if(!producer||targets.size()!=1) throw std::runtime_error("FlexRay fixture not connected");
        // Retain producer ownership across the unlocked callback boundary.
        static_cast<nf::IFlexRayEventProducer*>(producer.get())->Produce(event,SilKit::Util::ToSpan(targets));
    }
};

int main() {
    try {
        auto cfg=SilKit::Config::ParticipantConfigurationFromString("{}");
        auto supervisor=SilKit::CreateParticipant(cfg,"ZarcFlexSupervisor","silkit://127.0.0.1:8501");
        auto simulator=SilKit::CreateParticipant(cfg,"ZarcFlexSimulator","silkit://127.0.0.1:8501");
        auto receiver=SilKit::CreateParticipant(cfg,"ZarcFlexReceiver","silkit://127.0.0.1:8501");
        auto* sys=SilKit::Experimental::Participant::CreateSystemController(supervisor.get());
        auto* sl=simulator->CreateLifecycleService({orch::OperationMode::Coordinated});
        auto* rl=receiver->CreateLifecycleService({orch::OperationMode::Coordinated});
        auto* st=sl->CreateTimeSyncService();
        auto* rt=rl->CreateTimeSyncService();
        auto* ns=SilKit::Experimental::Participant::CreateNetworkSimulator(simulator.get());
        auto network=std::make_unique<Network>();
        auto* bus=network.get();
        ns->SimulateNetwork("ZarcSyntheticFlexRay",net::SimulatedNetworkType::FlexRay,std::move(network));
        auto* controller=receiver->CreateFlexrayController("Observer","ZarcSyntheticFlexRay");
        zarc::flexray::Observer observer({40,fr::FlexrayChannel::A,0,2,26},3ms);
        std::mutex observationLock;
        std::atomic<unsigned> accepted{0},unavailable{0},mismatch{0};
        std::atomic<bool> violation{false},halted{false};
        controller->AddPocStatusHandler([&](auto*,const fr::FlexrayPocStatusEvent& e){
            std::lock_guard<std::mutex> lock(observationLock);
            observer.status(e);
            if(e.state==fr::FlexrayPocState::Halt){
                halted=true;
                if(observer.latest(e.timestamp)) violation=true;
            }
        });
        controller->AddFrameHandler([&](auto*,const fr::FlexrayFrameEvent& e){
            std::lock_guard<std::mutex> lock(observationLock);
            auto result=observer.receive(e);
            if(result==Result::accepted){
                ++accepted;
                auto value=observer.latest(e.timestamp);
                if(!value||value->payload[0]!=0x5a||value->length!=26) violation=true;
            }else if(result==Result::unavailable){
                ++unavailable;
                if(observer.latest(e.timestamp)) violation=true;
            }else if(result==Result::mismatch) ++mismatch;
            else violation=true;
        });
        ns->Start();
        // An event-level SIL Kit simulator fixture, not a physical controller.
        st->SetSimulationStepHandler([&](auto now,auto){
            if(now==1ms||now==6ms){
                fr::FlexrayPocStatusEvent status{};
                status.timestamp=now;
                status.state=now==1ms?fr::FlexrayPocState::NormalActive:fr::FlexrayPocState::Halt;
                bus->emit(status);
            }else if(now>=2ms&&now<=5ms){
                std::vector<std::uint8_t> data(26,0x5a);
                fr::FlexrayFrameEvent e{};
                e.timestamp=now;
                e.channel=now==4ms?fr::FlexrayChannel::B:fr::FlexrayChannel::A;
                e.frame.header.frameId=40;
                e.frame.header.cycleCount=now==5ms?4:2;
                e.frame.header.payloadLength=13;
                e.frame.header.flags=now==3ms?0:
                    static_cast<fr::FlexrayHeader::FlagMask>(fr::FlexrayHeader::Flag::NFIndicator);
                e.frame.payload=data;
                bus->emit(e);
            }else if(now==9ms) sl->Stop("bounded FlexRay fixture complete");
        },1ms);
        rt->SetSimulationStepHandler([](auto,auto){},1ms);
        sys->SetWorkflowConfiguration({{"ZarcFlexSimulator","ZarcFlexReceiver"}});
        auto a=sl->StartLifecycle();
        auto b=rl->StartLifecycle();
        // One fixture wall-clock deadline for both lifecycle futures.
        // External campaign supervision remains necessary if SDK teardown stalls.
        const auto lifecycle_deadline=std::chrono::steady_clock::now()+60s;
        if (a.wait_until(lifecycle_deadline)!=std::future_status::ready ||
            b.wait_until(lifecycle_deadline)!=std::future_status::ready) {
            std::cerr<<"ZARC lifecycle completion timeout\n";
            return 1;
        }
        auto ar=a.get(),br=b.get();
        if(ar!=orch::ParticipantState::Shutdown||br!=orch::ParticipantState::Shutdown||
           violation||!halted||accepted!=2||unavailable!=1||mismatch!=1) return 1;
        std::cout<<"ZARC FLEXRAY SILKIT STATIC EVENT PASS\n";
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
