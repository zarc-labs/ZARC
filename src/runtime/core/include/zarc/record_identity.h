/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_RECORD_IDENTITY_H
#define ZARC_RECORD_IDENTITY_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Diagnostic record identity (ZARC-SVC-008).
 *
 * Every diagnostic record is identified by the service that produced it, the
 * epoch it was produced in, a monotonic timestamp, a quality, the schema
 * version of the record, an allocated correlation identifier and the
 * build/configuration identity of the producing image. The schema version and
 * the build identity come from the registry, so a record cannot claim an
 * identity its producer does not have.
 *
 * Missing clock synchronization is explicit, never implied: a record that is
 * not synchronized must carry a degraded or lost quality, and a record that
 * still claims good quality is refused. Records that would carry protected
 * data are refused rather than redacted. Correlation joins records from
 * different services that share one allocated identifier, so a benign
 * multi-service scenario can be checked field by field against golden records.
 * No I/O. */

#define ZARC_RECORD_CORRELATIONS 8u

enum zarc_record_quality {
    ZARC_RECORD_QUALITY_LOST = 0,
    ZARC_RECORD_QUALITY_DEGRADED,
    ZARC_RECORD_QUALITY_GOOD
};

struct zarc_record_identity {
    uint32_t source;
    uint32_t epoch;
    uint32_t timestamp_ms;
    enum zarc_record_quality quality;
    uint16_t schema;
    uint32_t correlation;
    uint32_t build;
    bool synchronized;
};

struct zarc_record_registry {
    uint16_t schema;
    uint32_t build;
    uint32_t next_correlation;
    uint32_t correlated[ZARC_RECORD_CORRELATIONS];
    uint8_t correlated_count;
    uint32_t refusals;
    uint32_t records;
    bool sealed;
};

/* Publishes the schema version and build/configuration identity of this
 * producer once. */
enum zarc_result zarc_record_publish(struct zarc_record_registry *registry,
    uint16_t schema, uint32_t build);
/* Allocates the next correlation identifier from this producer's sequence. */
enum zarc_result zarc_record_allocate(struct zarc_record_registry *registry,
    uint32_t *correlation);
/* Fills a record identity. The correlation identifier must have been allocated
 * by this registry, the timestamp is required, and protected data is refused. */
enum zarc_result zarc_record_identify(struct zarc_record_registry *registry,
    struct zarc_record_identity *record, uint32_t source, uint32_t epoch,
    uint32_t timestamp_ms, enum zarc_record_quality quality, uint32_t correlation,
    bool synchronized, bool protected_data);
/* Golden-record validation: every identifying field must be present and must
 * agree with the producer identity. */
enum zarc_result zarc_record_verify(const struct zarc_record_registry *registry,
    const struct zarc_record_identity *record);
/* Joins two valid records from different sources that share one allocated
 * correlation identifier. */
enum zarc_result zarc_record_correlate(struct zarc_record_registry *registry,
    const struct zarc_record_identity *first,
    const struct zarc_record_identity *second);
#ifdef __cplusplus
}
#endif
#endif
