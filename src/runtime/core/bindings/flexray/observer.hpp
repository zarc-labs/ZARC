/* SPDX-License-Identifier: Apache-2.0 */
#pragma once
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <silkit/services/flexray/all.hpp>

namespace zarc::flexray {
namespace fr = SilKit::Services::Flexray;
using Time = std::chrono::nanoseconds;

struct Slot {
    std::uint16_t id;
    fr::FlexrayChannel channel;
    std::uint8_t base, repetition, bytes;
};
struct Observation {
    Time timestamp;
    std::uint8_t cycle, length;
    std::array<std::uint8_t,254> payload{};
};
enum class Result { accepted, unavailable, mismatch, stale };

// Single-owner host boundary. The caller serializes native callbacks.
// A provider event is not evidence of physical CRC or electrical timing.
class Observer {
public:
    Observer(Slot slot, Time maxAge) : slot_(slot), maxAge_(maxAge) {
        const auto r=slot.repetition;
        if(!slot.id||slot.id>2047||
           (slot.channel!=fr::FlexrayChannel::A&&slot.channel!=fr::FlexrayChannel::B)||
           !r||r>64||(r&(r-1u))||slot.base>=r||
           !slot.bytes||slot.bytes>254||(slot.bytes&1u)||maxAge.count()<=0)
            throw std::invalid_argument("invalid selected static slot");
    }
    void status(const fr::FlexrayPocStatusEvent& e) {
        if(e.timestamp.count()<0||e.timestamp<last_) return;
        last_=e.timestamp;
        const bool active=e.state==fr::FlexrayPocState::NormalActive&&!e.freeze&&!e.chiHaltRequest;
        if(!active||!active_) current_.reset();
        active_=active;
    }
    Result receive(const fr::FlexrayFrameEvent& e) {
        const auto& h=e.frame.header;
        if(e.timestamp.count()<0||e.timestamp<last_||
           (lastFrame_&&e.timestamp<=*lastFrame_)) return Result::stale;
        if(e.channel!=slot_.channel||h.frameId!=slot_.id||h.cycleCount>63||
           h.cycleCount%slot_.repetition!=slot_.base) return Result::mismatch;
        last_=e.timestamp;
        lastFrame_=e.timestamp;
        constexpr auto normal=static_cast<fr::FlexrayHeader::FlagMask>(fr::FlexrayHeader::Flag::NFIndicator);
        if(!active_||h.flags!=normal||h.payloadLength*2u!=slot_.bytes||
           e.frame.payload.size()!=slot_.bytes||h.headerCrc>0x7ff){
            current_.reset();
            return Result::unavailable;
        }
        Observation out{e.timestamp,h.cycleCount,slot_.bytes,{}};
        for(std::size_t i=0;i<slot_.bytes;++i) out.payload[i]=e.frame.payload.at(i);
        current_=out;
        return Result::accepted;
    }
    std::optional<Observation> latest(Time now) const {
        if(!active_||!current_||now<last_||now-current_->timestamp>=maxAge_) return {};
        return current_;
    }
private:
    Slot slot_;
    Time maxAge_,last_{0};
    std::optional<Time> lastFrame_;
    bool active_=false;
    std::optional<Observation> current_;
};
}
