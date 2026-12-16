/* SPDX-License-Identifier: Apache-2.0 */
#include <CommonAPI/CommonAPI.hpp>
#include <v1/zarc/protocol/FixtureProxy.hpp>
#include <v1/zarc/protocol/FixtureStubDefault.hpp>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <memory>
#include <string>
#include <thread>

namespace {
using namespace std::chrono_literals;
using v1::zarc::protocol::FixtureProxy;
using v1::zarc::protocol::FixtureStubDefault;
class Stub final : public FixtureStubDefault {
public:
    std::atomic<unsigned> handled{0};
    void echo(const std::shared_ptr<CommonAPI::ClientId>, std::uint32_t value,
              echoReply_t reply) override {
        reply(value);
        handled.fetch_add(1, std::memory_order_relaxed);
    }
};
constexpr auto domain="local";
constexpr auto instance="zarc.Fixture";
int provider(const std::shared_ptr<CommonAPI::Runtime>& runtime) {
    auto stub=std::make_shared<Stub>();
    const auto deadline=std::chrono::steady_clock::now()+15s;
    while(!runtime->registerService(domain,instance,stub,"zarc-server")){
        if(std::chrono::steady_clock::now()>=deadline) return 2;
        std::this_thread::sleep_for(50ms);
    }
    std::cout<<"ZARC_COMMONAPI_READY"<<std::endl;
    while(stub->handled.load(std::memory_order_relaxed)<3){
        if(std::chrono::steady_clock::now()>=deadline) break;
        std::this_thread::sleep_for(20ms);
    }
    const bool reached=stub->handled.load(std::memory_order_relaxed)>=3;
    if(reached) std::this_thread::sleep_for(500ms);
    if(!runtime->unregisterService(domain,Stub::StubInterface::getInterface(),instance)) return 4;
    if(!reached || stub->handled.load(std::memory_order_relaxed)!=3) return 3;
    std::cout<<"ZARC_COMMONAPI_PROVIDER_PASS"<<std::endl;
    return 0;
}
int consumer(const std::shared_ptr<CommonAPI::Runtime>& runtime) {
    auto proxy=runtime->buildProxy<FixtureProxy>(domain,instance,"zarc-client");
    if(!proxy) return 5;
    const auto deadline=std::chrono::steady_clock::now()+10s;
    while(!proxy->isAvailable()){
        if(std::chrono::steady_clock::now()>=deadline) return 6;
        std::this_thread::sleep_for(20ms);
    }
    for(std::uint32_t value: {0u,42u,UINT32_MAX}){
        CommonAPI::CallStatus status{};
        CommonAPI::CallInfo info(1000);
        std::uint32_t response=0;
        proxy->echo(value,status,response,&info);
        if(status!=CommonAPI::CallStatus::SUCCESS||response!=value) return 7;
    }
    std::cout<<"ZARC_COMMONAPI_CONSUMER_PASS"<<std::endl;
    return 0;
}
}
int main(int argc,char** argv){
    if(argc!=2) return 1;
    const std::string role=argv[1];
    if(role!="provider"&&role!="consumer") return 1;
    CommonAPI::Runtime::setProperty("LibraryBase","ZarcProtocolFixture");
    auto runtime=CommonAPI::Runtime::get();
    if(!runtime||runtime->getDefaultBinding()!="someip") return 8;
    return role=="provider"?provider(runtime):consumer(runtime);
}
