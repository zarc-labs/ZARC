/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/interop_profile.h"

#include <string.h>

static struct zarc_interop_profile *find(struct zarc_interop_binding *binding,
    uint16_t peer, uint16_t version)
{
    size_t i;
    for (i = 0; i < binding->count && i < ZARC_INTEROP_PROFILES; i++)
        if (binding->profiles[i].peer == peer &&
            binding->profiles[i].version == version)
            return &binding->profiles[i];
    return NULL;
}

static bool peer_known(const struct zarc_interop_binding *binding, uint16_t peer)
{
    size_t i;
    for (i = 0; i < binding->count && i < ZARC_INTEROP_PROFILES; i++)
        if (binding->profiles[i].peer == peer) return true;
    return false;
}

static unsigned index_of(const struct zarc_interop_binding *binding, uint16_t peer,
    uint16_t version)
{
    size_t i;
    for (i = 0; i < binding->count && i < ZARC_INTEROP_PROFILES; i++)
        if (binding->profiles[i].peer == peer &&
            binding->profiles[i].version == version)
            return (unsigned)i;
    return ZARC_INTEROP_PROFILES;
}

enum zarc_result zarc_interop_publish(struct zarc_interop_binding *binding,
    enum zarc_interop_peer peer, uint16_t version,
    enum zarc_interop_direction direction, uint32_t role_mask, uint32_t mandatory,
    uint32_t realized, uint32_t limit, uint32_t semantics)
{
    struct zarc_interop_profile *slot;
    if (binding == NULL) return ZARC_INVALID;
    if ((unsigned)peer > (unsigned)ZARC_PEER_NETWORK) return ZARC_INVALID;
    if (version == 0u) return ZARC_INVALID;
    /* A direction of none describes nothing, and a profile has to name its
     * mandatory behaviour, its limit and its approved semantics. */
    if (direction == ZARC_INTEROP_NONE ||
        (unsigned)direction > (unsigned)ZARC_INTEROP_EXCHANGE)
        return ZARC_INVALID;
    if (role_mask == 0u || mandatory == 0u || limit == 0u || semantics == 0u)
        return ZARC_INVALID;
    /* A realized behaviour that is not mandatory is not part of this binding. */
    if ((realized & ~mandatory) != 0u) return ZARC_INVALID;
    if (find(binding, peer, version) != NULL) {
        binding->refusals++;
        return ZARC_CONFLICT;
    }
    if (binding->count >= ZARC_INTEROP_PROFILES) return ZARC_FULL;
    slot = &binding->profiles[binding->count];
    memset(slot, 0, sizeof(*slot));
    slot->peer = peer;
    slot->version = version;
    slot->direction = direction;
    slot->role_mask = role_mask;
    slot->mandatory = mandatory;
    slot->realized = realized;
    slot->limit = limit;
    slot->semantics = semantics;
    binding->count++;
    return ZARC_OK;
}

enum zarc_result zarc_interop_admit(struct zarc_interop_binding *binding,
    enum zarc_interop_peer peer, uint16_t version, uint32_t role,
    uint32_t *missing)
{
    const struct zarc_interop_profile *profile;
    if (binding == NULL || missing == NULL) return ZARC_INVALID;
    if ((unsigned)peer > (unsigned)ZARC_PEER_NETWORK) return ZARC_INVALID;
    if (role == 0u) return ZARC_INVALID;
    *missing = 0u;
    profile = find(binding, peer, version);
    if (profile == NULL) {
        /* A peer that is bound at another version is a mismatch; a peer with no
         * binding at all is simply unknown. */
        if (peer_known(binding, peer)) {
            binding->mismatches++;
            return ZARC_INCOMPATIBLE;
        }
        binding->refusals++;
        return ZARC_UNKNOWN;
    }
    /* Untested capability stays unclaimed, so a mandatory behaviour that is not
     * realized is refused and named. */
    if ((profile->mandatory & ~profile->realized) != 0u) {
        *missing = profile->mandatory & ~profile->realized;
        binding->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    if ((profile->role_mask & role) == 0u) {
        binding->refusals++;
        return ZARC_DENIED;
    }
    if (!binding->linked && binding->lost) binding->recoveries++;
    binding->linked = true;
    binding->lost = false;
    binding->active = (uint8_t)index_of(binding, peer, version);
    binding->active_peer = profile->peer;
    return ZARC_OK;
}

enum zarc_result zarc_interop_exchange(struct zarc_interop_binding *binding,
    enum zarc_interop_direction direction, uint32_t *limit)
{
    const struct zarc_interop_profile *profile;
    if (binding == NULL || limit == NULL) return ZARC_INVALID;
    if (!binding->linked) { binding->refusals++; return ZARC_UNAVAILABLE; }
    if (binding->active >= binding->count) {
        binding->refusals++;
        return ZARC_UNAVAILABLE;
    }
    profile = &binding->profiles[binding->active];
    if (direction == ZARC_INTEROP_NONE ||
        (unsigned)direction > (unsigned)ZARC_INTEROP_EXCHANGE) {
        binding->refusals++;
        return ZARC_INVALID;
    }
    /* A one-way binding cannot be used in the other direction. */
    if (profile->direction != ZARC_INTEROP_EXCHANGE &&
        profile->direction != direction) {
        binding->refusals++;
        return ZARC_DENIED;
    }
    *limit = profile->limit;
    binding->exchanges++;
    return ZARC_OK;
}

enum zarc_result zarc_interop_lost(struct zarc_interop_binding *binding)
{
    if (binding == NULL) return ZARC_INVALID;
    if (!binding->linked) return ZARC_CONFLICT;
    binding->linked = false;
    binding->lost = true;
    binding->losses++;
    return ZARC_OK;
}
