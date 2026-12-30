/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_DOMAIN_IPC_H
#define ZARC_DOMAIN_IPC_H
/* Single producer / single consumer in coherent shared memory. The owner
 * initializes once before releasing either domain. Both domains must use the
 * same ABI, byte order, atomic implementation and layout. Never reset live.
 * Non-coherent systems require a platform-specific transport instead. */
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define ZARC_IPC_CAPACITY 16u
#define ZARC_IPC_PAYLOAD 64u
#define ZARC_IPC_ABI 1u
#define ZARC_IPC_MAGIC UINT32_C(0x5a495043)
_Static_assert((ZARC_IPC_CAPACITY & (ZARC_IPC_CAPACITY-1u)) == 0, "power of two");
_Static_assert(sizeof(_Atomic uint32_t) == 4, "32-bit atomic ABI required");

struct zarc_ipc_frame {
    uint32_t topic, size;
    uint8_t data[ZARC_IPC_PAYLOAD];
};
struct zarc_ipc_channel {
    uint32_t abi, capacity, payload_size, epoch;
    _Atomic uint32_t ready;
    _Alignas(64) _Atomic uint32_t write_index;
    _Alignas(64) _Atomic uint32_t read_index;
    _Alignas(64) struct zarc_ipc_frame frames[ZARC_IPC_CAPACITY];
};
enum zarc_ipc_result { ZARC_IPC_OK, ZARC_IPC_EMPTY, ZARC_IPC_FULL,
    ZARC_IPC_INVALID, ZARC_IPC_INCOMPATIBLE };

/* Call only on exclusively owned, suitably aligned, quiescent storage. */
static inline enum zarc_ipc_result
zarc_ipc_init(struct zarc_ipc_channel *c, uint32_t epoch)
{
    if (!c || !epoch) return ZARC_IPC_INVALID;
    atomic_init(&c->ready, 0);
    atomic_init(&c->write_index, 0);
    atomic_init(&c->read_index, 0);
    if (!atomic_is_lock_free(&c->ready) || !atomic_is_lock_free(&c->write_index) ||
        !atomic_is_lock_free(&c->read_index)) return ZARC_IPC_INCOMPATIBLE;
    c->abi = ZARC_IPC_ABI;
    c->capacity = ZARC_IPC_CAPACITY;
    c->payload_size = ZARC_IPC_PAYLOAD;
    c->epoch = epoch;
    memset(c->frames, 0, sizeof c->frames);
    atomic_store_explicit(&c->ready, ZARC_IPC_MAGIC, memory_order_release);
    return ZARC_IPC_OK;
}
/* Storage must already be initialized as an atomic object by the owner. */
static inline enum zarc_ipc_result
zarc_ipc_attach(const struct zarc_ipc_channel *c, uint32_t epoch)
{
    if (!c || !epoch) return ZARC_IPC_INVALID;
    if (!atomic_is_lock_free(&c->ready) || !atomic_is_lock_free(&c->write_index) ||
        !atomic_is_lock_free(&c->read_index) ||
        atomic_load_explicit(&c->ready, memory_order_acquire) != ZARC_IPC_MAGIC ||
        c->abi != ZARC_IPC_ABI || c->capacity != ZARC_IPC_CAPACITY ||
        c->payload_size != ZARC_IPC_PAYLOAD || c->epoch != epoch)
        return ZARC_IPC_INCOMPATIBLE;
    return ZARC_IPC_OK;
}
/* Exactly one producer may call send; exactly one consumer may call receive.
 * The caller must attach before using the channel. No blocking or allocation. */
static inline enum zarc_ipc_result
zarc_ipc_send(struct zarc_ipc_channel *c, uint32_t topic, const void *data, size_t size)
{
    if (!c || !topic || !data || !size || size > ZARC_IPC_PAYLOAD) return ZARC_IPC_INVALID;
    uint32_t w = atomic_load_explicit(&c->write_index, memory_order_relaxed);
    uint32_t r = atomic_load_explicit(&c->read_index, memory_order_acquire);
    if ((uint32_t)(w-r) >= ZARC_IPC_CAPACITY) return ZARC_IPC_FULL;
    struct zarc_ipc_frame *f = &c->frames[w & (ZARC_IPC_CAPACITY-1u)];
    f->topic = topic;
    f->size = (uint32_t)size;
    memcpy(f->data, data, size);
    atomic_store_explicit(&c->write_index, w+1u, memory_order_release);
    return ZARC_IPC_OK;
}
static inline enum zarc_ipc_result
zarc_ipc_receive(struct zarc_ipc_channel *c, struct zarc_ipc_frame *out)
{
    if (!c || !out) return ZARC_IPC_INVALID;
    uint32_t r = atomic_load_explicit(&c->read_index, memory_order_relaxed);
    uint32_t w = atomic_load_explicit(&c->write_index, memory_order_acquire);
    if (r == w) return ZARC_IPC_EMPTY;
    if ((uint32_t)(w-r) > ZARC_IPC_CAPACITY) return ZARC_IPC_INCOMPATIBLE;
    const struct zarc_ipc_frame *f = &c->frames[r & (ZARC_IPC_CAPACITY-1u)];
    if (!f->topic || !f->size || f->size > ZARC_IPC_PAYLOAD) return ZARC_IPC_INCOMPATIBLE;
    out->topic = f->topic;
    out->size = f->size;
    memcpy(out->data, f->data, f->size);
    atomic_store_explicit(&c->read_index, r+1u, memory_order_release);
    return ZARC_IPC_OK;
}
#endif
