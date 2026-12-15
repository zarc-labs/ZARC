/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/telemetry_export.h"

#include <string.h>

static struct zarc_telemetry_field *find_field(
    struct zarc_telemetry_exporter *exporter, uint32_t id)
{
    size_t i;
    for (i = 0; i < exporter->count && i < ZARC_TELEMETRY_FIELDS; i++)
        if (exporter->fields[i].id == id) return &exporter->fields[i];
    return NULL;
}

enum zarc_result zarc_telemetry_publish(struct zarc_telemetry_exporter *exporter,
    uint32_t controller, uint32_t configuration, uint32_t scope,
    uint32_t max_age_ms)
{
    if (exporter == NULL) return ZARC_INVALID;
    /* The controller identity, the approved scope and the freshness limit are
     * required; the configuration identity may legitimately be unallocated. */
    if (controller == 0u || scope == 0u || max_age_ms == 0u) return ZARC_INVALID;
    if (exporter->sealed) {
        exporter->conflicts++;
        return ZARC_CONFLICT;
    }
    exporter->controller = controller;
    exporter->configuration = configuration;
    exporter->scope = scope;
    exporter->max_age_ms = max_age_ms;
    exporter->sealed = true;
    return ZARC_OK;
}

enum zarc_result zarc_telemetry_field(struct zarc_telemetry_exporter *exporter,
    uint32_t id)
{
    uint32_t bit;
    if (exporter == NULL) return ZARC_INVALID;
    if (!exporter->sealed) {
        exporter->refusals++;
        return ZARC_UNAVAILABLE;
    }
    if (id == 0u) return ZARC_INVALID;
    if (find_field(exporter, id) != NULL) {
        exporter->conflicts++;
        return ZARC_CONFLICT;
    }
    if (exporter->count >= ZARC_TELEMETRY_FIELDS) return ZARC_FULL;
    bit = 1u << exporter->count;
    /* A field the data policy does not authorize is refused here, so it can
     * never reach an export. */
    if ((exporter->scope & bit) == 0u) {
        exporter->refusals++;
        return ZARC_DENIED;
    }
    exporter->fields[exporter->count].id = id;
    exporter->fields[exporter->count].value = 0u;
    exporter->fields[exporter->count].timestamp_ms = 0u;
    exporter->fields[exporter->count].reported = false;
    exporter->count++;
    return ZARC_OK;
}

enum zarc_result zarc_telemetry_record(struct zarc_telemetry_exporter *exporter,
    uint32_t id, uint32_t value, uint32_t timestamp_ms)
{
    struct zarc_telemetry_sample *slot;
    if (exporter == NULL) return ZARC_INVALID;
    if (!exporter->sealed) {
        exporter->refusals++;
        return ZARC_UNAVAILABLE;
    }
    if (timestamp_ms == 0u) return ZARC_INVALID;
    if (find_field(exporter, id) == NULL) {
        exporter->refusals++;
        return ZARC_UNKNOWN;
    }
    /* The staging buffer is bounded: pressure is latched and the sample is
     * dropped rather than growing the buffer. */
    if (exporter->pending_count >= ZARC_TELEMETRY_FIELDS) {
        exporter->pressure = true;
        exporter->drops++;
        return ZARC_FULL;
    }
    slot = &exporter->pending[exporter->pending_count];
    slot->id = id;
    slot->value = value;
    slot->timestamp_ms = timestamp_ms;
    exporter->pending_count++;
    return ZARC_OK;
}

enum zarc_result zarc_telemetry_export(struct zarc_telemetry_exporter *exporter,
    uint32_t now_ms, struct zarc_telemetry_snapshot *snapshot)
{
    size_t i;
    size_t p;
    if (exporter == NULL || snapshot == NULL) return ZARC_INVALID;
    if (now_ms == 0u) return ZARC_INVALID;
    if (!exporter->sealed) {
        exporter->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* Validate before changing any field or delayed-sample count. If the
     * export is too early, callers can retry with the same staged batch. */
    for (p = 0; p < exporter->pending_count && p < ZARC_TELEMETRY_FIELDS; p++) {
        const struct zarc_telemetry_sample *sample = &exporter->pending[p];
        if (sample->timestamp_ms > now_ms &&
            find_field(exporter, sample->id) != NULL) {
            exporter->refusals++;
            return ZARC_INVALID;
        }
    }
    for (p = 0; p < exporter->pending_count && p < ZARC_TELEMETRY_FIELDS; p++) {
        const struct zarc_telemetry_sample *sample = &exporter->pending[p];
        struct zarc_telemetry_field *field = find_field(exporter, sample->id);
        if (field == NULL) continue;
        /* A delayed sample is reconciled away instead of overwriting a newer
         * value. */
        if (field->reported && sample->timestamp_ms <= field->timestamp_ms) {
            exporter->delayed++;
            continue;
        }
        field->value = sample->value;
        field->timestamp_ms = sample->timestamp_ms;
        field->reported = true;
    }
    exporter->pending_count = 0u;

    memset(snapshot, 0, sizeof(*snapshot));
    snapshot->controller = exporter->controller;
    snapshot->configuration = exporter->configuration;
    snapshot->exported_ms = now_ms;
    /* An unallocated configuration identity stays unknown. */
    snapshot->configuration_known = exporter->configuration != 0u;
    snapshot->pressure = exporter->pressure;
    snapshot->count = exporter->count;
    for (i = 0; i < exporter->count && i < ZARC_TELEMETRY_FIELDS; i++) {
        const struct zarc_telemetry_field *field = &exporter->fields[i];
        struct zarc_telemetry_out *out = &snapshot->fields[i];
        out->id = field->id;
        out->value = field->value;
        if (!field->reported) {
            out->quality = ZARC_TELEMETRY_LOST;
            out->age_ms = 0u;
            continue;
        }
        out->age_ms = (uint32_t)(now_ms - field->timestamp_ms);
        out->quality = out->age_ms > exporter->max_age_ms
            ? ZARC_TELEMETRY_STALE : ZARC_TELEMETRY_FRESH;
    }
    exporter->exports++;
    return ZARC_OK;
}
