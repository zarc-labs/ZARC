/* SPDX-License-Identifier: MIT */
#include "receiver_link.h"
#include "zarc/request_link.hpp"
namespace {
struct Fixture { std::uint32_t (*clock)()=nullptr; std::uint32_t handled=0; std::uint8_t value=0; } fixture;
constexpr zarc::RequestLink::Peer peer{1,11}; // predeclared isolated fixture context
std::uint32_t clock_ms(void* context) noexcept { return static_cast<Fixture*>(context)->clock(); }
bool authorize(void*,const zarc_request& request) noexcept { return request.method==1 && request.value<=100; }
zarc_result handle(void* context,const zarc_request& request) noexcept {
    auto& local=*static_cast<Fixture*>(context);
    if (local.handled==UINT32_MAX) return ZARC_UNAVAILABLE;
    local.value=request.value; ++local.handled; return ZARC_OK;
}
// Existing eight-record fixture, 10 s validity, 15 s receiver wait.
// This fixed peer profile is not a negotiated production CAN security protocol.
zarc::RequestLink link({1,ZARC_EVENT_CAPACITY,1,10000,15000},{1,0,0},&fixture,clock_ms,authorize,handle);
}
extern "C" enum zarc_result zarc_fixture_link_begin(std::uint32_t (*clock)()) {
    if (!clock || fixture.clock) return ZARC_CONFLICT;
    fixture.clock=clock;
    auto result=link.connect(peer,{1,0,0},7);
    if (result!=ZARC_OK) fixture.clock=nullptr;
    return result;
}
extern "C" enum zarc_result zarc_fixture_link_request(const std::uint8_t* bytes,std::size_t n,bool* repeat,bool* known,zarc_result* outcome) {
    if (!fixture.clock || !repeat || !known || !outcome) return ZARC_INVALID;
    const auto receipt=link.request(peer,link.epoch(),bytes,n);
    *repeat=receipt.repeat; *known=receipt.completion_known; *outcome=receipt.handler_result;
    return receipt.admission;
}
extern "C" void zarc_fixture_link_end(void) {
    if (fixture.clock) { link.tick(); link.disconnect(peer,link.epoch()); }
}
extern "C" std::uint32_t zarc_fixture_link_handled(void) { return fixture.handled; }
extern "C" std::uint8_t zarc_fixture_link_value(void) { return fixture.value; }
