/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_TELEMETRY_EXPORT_H
#define ZARC_TELEMETRY_EXPORT_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Host-facing telemetry export (ZARC-HOST-014).
 *
 * The exporter carries the controller identity and, where it is allocated, the
 * actual installed/configuration identity. A field is only exportable when the
 * allocated data policy authorizes it: an out-of-scope field is refused when it
 * is declared, so it can never appear in an export. Samples are staged in a
 * bounded buffer and are exported through one snapshot, which reports each
 * field's age and quality as fresh, stale or lost rather than implying a value.
 *
 * A delayed sample never overwrites a newer one: it is reconciled away and
 * counted. An unallocated configuration identity stays unknown, never 0
 * pretending to be a value. Buffer pressure is latched so a snapshot can be
 * identified as taken under pressure. No I/O. */

#define ZARC_TELEMETRY_FIELDS 4u

enum zarc_telemetry_quality {
    ZARC_TELEMETRY_LOST = 0,
    ZARC_TELEMETRY_STALE,
    ZARC_TELEMETRY_FRESH
};

struct zarc_telemetry_field {
    uint32_t id;
    uint32_t value;
    uint32_t timestamp_ms;
    bool reported;
};

struct zarc_telemetry_sample {
    uint32_t id;
    uint32_t value;
    uint32_t timestamp_ms;
};

struct zarc_telemetry_out {
    uint32_t id;
    uint32_t value;
    uint32_t age_ms;
    enum zarc_telemetry_quality quality;
};

struct zarc_telemetry_snapshot {
    struct zarc_telemetry_out fields[ZARC_TELEMETRY_FIELDS];
    uint32_t controller;
    uint32_t configuration;
    uint32_t exported_ms;
    uint8_t count;
    bool configuration_known;
    bool pressure;
};

struct zarc_telemetry_exporter {
    struct zarc_telemetry_field fields[ZARC_TELEMETRY_FIELDS];
    struct zarc_telemetry_sample pending[ZARC_TELEMETRY_FIELDS];
    uint32_t controller;
    uint32_t configuration;
    uint32_t scope;
    uint32_t max_age_ms;
    uint8_t count;
    uint8_t pending_count;
    uint32_t refusals;
    uint32_t conflicts;
    uint32_t drops;
    uint32_t delayed;
    uint32_t exports;
    bool pressure;
    bool sealed;
};

/* Publishes the controller identity, the actual configuration identity where it
 * is allocated, the approved field scope and the freshness limit. */
enum zarc_result zarc_telemetry_publish(struct zarc_telemetry_exporter *exporter,
    uint32_t controller, uint32_t configuration, uint32_t scope,
    uint32_t max_age_ms);
/* Declares one exportable field. Its scope bit has to be approved. */
enum zarc_result zarc_telemetry_field(struct zarc_telemetry_exporter *exporter,
    uint32_t id);
/* Stages one sample. A full staging buffer latches pressure and drops it. */
enum zarc_result zarc_telemetry_record(struct zarc_telemetry_exporter *exporter,
    uint32_t id, uint32_t value, uint32_t timestamp_ms);
/* Drains the staged samples and returns one snapshot with per-field quality. */
enum zarc_result zarc_telemetry_export(struct zarc_telemetry_exporter *exporter,
    uint32_t now_ms, struct zarc_telemetry_snapshot *snapshot);
#ifdef __cplusplus
}
#endif
#endif
