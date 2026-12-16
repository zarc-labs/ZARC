/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/record_identity.h"

enum zarc_result zarc_record_publish(struct zarc_record_registry *registry,
    uint16_t schema, uint32_t build)
{
    if (registry == NULL) return ZARC_INVALID;
    if (schema == 0u || build == 0u) return ZARC_INVALID;
    /* The producer identity is published once; a second identity would let a
     * record claim a schema or a build the image does not have. */
    if (registry->sealed) {
        registry->refusals++;
        return ZARC_CONFLICT;
    }
    registry->schema = schema;
    registry->build = build;
    registry->sealed = true;
    return ZARC_OK;
}

enum zarc_result zarc_record_allocate(struct zarc_record_registry *registry,
    uint32_t *correlation)
{
    if (registry == NULL || correlation == NULL) return ZARC_INVALID;
    if (!registry->sealed) return ZARC_UNAVAILABLE;
    if (registry->next_correlation == UINT32_MAX) return ZARC_FULL;
    registry->next_correlation++;
    *correlation = registry->next_correlation;
    return ZARC_OK;
}

enum zarc_result zarc_record_identify(struct zarc_record_registry *registry,
    struct zarc_record_identity *record, uint32_t source, uint32_t epoch,
    uint32_t timestamp_ms, enum zarc_record_quality quality, uint32_t correlation,
    bool synchronized, bool protected_data)
{
    if (registry == NULL || record == NULL) return ZARC_INVALID;
    if (!registry->sealed) return ZARC_UNAVAILABLE;
    /* A record without a source, an epoch or a monotonic timestamp cannot be
     * placed in time or in a service. */
    if (source == 0u || epoch == 0u || timestamp_ms == 0u) return ZARC_INVALID;
    if ((unsigned)quality > (unsigned)ZARC_RECORD_QUALITY_GOOD) return ZARC_INVALID;
    /* Protected data is excluded from diagnostic records, never redacted. */
    if (protected_data) {
        registry->refusals++;
        return ZARC_DENIED;
    }
    /* The correlation identifier has to come from this producer's allocated
     * sequence, not from the request payload. */
    if (correlation == 0u || correlation > registry->next_correlation)
        return ZARC_INVALID;
    /* Missing clock synchronization is explicit: good quality without a
     * synchronized clock is a contradiction. */
    if (!synchronized && quality == ZARC_RECORD_QUALITY_GOOD) return ZARC_INVALID;
    record->source = source;
    record->epoch = epoch;
    record->timestamp_ms = timestamp_ms;
    record->quality = quality;
    record->schema = registry->schema;
    record->correlation = correlation;
    record->build = registry->build;
    record->synchronized = synchronized;
    registry->records++;
    return ZARC_OK;
}

enum zarc_result zarc_record_verify(const struct zarc_record_registry *registry,
    const struct zarc_record_identity *record)
{
    if (registry == NULL || record == NULL) return ZARC_INVALID;
    if (!registry->sealed) return ZARC_UNAVAILABLE;
    if (record->source == 0u || record->epoch == 0u ||
        record->timestamp_ms == 0u || record->correlation == 0u)
        return ZARC_INVALID;
    if ((unsigned)record->quality > (unsigned)ZARC_RECORD_QUALITY_GOOD)
        return ZARC_INVALID;
    if (!record->synchronized && record->quality == ZARC_RECORD_QUALITY_GOOD)
        return ZARC_INVALID;
    /* A field that does not match the producer identity is an incompatible
     * record, not a tolerated variant. */
    if (record->schema != registry->schema ||
        record->build != registry->build ||
        record->correlation > registry->next_correlation)
        return ZARC_INCOMPATIBLE;
    return ZARC_OK;
}

static bool joined(const struct zarc_record_registry *registry, uint32_t correlation)
{
    size_t i;
    for (i = 0; i < registry->correlated_count &&
                i < ZARC_RECORD_CORRELATIONS; i++)
        if (registry->correlated[i] == correlation) return true;
    return false;
}

enum zarc_result zarc_record_correlate(struct zarc_record_registry *registry,
    const struct zarc_record_identity *first,
    const struct zarc_record_identity *second)
{
    if (registry == NULL || first == NULL || second == NULL) return ZARC_INVALID;
    if (zarc_record_verify(registry, first) != ZARC_OK ||
        zarc_record_verify(registry, second) != ZARC_OK)
        return ZARC_INCOMPATIBLE;
    /* Correlation joins services through one allocated identifier. */
    if (first->correlation != second->correlation) {
        registry->refusals++;
        return ZARC_CONFLICT;
    }
    if (first->source == second->source) {
        registry->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    if (joined(registry, first->correlation)) return ZARC_OK;
    if (registry->correlated_count >= ZARC_RECORD_CORRELATIONS) return ZARC_FULL;
    registry->correlated[registry->correlated_count] = first->correlation;
    registry->correlated_count++;
    return ZARC_OK;
}
