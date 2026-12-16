/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/ipc_session.h"

#include <string.h>

static struct zarc_ipc_channel *find_channel(struct zarc_ipc_link *link, uint32_t id)
{
    size_t i;
    for (i = 0; i < link->count && i < ZARC_IPC_CHANNELS; i++)
        if (link->channels[i].id == id) return &link->channels[i];
    return NULL;
}

static struct zarc_ipc_intent *find_intent(struct zarc_ipc_session *session,
    uint32_t id)
{
    size_t i;
    for (i = 0; i < ZARC_IPC_INTENTS; i++)
        if (session->intents[i].outstanding && session->intents[i].id == id)
            return &session->intents[i];
    return NULL;
}

enum zarc_result zarc_ipc_publish(struct zarc_ipc_link *link, uint32_t id,
    enum zarc_ipc_transport transport, uint32_t peer, uint32_t contract,
    uint16_t depth, bool approved)
{
    struct zarc_ipc_channel *slot;
    if (link == NULL) return ZARC_INVALID;
    if (id == 0u || peer == 0u || contract == 0u) return ZARC_INVALID;
    if ((unsigned)transport > (unsigned)ZARC_IPC_VENDOR) return ZARC_INVALID;
    /* A channel with no depth carries nothing, and a depth beyond the bounded
     * intent storage could not be honoured. */
    if (depth == 0u || depth > ZARC_IPC_INTENTS) return ZARC_INVALID;
    if (find_channel(link, id) != NULL) {
        link->refusals++;
        return ZARC_CONFLICT;
    }
    if (link->count >= ZARC_IPC_CHANNELS) return ZARC_FULL;
    slot = &link->channels[link->count];
    memset(slot, 0, sizeof(*slot));
    slot->id = id;
    slot->transport = transport;
    slot->peer = peer;
    slot->contract = contract;
    slot->depth = depth;
    slot->approved = approved;
    link->count++;
    return ZARC_OK;
}

enum zarc_result zarc_ipc_open(struct zarc_ipc_session *session,
    const struct zarc_ipc_link *link, uint32_t channel, uint32_t peer_epoch)
{
    const struct zarc_ipc_channel *decl = NULL;
    size_t i;
    if (session == NULL || link == NULL) return ZARC_INVALID;
    if (channel == 0u || peer_epoch == 0u) return ZARC_INVALID;
    for (i = 0; i < link->count && i < ZARC_IPC_CHANNELS; i++)
        if (link->channels[i].id == channel) decl = &link->channels[i];
    if (decl == NULL) return ZARC_UNKNOWN;
    /* The contract has to be approved before the binding carries traffic. */
    if (!decl->approved) return ZARC_DENIED;
    /* Only a closed session is opened; a live one recovers through a restart. */
    if (session->state != ZARC_IPC_CLOSED) return ZARC_CONFLICT;
    memset(session, 0, sizeof(*session));
    session->channel = channel;
    session->peer = decl->peer;
    session->epoch = peer_epoch;
    session->limit = decl->depth;
    session->state = ZARC_IPC_OPEN;
    session->owner = ZARC_IPC_BUFFER_HOST;
    return ZARC_OK;
}

enum zarc_result zarc_ipc_submit(struct zarc_ipc_session *session, uint32_t intent,
    uint32_t epoch)
{
    size_t i;
    if (session == NULL) return ZARC_INVALID;
    if (intent == 0u || epoch == 0u) return ZARC_INVALID;
    /* A generation other than the current one is stale, whether the peer has
     * already restarted or the intent simply belongs to an older session. */
    if (epoch != session->epoch) {
        session->rejected++;
        return ZARC_EXPIRED;
    }
    if (session->state != ZARC_IPC_OPEN) return ZARC_UNAVAILABLE;
    if (session->owner != ZARC_IPC_BUFFER_HOST) {
        session->violations++;
        return ZARC_DENIED;
    }
    if (find_intent(session, intent) != NULL) {
        session->violations++;
        return ZARC_CONFLICT;
    }
    if (session->depth >= session->limit) return ZARC_FULL;
    for (i = 0; i < ZARC_IPC_INTENTS; i++) {
        if (!session->intents[i].outstanding) {
            session->intents[i].id = intent;
            session->intents[i].epoch = epoch;
            session->intents[i].outstanding = true;
            session->depth++;
            session->submitted++;
            return ZARC_OK;
        }
    }
    return ZARC_FULL;
}

enum zarc_result zarc_ipc_complete(struct zarc_ipc_session *session,
    uint32_t intent)
{
    struct zarc_ipc_intent *slot;
    if (session == NULL) return ZARC_INVALID;
    if (intent == 0u) return ZARC_INVALID;
    slot = find_intent(session, intent);
    if (slot == NULL) return ZARC_UNKNOWN;
    slot->outstanding = false;
    if (session->depth > 0u) session->depth--;
    session->acknowledged++;
    return ZARC_OK;
}

enum zarc_result zarc_ipc_handover(struct zarc_ipc_session *session,
    enum zarc_ipc_owner owner)
{
    if (session == NULL) return ZARC_INVALID;
    if (owner == ZARC_IPC_BUFFER_NONE ||
        (unsigned)owner > (unsigned)ZARC_IPC_BUFFER_PEER)
        return ZARC_INVALID;
    if (session->state != ZARC_IPC_OPEN) return ZARC_UNAVAILABLE;
    if (owner == session->owner) {
        session->violations++;
        return ZARC_CONFLICT;
    }
    /* Ownership never moves under an outstanding intent: the other side would
     * be handed a buffer still in flight. */
    if (session->depth != 0u) {
        session->violations++;
        return ZARC_DENIED;
    }
    session->owner = owner;
    return ZARC_OK;
}

enum zarc_result zarc_ipc_restart(struct zarc_ipc_session *session,
    uint32_t peer_epoch)
{
    size_t i;
    if (session == NULL) return ZARC_INVALID;
    if (peer_epoch == 0u) return ZARC_INVALID;
    if (session->state == ZARC_IPC_CLOSED) return ZARC_UNAVAILABLE;
    /* The generation only ever advances; the same or an older epoch is not a
     * restart and cannot resurrect a session that was already invalidated. */
    if (peer_epoch <= session->epoch) {
        session->violations++;
        return ZARC_CONFLICT;
    }
    for (i = 0; i < ZARC_IPC_INTENTS; i++)
        session->intents[i].outstanding = false;
    session->depth = 0u;
    session->epoch = peer_epoch;
    session->state = ZARC_IPC_RESTARTED;
    session->owner = ZARC_IPC_BUFFER_NONE;
    session->restarts++;
    return ZARC_OK;
}

enum zarc_result zarc_ipc_reopen(struct zarc_ipc_session *session)
{
    if (session == NULL) return ZARC_INVALID;
    if (session->state != ZARC_IPC_RESTARTED) return ZARC_CONFLICT;
    session->state = ZARC_IPC_OPEN;
    session->owner = ZARC_IPC_BUFFER_HOST;
    return ZARC_OK;
}

void zarc_ipc_close(struct zarc_ipc_session *session)
{
    size_t i;
    if (session == NULL) return;
    for (i = 0; i < ZARC_IPC_INTENTS; i++)
        session->intents[i].outstanding = false;
    session->depth = 0u;
    session->state = ZARC_IPC_CLOSED;
    session->owner = ZARC_IPC_BUFFER_NONE;
}
