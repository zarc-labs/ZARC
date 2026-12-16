/* SPDX-License-Identifier: Apache-2.0 */
/* Consumer translation unit for the installed package only.
 *
 * Proves the delivered SDK can actually be used against the C++ execution layer
 * that the host test project compiles and runs: the stable C binding is reached
 * through the exported Zarc::execution archive, and the header-only C++ wire
 * form is used straight from the installed include tree. Nothing here refers to
 * the source tree, so a header that installs but cannot be compiled or linked
 * fails this consumer instead of the audit.
 */
#include "zarc/execution_c.h"
#include "zarc/execution_wire.hpp"

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <new>

namespace {

int fail(const char *what) {
    std::fprintf(stderr, "installed SDK execution consumer FAIL: %s\n", what);
    return 1;
}

struct Peer {
    std::uint64_t time;
    std::uint32_t value;
    int live;
};

int peer_configure(void *, std::uint32_t id, std::uint64_t resource) {
    return !(id && resource);
}
int peer_initialize(void *p) {
    static_cast<Peer *>(p)->live = 1;
    return 0;
}
int peer_step(void *p, std::uint64_t t) {
    Peer *peer = static_cast<Peer *>(p);
    if (!peer->live || t <= peer->time) return 1;
    peer->time = t;
    return 0;
}
int peer_shutdown(void *p) {
    static_cast<Peer *>(p)->live = 0;
    return 0;
}

/* Caller-owned storage, sized and aligned from the installed library's own
 * answer rather than a guessed constant, so the consumer tracks the object
 * instead of breaking when it grows. */
struct Owned_storage {
    void *p = nullptr;
    std::align_val_t align{1};
    Owned_storage(std::size_t size, std::size_t alignment)
        : align(static_cast<std::align_val_t>(alignment)) {
        p = ::operator new(size, align, std::nothrow);
    }
    ~Owned_storage() {
        if (p) ::operator delete(p, align);
    }
    Owned_storage(const Owned_storage &) = delete;
    Owned_storage &operator=(const Owned_storage &) = delete;
};

}  // namespace

int main() {
    const std::size_t size = zarc_exec_size();
    const std::size_t alignment = zarc_exec_alignment();
    if (!size || !alignment || (alignment & (alignment - 1)))
        return fail("zarc_exec_size/zarc_exec_alignment implausible");
    Owned_storage storage(size, alignment);
    if (!storage.p) return fail("consumer allocation of engine storage failed");

    /* The exported archive must be linkable and drive a full lifecycle. */
    const zarc_exec_limits limits = {1, 2, 1, 0, 0};
    zarc_exec *engine = zarc_exec_create(storage.p, size, &limits);
    if (!engine) return fail("zarc_exec_create");
    Peer peer = {0, 0, 0};
    zarc_exec_callbacks callbacks = {ZARC_EXEC_ABI,
                                     ZARC_EXEC_CAP_ABSOLUTE_STEP,
                                     &peer,
                                     peer_configure,
                                     peer_initialize,
                                     nullptr,
                                     peer_step,
                                     nullptr,
                                     peer_shutdown};
    if (zarc_exec_set_policy(engine, ZARC_EXEC_CAP_ABSOLUTE_STEP, 0, 0) != ZARC_EXEC_OK)
        return fail("zarc_exec_set_policy");
    if (zarc_exec_register(engine, 1, 1, &callbacks, nullptr, 0, 1) != ZARC_EXEC_OK)
        return fail("zarc_exec_register");
    if (zarc_exec_start(engine) != ZARC_EXEC_OK) return fail("zarc_exec_start");
    if (zarc_exec_step(engine, 1) != ZARC_EXEC_OK) return fail("zarc_exec_step");

    /* The C ABI wire encoder and the header-only C++ wire form must agree on the
     * installed 40-byte envelope; this is the link-versus-header distinction. */
    const zarc_exec_message native = {1, 2, 3, 4, 5, 6};
    unsigned char c_wire[ZARC_EXEC_WIRE_SIZE];
    if (zarc_exec_encode(&native, c_wire, sizeof(c_wire)) != ZARC_EXEC_OK)
        return fail("zarc_exec_encode");
    const zarc::Message cpp_message{1, 2, 4, 5, 6, 3};
    unsigned char cpp_wire[zarc::execution_wire_size];
    if (!zarc::encode_message(cpp_message, cpp_wire, sizeof(cpp_wire)))
        return fail("zarc::encode_message");
    if (std::memcmp(c_wire, cpp_wire, sizeof(c_wire)) != 0)
        return fail("installed C and C++ wire encodings disagree");
    zarc::Message round_trip;
    if (!zarc::decode_message(cpp_wire, sizeof(cpp_wire), round_trip))
        return fail("zarc::decode_message");
    if (round_trip.time != native.time || round_trip.sequence != native.sequence ||
        round_trip.epoch != native.epoch || round_trip.source != native.source ||
        round_trip.destination != native.destination || round_trip.value != native.value)
        return fail("wire round trip lost a field");

    zarc_exec_health health = {};
    if (zarc_exec_health_read(engine, &health) != ZARC_EXEC_OK)
        return fail("zarc_exec_health_read");
    if (health.state != 1) return fail("engine not reported ready after start");
    if (zarc_exec_shutdown(engine) != ZARC_EXEC_OK) return fail("zarc_exec_shutdown");
    if (zarc_exec_destroy(engine) != ZARC_EXEC_OK) return fail("zarc_exec_destroy");

    std::printf("Installed SDK execution consumer PASS (%zu-byte engine object)\n", size);
    return 0;
}
