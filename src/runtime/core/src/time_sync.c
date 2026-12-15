/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/time_sync.h"

#include <string.h>

static struct zarc_time_source *find(struct zarc_time_clock *clock, uint16_t id)
{
    size_t i;
    for (i = 0; i < clock->count && i < ZARC_TIME_SOURCES; i++)
        if (clock->sources[i].id == id) return &clock->sources[i];
    return NULL;
}

static const struct zarc_time_source *find_const(const struct zarc_time_clock *clock,
    uint16_t id)
{
    size_t i;
    for (i = 0; i < clock->count && i < ZARC_TIME_SOURCES; i++)
        if (clock->sources[i].id == id) return &clock->sources[i];
    return NULL;
}

static uint32_t uncertainty_at(const struct zarc_time_clock *clock, uint32_t elapsed_ms)
{
    /* Error grows at the allocated drift: elapsed milliseconds times parts per
     * million is thousandths of a microsecond, so the product is divided by
     * 1000 to reach microseconds. Widened so the product cannot wrap. */
    uint64_t growth = (uint64_t)elapsed_ms * (uint64_t)clock->drift_ppm / 1000u;
    uint64_t total = (uint64_t)clock->base_uncertainty_us + growth;
    if (total > 0xFFFFFFFFu) return 0xFFFFFFFFu;
    return (uint32_t)total;
}

void zarc_time_reset(struct zarc_time_clock *clock)
{
    uint8_t count;
    struct zarc_time_source sources[ZARC_TIME_SOURCES];
    if (clock == NULL) return;
    count = clock->count;
    memcpy(sources, clock->sources, sizeof(sources));
    memset(clock, 0, sizeof(*clock));
    /* Sources describe the platform, not the synchronization, so they survive a
     * reset; the epoch deliberately does not, so an old epoch cannot match. */
    clock->count = count;
    memcpy(clock->sources, sources, sizeof(sources));
    clock->monotonic = true;
}

enum zarc_result zarc_time_declare_source(struct zarc_time_clock *clock, uint16_t id,
    uint32_t accuracy_us, bool available)
{
    struct zarc_time_source *slot;
    if (clock == NULL) return ZARC_INVALID;
    if (id == 0u || accuracy_us == 0u) return ZARC_INVALID;
    if (find(clock, id) != NULL) return ZARC_CONFLICT;
    if (clock->count >= ZARC_TIME_SOURCES) return ZARC_FULL;
    slot = &clock->sources[clock->count];
    memset(slot, 0, sizeof(*slot));
    slot->id = id;
    slot->accuracy_us = accuracy_us;
    slot->available = available;
    clock->count++;
    return ZARC_OK;
}

enum zarc_result zarc_time_allocate(struct zarc_time_clock *clock, uint32_t drift_ppm,
    uint32_t holdover_ms, uint32_t accuracy_limit_us)
{
    if (clock == NULL) return ZARC_INVALID;
    /* A zero drift, a zero holdover and a zero accuracy limit are all claims the
     * contract cannot make. */
    if (drift_ppm == 0u || drift_ppm > ZARC_TIME_DRIFT_LIMIT_PPM) return ZARC_INVALID;
    if (holdover_ms == 0u || accuracy_limit_us == 0u) return ZARC_INVALID;
    if (clock->allocated) return ZARC_CONFLICT;
    clock->drift_ppm = drift_ppm;
    clock->holdover_ms = holdover_ms;
    clock->accuracy_limit_us = accuracy_limit_us;
    clock->allocated = true;
    clock->monotonic = true;
    return ZARC_OK;
}

