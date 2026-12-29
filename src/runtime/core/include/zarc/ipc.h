/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_IPC_H
#define ZARC_IPC_H
#include "zarc/core.h"
#include <stdatomic.h>

#define ZARC_IPC_CAPACITY 8u
/* One producer and one consumer per channel. Place in coherent shared memory.
 * Initialize before either endpoint starts. Never reset while endpoints run.
 * Platform bindings must establish memory mapping, isolation and cache coherence.
 * This C11 ABI is for identical builds on coherent processors only. */
struct zarc_ipc {
    atomic_uint write_index, read_index;
    uint8_t frames[ZARC_IPC_CAPACITY][ZARC_WIRE_SIZE];
};
bool zarc_ipc_init(struct zarc_ipc *channel);
enum zarc_result zarc_ipc_send(struct zarc_ipc *channel, const struct zarc_request *request);
enum zarc_result zarc_ipc_receive(struct zarc_ipc *channel, struct zarc_request *request);
#endif
