/* SPDX-License-Identifier: Apache-2.0 */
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
    return zarc_fixture_link_begin_session(clock,7,1,0,0);
}
extern "C" enum zarc_result zarc_fixture_link_begin_session(std::uint32_t (*clock)(),std::uint32_t session,
                                                            std::uint16_t major,std::uint16_t low,std::uint16_t high) {
    if (!clock) return ZARC_INVALID;
    if (fixture.clock && zarc_fixture_link_poll()==ZARC_OK) return ZARC_CONFLICT;
    fixture.clock=clock;
    const auto result=link.connect(peer,{major,low,high},session);
    if (result!=ZARC_OK) fixture.clock=nullptr;
    return result;
}
extern "C" enum zarc_result zarc_fixture_link_poll(void) {
    if (!fixture.clock) return ZARC_UNAVAILABLE;
    const auto status=link.tick();
    if (status==ZARC_UNAVAILABLE) fixture.clock=nullptr;
    return status;
}
extern "C" std::uint64_t zarc_fixture_link_epoch(void) { return link.epoch(); }
extern "C" enum zarc_result zarc_fixture_link_heartbeat(std::uint64_t epoch) {
    return fixture.clock?link.heartbeat(peer,epoch):ZARC_UNAVAILABLE;
}
extern "C" enum zarc_result zarc_fixture_link_begin_snapshot(std::uint64_t epoch) {
    return fixture.clock?link.begin_snapshot(peer,epoch):ZARC_UNAVAILABLE;
}
extern "C" enum zarc_result zarc_fixture_link_snapshot(std::uint64_t epoch,std::uint64_t generation,std::uint32_t value) {
    return fixture.clock?link.snapshot(peer,epoch,{generation,value}):ZARC_UNAVAILABLE;
}
extern "C" enum zarc_result zarc_fixture_link_event(std::uint64_t epoch,std::uint64_t generation,std::uint32_t value) {
    return fixture.clock?link.event(peer,epoch,{generation,value}):ZARC_UNAVAILABLE;
}
extern "C" bool zarc_fixture_link_observe(std::uint64_t* generation,std::uint32_t* value) {
    zarc::LinkSession::Event event{};
    if (!generation || !value || !fixture.clock || !link.observe(event)) return false;
    *generation=event.generation; *value=event.value; return true;
}
extern "C" enum zarc_result zarc_fixture_link_request(const std::uint8_t* bytes,std::size_t n,bool* repeat,bool* known,zarc_result* outcome) {
    if (!fixture.clock || !repeat || !known || !outcome) return ZARC_INVALID;
    const auto receipt=link.request(peer,link.epoch(),bytes,n);
    *repeat=receipt.repeat; *known=receipt.completion_known; *outcome=receipt.handler_result;
    return receipt.admission;
}
extern "C" void zarc_fixture_link_end(void) {
    if (fixture.clock) {
        link.tick();
        link.disconnect(peer,link.epoch());
        fixture.clock=nullptr;
    }
}
extern "C" std::uint32_t zarc_fixture_link_handled(void) { return fixture.handled; }
extern "C" std::uint8_t zarc_fixture_link_value(void) { return fixture.value; }
