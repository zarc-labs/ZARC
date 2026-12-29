/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/ipc.h"
#include <limits.h>

_Static_assert((ZARC_IPC_CAPACITY & (ZARC_IPC_CAPACITY - 1u)) == 0, "power of two required");
_Static_assert(UINT_MAX >= 65535u, "unsigned index too narrow");

bool zarc_ipc_init(struct zarc_ipc *c)
{
    if (!c) return false;
    atomic_init(&c->write_index, 0u);
    atomic_init(&c->read_index, 0u);
    return atomic_is_lock_free(&c->write_index) && atomic_is_lock_free(&c->read_index);
}

enum zarc_result zarc_ipc_send(struct zarc_ipc *c, const struct zarc_request *r)
{
    uint8_t wire[ZARC_WIRE_SIZE];
    unsigned w, read;
    if (!c || !r) return ZARC_INVALID;
    if (zarc_encode(r, wire, sizeof wire) != ZARC_OK) return ZARC_INVALID;
    w = atomic_load_explicit(&c->write_index, memory_order_relaxed);
    read = atomic_load_explicit(&c->read_index, memory_order_acquire);
    if ((unsigned)(w - read) >= ZARC_IPC_CAPACITY) return ZARC_FULL;
    for (unsigned i = 0; i < ZARC_WIRE_SIZE; ++i)
        c->frames[w & (ZARC_IPC_CAPACITY - 1u)][i] = wire[i];
    atomic_store_explicit(&c->write_index, w + 1u, memory_order_release);
    return ZARC_OK;
}

enum zarc_result zarc_ipc_receive(struct zarc_ipc *c, struct zarc_request *r)
{
    unsigned read, w;
    enum zarc_result result;
    if (!c || !r) return ZARC_INVALID;
    read = atomic_load_explicit(&c->read_index, memory_order_relaxed);
    w = atomic_load_explicit(&c->write_index, memory_order_acquire);
    if (read == w) return ZARC_UNAVAILABLE;
    result = zarc_decode(c->frames[read & (ZARC_IPC_CAPACITY - 1u)], ZARC_WIRE_SIZE, r);
    atomic_store_explicit(&c->read_index, read + 1u, memory_order_release);
    return result;
}
