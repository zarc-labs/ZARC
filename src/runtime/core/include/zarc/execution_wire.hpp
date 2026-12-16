/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_EXECUTION_WIRE_HPP
#define ZARC_EXECUTION_WIRE_HPP
#include "zarc/execution.hpp"
namespace zarc {
// Candidate host envelope v1: little-endian, fixed-width unsigned scalar.
// Not a published ICD, general codec, or proof of sender identity.
inline constexpr std::size_t execution_wire_size=40;
inline bool encode_message(const Message& m, std::uint8_t* out, std::size_t n) noexcept {
    if (!out || n!=execution_wire_size || !m.epoch || !m.time || !m.sequence ||
        !m.source || !m.destination) return false;
    out[0]=1; out[1]=0; out[2]=0; out[3]=0;
    const auto put=[&](std::size_t offset, std::uint64_t v, unsigned bytes) {
        for (unsigned i=0;i<bytes;++i) out[offset+i]=static_cast<std::uint8_t>(v>>(8*i));
    };
    put(4,m.epoch,8); put(12,m.time,8); put(20,m.sequence,8);
    put(28,m.source,4); put(32,m.destination,4); put(36,m.value,4);
    return true;
}
inline bool decode_message(const std::uint8_t* in, std::size_t n, Message& out) noexcept {
    if (!in || n!=execution_wire_size || in[0]!=1 || in[1] || in[2] || in[3]) return false;
    const auto get=[&](std::size_t offset, unsigned bytes) {
        std::uint64_t v=0;
        for (unsigned i=0;i<bytes;++i) v|=std::uint64_t(in[offset+i])<<(8*i);
        return v;
    };
    Message m{get(12,8),get(20,8),static_cast<std::uint32_t>(get(28,4)),
        static_cast<std::uint32_t>(get(32,4)),static_cast<std::uint32_t>(get(36,4)),get(4,8)};
    if (!m.epoch || !m.time || !m.sequence || !m.source || !m.destination) return false;
    out=m; return true;
}
inline Result submit_wire(Execution& e, std::uint32_t bound_source, std::uint64_t resource,
                          const std::uint8_t* in, std::size_t n) {
    Message m{};
    if (!decode_message(in,n,m)) return Result::invalid;
    return e.submit(bound_source,resource,m);
}
} // namespace zarc
#endif
