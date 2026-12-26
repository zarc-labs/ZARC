/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/lin_schedule.h"

#include <string.h>

static int valid(const struct zarc_lin_frame *frame)
{
    if (frame->id > ZARC_LIN_ID_MAX) return 0;
    if (frame->length < 1u || frame->length > 8u) return 0;
    if (frame->slot_ms == 0u) return 0;
    /* The diagnostic frames are a reserved pair; a normal identifier is not
     * a diagnostic frame and a diagnostic identifier is not a normal frame. */
    if (frame->diagnostic) {
        if (frame->id != ZARC_LIN_DIAGNOSTIC_ID &&
            frame->id != ZARC_LIN_DIAGNOSTIC_ID + 1u) return 0;
        if (frame->checksum_enhanced || frame->length != 8u) return 0;
    } else if (frame->id == ZARC_LIN_DIAGNOSTIC_ID ||
        frame->id == ZARC_LIN_DIAGNOSTIC_ID + 1u) {
        return 0;
    }
    return 1;
}

static int same_frame(const struct zarc_lin_frame *a,
    const struct zarc_lin_frame *b)
{
    return a->id == b->id && a->length == b->length && a->slot_ms == b->slot_ms &&
        a->diagnostic == b->diagnostic &&
        a->checksum_enhanced == b->checksum_enhanced;
}

static const struct zarc_lin_frame *lookup(const struct zarc_lin_binding *binding,
    uint8_t id)
{
    size_t i;
    for (i = 0; i < binding->frame_count && i < ZARC_LIN_FRAMES; i++)
        if (binding->frames[i].id == id) return &binding->frames[i];
    return NULL;
}

enum zarc_result zarc_lin_bind(struct zarc_lin_binding *binding,
    enum zarc_lin_role role, uint32_t baud, uint8_t table_version,
    uint16_t timebase_us)
{
    if (binding == NULL) return ZARC_INVALID;
    if (role != ZARC_LIN_COMMANDER && role != ZARC_LIN_RESPONDER)
        return ZARC_INVALID;
    if (baud < ZARC_LIN_BAUD_MIN || baud > ZARC_LIN_BAUD_MAX)
        return ZARC_INCOMPATIBLE;
    if (table_version == 0u || timebase_us == 0u) return ZARC_INVALID;
    memset(binding, 0, sizeof(*binding));
    binding->role = role;
    binding->baud = baud;
    binding->table_version = table_version;
    binding->timebase_us = timebase_us;
    binding->state = ZARC_LIN_SLEEP;
    binding->bound = true;
    return ZARC_OK;
}

enum zarc_result zarc_lin_frame_add(struct zarc_lin_binding *binding,
    const struct zarc_lin_frame *frame)
{
    uint8_t count;
    if (binding == NULL || frame == NULL || !binding->bound) return ZARC_INVALID;
    /* The responder never owns a schedule table. */
    if (binding->role != ZARC_LIN_COMMANDER) {
        binding->refusals++;
        return ZARC_DENIED;
    }
    if (!valid(frame)) { binding->refusals++; return ZARC_INVALID; }
    if (lookup(binding, frame->id) != NULL) return ZARC_CONFLICT;
    count = binding->frame_count;
    if (count >= ZARC_LIN_FRAMES) { binding->refusals++; return ZARC_FULL; }
    binding->frames[count] = *frame;
    binding->frame_count = (uint8_t)(count + 1u);
    return ZARC_OK;
}

enum zarc_result zarc_lin_adopt(struct zarc_lin_binding *binding,
    const struct zarc_lin_frame *peer_frames, size_t peer_count,
    uint8_t peer_version, uint16_t peer_timebase_us)
{
    size_t i;
    if (binding == NULL || peer_frames == NULL || !binding->bound)
        return ZARC_INVALID;
    if (peer_count == 0u || peer_count > ZARC_LIN_FRAMES) return ZARC_INVALID;
    /* Only a responder adopts an external schedule. */
    if (binding->role != ZARC_LIN_RESPONDER) {
        binding->refusals++;
        return ZARC_DENIED;
    }
    if (peer_version != binding->table_version ||
        peer_timebase_us != binding->timebase_us) {
        binding->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    for (i = 0; i < peer_count; i++) {
        if (!valid(&peer_frames[i])) { binding->refusals++; return ZARC_INVALID; }
        /* Validate the entire schedule before publishing any entry. */
        for (size_t j = 0; j < i; j++) {
            if (peer_frames[j].id == peer_frames[i].id) {
                binding->refusals++;
                return ZARC_CONFLICT;
            }
        }
    }
    if (binding->frame_count == 0u) {
        memcpy(binding->frames, peer_frames, peer_count * sizeof(peer_frames[0]));
        binding->frame_count = (uint8_t)peer_count;
    } else {
        /* A re-adoption must match the admitted table exactly. */
        if (binding->frame_count != peer_count) {
            binding->refusals++;
            return ZARC_INCOMPATIBLE;
        }
        for (i = 0; i < peer_count; i++)
            if (!same_frame(&binding->frames[i], &peer_frames[i])) {
                binding->refusals++;
                return ZARC_INCOMPATIBLE;
            }
    }
    binding->peer_adopted = true;
    binding->state = ZARC_LIN_OPERATIONAL;
    return ZARC_OK;
}

enum zarc_result zarc_lin_frame_allowed(const struct zarc_lin_binding *binding,
    uint8_t id, uint8_t length, bool *allowed)
{
    const struct zarc_lin_frame *frame;
    if (binding == NULL || allowed == NULL || !binding->bound) return ZARC_INVALID;
    *allowed = false;
    if (binding->state != ZARC_LIN_OPERATIONAL) return ZARC_DENIED;
    frame = lookup(binding, id);
    if (frame == NULL) return ZARC_UNAVAILABLE;
    if (frame->length != length) return ZARC_INCOMPATIBLE;
    *allowed = true;
    return ZARC_OK;
}

enum zarc_result zarc_lin_supervise(struct zarc_lin_binding *binding, uint8_t id,
    uint32_t last_frame_ms, uint32_t now_ms)
{
    const struct zarc_lin_frame *frame;
    if (binding == NULL || !binding->bound) return ZARC_INVALID;
    if (binding->state != ZARC_LIN_OPERATIONAL) return ZARC_DENIED;
    frame = lookup(binding, id);
    if (frame == NULL) { binding->refusals++; return ZARC_UNAVAILABLE; }
    if (now_ms - last_frame_ms > frame->slot_ms) {
        binding->timeouts++;
        return ZARC_EXPIRED;
    }
    binding->last_frame_ms = now_ms;
    return ZARC_OK;
}

enum zarc_result zarc_lin_sleep(struct zarc_lin_binding *binding)
{
    if (binding == NULL || !binding->bound) return ZARC_INVALID;
    if (binding->state != ZARC_LIN_OPERATIONAL) return ZARC_CONFLICT;
    binding->state = ZARC_LIN_SLEEP;
    return ZARC_OK;
}

enum zarc_result zarc_lin_wake(struct zarc_lin_binding *binding)
{
    if (binding == NULL || !binding->bound) return ZARC_INVALID;
    if (binding->state != ZARC_LIN_SLEEP) return ZARC_CONFLICT;
    /* A wake without an admitted schedule has nothing to operate. */
    if (!binding->peer_adopted && binding->frame_count == 0u) {
        binding->refusals++;
        return ZARC_DENIED;
    }
    binding->state = ZARC_LIN_OPERATIONAL;
    return ZARC_OK;
}
