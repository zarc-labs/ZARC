/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_IPC_SESSION_H
#define ZARC_IPC_SESSION_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Bounded integrated IPC session (ZARC-NET-002, ZARC-NET-006).
 *
 * A selected PCIe, hardware-mailbox or vendor binding is published as a
 * channel that names the peer it serves, the approved contract version and the
 * bounded number of intents it may carry. An intent is only ever submitted
 * under the peer generation it was prepared for: when the peer restarts the
 * session epoch advances, every outstanding intent is dropped, and an intent
 * that still carries the old epoch is rejected instead of being replayed into
 * the restarted peer. The buffer has exactly one owner at a time, and ownership
 * only moves while nothing is outstanding, so neither side can be handed a
 * buffer the other is still writing. No I/O. */

#define ZARC_IPC_CHANNELS 4u
#define ZARC_IPC_INTENTS 8u

enum zarc_ipc_transport {
    ZARC_IPC_PCIE = 0,
    ZARC_IPC_MAILBOX,
    ZARC_IPC_VENDOR
};

enum zarc_ipc_state {
    ZARC_IPC_CLOSED = 0,
    ZARC_IPC_OPEN,
    ZARC_IPC_RESTARTED
};

enum zarc_ipc_owner {
    ZARC_IPC_BUFFER_NONE = 0,
    ZARC_IPC_BUFFER_HOST,
    ZARC_IPC_BUFFER_PEER
};

struct zarc_ipc_channel {
    uint32_t id;
    enum zarc_ipc_transport transport;
    uint32_t peer;
    uint32_t contract;
    uint16_t depth;
    bool approved;
};

struct zarc_ipc_intent {
    uint32_t id;
    uint32_t epoch;
    bool outstanding;
};

struct zarc_ipc_link {
    struct zarc_ipc_channel channels[ZARC_IPC_CHANNELS];
    uint8_t count;
    uint32_t refusals;
};

struct zarc_ipc_session {
    uint32_t channel;
    uint32_t peer;
    uint32_t epoch;
    struct zarc_ipc_intent intents[ZARC_IPC_INTENTS];
    uint8_t depth;
    uint16_t limit;
    enum zarc_ipc_state state;
    enum zarc_ipc_owner owner;
    uint32_t submitted;
    uint32_t acknowledged;
    uint32_t rejected;
    uint32_t restarts;
    uint32_t violations;
};

/* Publishes one channel per identifier. A channel without an approved contract
 * is recorded but cannot be opened, and a declared depth must fit the bounded
 * intent storage. */
enum zarc_result zarc_ipc_publish(struct zarc_ipc_link *link, uint32_t id,
    enum zarc_ipc_transport transport, uint32_t peer, uint32_t contract,
    uint16_t depth, bool approved);
/* Opens a session against a published channel at a peer generation. The
 * session carries the declared depth as its limit. */
enum zarc_result zarc_ipc_open(struct zarc_ipc_session *session,
    const struct zarc_ipc_link *link, uint32_t channel, uint32_t peer_epoch);
/* Submits an intent under the stated peer generation. An intent from another
 * generation is stale and rejected; an intent beyond the bounded depth or
 * submitted while the peer owns the buffer is refused. */
enum zarc_result zarc_ipc_submit(struct zarc_ipc_session *session, uint32_t intent,
    uint32_t epoch);
/* Completes an outstanding intent. An intent dropped by a peer restart is
 * unknown, so a stale completion can never be mistaken for a fresh one. */
enum zarc_result zarc_ipc_complete(struct zarc_ipc_session *session,
    uint32_t intent);
/* Moves buffer ownership. Ownership only moves while nothing is outstanding. */
enum zarc_result zarc_ipc_handover(struct zarc_ipc_session *session,
    enum zarc_ipc_owner owner);
/* Records a peer restart at a strictly newer generation: outstanding intents
 * are dropped, the epoch advances and the session stops carrying traffic until
 * it is reopened. */
enum zarc_result zarc_ipc_restart(struct zarc_ipc_session *session,
    uint32_t peer_epoch);
/* Reopens a restarted session at its current generation. */
enum zarc_result zarc_ipc_reopen(struct zarc_ipc_session *session);
/* Closes the session and releases the buffer. */
void zarc_ipc_close(struct zarc_ipc_session *session);
#ifdef __cplusplus
}
#endif
#endif
