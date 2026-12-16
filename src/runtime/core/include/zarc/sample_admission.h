/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_SAMPLE_ADMISSION_H
#define ZARC_SAMPLE_ADMISSION_H
#include "zarc/core.h"
#include "zarc/sensor_sample.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate sample admission and ordered-stream contract (ZARC-TEC-012,
 * ZARC-TEC-013).
 *
 * Admission is declared per consumer, because the same input can be acceptable
 * for one consumer and not for another: the producer clock it must be read
 * against, the value domain, the maximum age, and the uncertainty that a
 * cross-clock translation has to add. A sample is only ever published as valid
 * when every constraint holds at once. Missing input, invalid quality, a
 * missing capture stamp, a future stamp, a stale sample and an out-of-range
 * value each take the allocation's declared unavailable or degraded response,
 * and never a valid one.
 *
 * An ordered stream additionally defines the producer epoch and the sequence
 * ordering, so a consumer can tell a new sample from a duplicate, a stale
 * out-of-order sequence, a wrapped counter and a restarted producer. An
 * unordered delivery profile never inherits an increasing-sequence claim: for
 * it only an exact reuse of the same identity is a duplicate. A reused
 * sequence is never a fresh sample without a new epoch. */

#define ZARC_ADMISSION_CONSUMERS 4u
/* Half the sequence space, used to tell a wrap from a genuine regression. */
#define ZARC_ADMISSION_SEQUENCE_HALF 0x80000000u

enum zarc_admission_verdict {
    ZARC_ADMIT_VALID = 0,
    ZARC_ADMIT_UNAVAILABLE,
    ZARC_ADMIT_DEGRADED
};

enum zarc_admission_reason {
    ZARC_ADMIT_REASON_NONE = 0,
    ZARC_ADMIT_REASON_MISSING,
    ZARC_ADMIT_REASON_QUALITY,
    ZARC_ADMIT_REASON_CLOCK,
    ZARC_ADMIT_REASON_FUTURE,
    ZARC_ADMIT_REASON_STALE,
    ZARC_ADMIT_REASON_RANGE
};

struct zarc_admission_policy {
    uint16_t consumer;
    uint32_t clock;
    int32_t min_value;
    int32_t max_value;
    uint32_t max_age_ms;
    uint32_t uncertainty_ms;
    enum zarc_admission_verdict out_of_range;
    bool cross_clock;
};

/* Only a usable sample is published as valid; everything else is reported with
 * the reason that decided it and an explicit invalid value. */
struct zarc_admission_result {
    enum zarc_admission_verdict verdict;
    enum zarc_admission_reason reason;
    int32_t value;
    uint32_t age_ms; /* Saturates at UINT32_MAX for a larger rejected age. */
    bool valid;
};

struct zarc_admission {
    struct zarc_admission_policy consumers[ZARC_ADMISSION_CONSUMERS];
    uint8_t count;
    uint32_t refusals;
    uint32_t degraded;
    uint32_t unavailable;
    uint32_t admitted;
};

/* A policy needs a producer clock, a non-empty domain, a bounded age and an
 * explicit response for out-of-range input. */
enum zarc_result zarc_admission_declare(struct zarc_admission *set, uint16_t consumer,
    uint32_t clock, int32_t min_value, int32_t max_value, uint32_t max_age_ms,
    uint32_t uncertainty_ms, enum zarc_admission_verdict out_of_range,
    bool cross_clock);
/* Admits one sample against the declared consumer. A missing sample is a
 * missing input, not an API error, so it takes the same allocated response. */
enum zarc_result zarc_admission_admit(struct zarc_admission *set, uint16_t consumer,
    const struct zarc_sensor_sample *sample, uint32_t now_ms,
    struct zarc_admission_result *out);

enum zarc_stream_delivery {
    ZARC_STREAM_NEW = 0,
    ZARC_STREAM_DUPLICATE,
    ZARC_STREAM_OUT_OF_ORDER,
    ZARC_STREAM_WRAP,
    ZARC_STREAM_RESTART,
    ZARC_STREAM_LOST_EPOCH
};

struct zarc_sample_stream {
    uint32_t epoch;
    uint32_t last_sequence;
    uint32_t accepted;
    uint32_t duplicates;
    uint32_t out_of_order;
    uint32_t wraps;
    uint32_t restarts;
    uint32_t refused;
    bool ordered;
    bool seen;
};

/* `ordered` is the delivery profile's claim, not the transport's. */
enum zarc_result zarc_stream_bind(struct zarc_sample_stream *stream, uint32_t epoch,
    bool ordered);
/* Classifies one delivered identity. A new epoch is a restart, an older epoch is
 * lost, an exact repeat is a duplicate and a sequence below the last one is
 * either a wrap or an out-of-order sample, never a new sample. */
enum zarc_result zarc_stream_accept(struct zarc_sample_stream *stream, uint32_t epoch,
    uint32_t sequence, enum zarc_stream_delivery *delivery);
#ifdef __cplusplus
}
#endif
#endif