enum zarc_result zarc_time_sync(struct zarc_time_clock *clock, uint16_t source,
    uint32_t time_ms, uint32_t uncertainty_us, uint32_t local_ms)
{
    const struct zarc_time_source *declared;
    if (clock == NULL) return ZARC_INVALID;
    if (!clock->allocated) return ZARC_INVALID;
    declared = find_const(clock, source);
    if (declared == NULL) { clock->refusals++; return ZARC_INVALID; }
    if (!declared->available) { clock->refusals++; return ZARC_UNAVAILABLE; }
    /* A clock cannot be more certain than the source that fed it, and an exact
     * claim of zero uncertainty is not a measurement. */
    if (uncertainty_us == 0u) { clock->refusals++; return ZARC_INVALID; }
    if (uncertainty_us > declared->accuracy_us) {
        clock->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    /* The local reference went backwards, so the base cannot be ordered. */
    if (clock->synced && local_ms < clock->last_local_ms) {
        clock->monotonic = false;
        clock->refusals++;
        return ZARC_EXPIRED;
    }
    clock->base_ms = time_ms;
    clock->base_local_ms = local_ms;
    clock->base_uncertainty_us = uncertainty_us;
    clock->last_local_ms = local_ms;
    clock->source = source;
    clock->epoch++;
    clock->resyncs++;
    clock->synced = true;
    clock->degraded = false;
    clock->state = ZARC_SYNC_SYNCHRONIZED;
    return ZARC_OK;
}

enum zarc_result zarc_time_read(struct zarc_time_clock *clock, uint32_t local_ms,
    struct zarc_time_value *out)
{
    uint32_t elapsed;
    uint32_t uncertainty;
    if (clock == NULL || out == NULL) return ZARC_INVALID;
    memset(out, 0, sizeof(*out));
    out->epoch = clock->epoch;
    if (!clock->synced) {
        out->state = ZARC_SYNC_LOST;
        clock->state = ZARC_SYNC_LOST;
        return ZARC_OK;
    }
    /* A local reference that regresses cannot be projected at all, and it is
     * not repairable without a new synchronization. */
    if (clock->monotonic && local_ms < clock->last_local_ms) {
        clock->monotonic = false;
        clock->synced = false;
        clock->degraded = true;
        clock->losses++;
        clock->state = ZARC_SYNC_LOST;
        out->state = ZARC_SYNC_LOST;
        return ZARC_OK;
    }
    if (local_ms > clock->last_local_ms) clock->last_local_ms = local_ms;
    elapsed = local_ms - clock->base_local_ms;
    uncertainty = uncertainty_at(clock, elapsed);
    if (clock->degraded || elapsed > clock->holdover_ms ||
        uncertainty > clock->accuracy_limit_us) {
        if (elapsed > clock->holdover_ms) {
            /* Holdover has run out: the base can no longer bound the error and
             * only a new synchronization can recover the clock. */
            if (clock->state != ZARC_SYNC_LOST) clock->losses++;
            clock->synced = false;
            clock->state = ZARC_SYNC_LOST;
            out->state = ZARC_SYNC_LOST;
            memset(out, 0, sizeof(*out));
            out->epoch = clock->epoch;
            return ZARC_OK;
        }
        out->time_ms = clock->base_ms + elapsed;
        out->uncertainty_us = uncertainty;
        out->usable = true;
        out->state = ZARC_SYNC_HOLDOVER;
        clock->state = ZARC_SYNC_HOLDOVER;
        return ZARC_OK;
    }
    out->time_ms = clock->base_ms + elapsed;
    out->uncertainty_us = uncertainty;
    out->usable = true;
    out->state = ZARC_SYNC_SYNCHRONIZED;
    clock->state = ZARC_SYNC_SYNCHRONIZED;
    return ZARC_OK;
}

enum zarc_result zarc_time_lost(struct zarc_time_clock *clock, uint32_t local_ms)
{
    struct zarc_time_value value;
    if (clock == NULL) return ZARC_INVALID;
    if (!clock->synced || clock->degraded) { clock->refusals++; return ZARC_CONFLICT; }
    clock->degraded = true;
    /* Report what the clock is still able to bound; a holdover window that has
     * already run out publishes a lost reading, not a usable one. */
    return zarc_time_read(clock, local_ms, &value);
}
