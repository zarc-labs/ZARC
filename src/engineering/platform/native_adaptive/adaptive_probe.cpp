// SPDX-License-Identifier: Apache-2.0
// Original client of the generated AUTOSAR CAPI HelloWorld service.
#include <ara/core/initialization.h>
#include <ara/exec/execution_client.h>
#include <hello/world/cm/servicehelloworld_proxy.h>
#include <chrono>
#include <csignal>
#include <fstream>
#include <string>
#include <thread>

using namespace std::chrono_literals;
namespace {
volatile std::sig_atomic_t terminating = 0;
void stop(int) { terminating = 1; }

int exchange() {
    ara::exec::ExecutionClient execution;
    if (!execution.ReportExecutionState(ara::exec::ExecutionState::kRunning).HasValue()) return 2;
    using Proxy = hello::world::cm::proxy::ServiceHelloWorldProxy;
    const ara::core::InstanceSpecifier instance{"clientd/client/helloworld_RPort"};
    const auto deadline = std::chrono::steady_clock::now() + 30s;
    while (!terminating && std::chrono::steady_clock::now() < deadline) {
        auto discovered = Proxy::FindService(instance);
        if (!discovered.HasValue()) return 3;
        const auto& handles = discovered.Value();
        if (handles.size() > 1) return 4;
        if (handles.empty()) { std::this_thread::sleep_for(100ms); continue; }
        auto created = Proxy::Create(handles.front());
        if (!created.HasValue()) return 5;
        auto& proxy = created.Value();
        std::string capture = "ZARC_ADAPTIVE_RUNNING " ZARC_NATIVE_NONCE "\n";
        for (int i = 0; i < 3; ++i) {
            if (terminating) return 6;
            const std::string request = std::string("ZARC-") + ZARC_NATIVE_NONCE + "-" + std::to_string(i);
            auto response = proxy.EchoMethod(request.c_str());
            if (response.wait_for(5s) != ara::core::future_status::ready) return 7;
            auto result = response.GetResult();
            if (!result.HasValue()) return 8;
            const auto& echo = result.Value().echo;
            const std::string expected = " From service iSOFT for CAPI:" + request;
            if (std::string(echo.data(), echo.size()) != expected) return 9;
            capture += "ZARC_ADAPTIVE_ECHO " + request + "\n";
        }
        // Open only after all native results passed. The runner provides a new path.
        std::ofstream out(ZARC_NATIVE_CAPTURE);
        out << capture << "ZARC_ADAPTIVE_COMPLETE\n";
        out.close();
        if (!out) return 10;
        // Remain under the execution manager until the configured machine is stopped.
        while (!terminating) std::this_thread::sleep_for(100ms);
        return 0;
    }
    return 11;
}
}

int main() {
    if (std::signal(SIGTERM, stop) == SIG_ERR || std::signal(SIGINT, stop) == SIG_ERR) return 1;
    if (!ara::core::Initialize()) return 1;
    int status = 12;
    try { status = exchange(); } catch (...) { status = 12; }
    if (!ara::core::Deinitialize()) return 13;
    return status;
}
