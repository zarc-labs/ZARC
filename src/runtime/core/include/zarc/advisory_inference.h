/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ADVISORY_INFERENCE_H
#define ZARC_ADVISORY_INFERENCE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Advisory-only AI path (ZARC-ADOPT-054, ZARC-ADOPT-058, ZARC-ADOPT-059).
 *
 * Two directions are guarded here. On the way in, every declared input carries
 * its provenance, units, preprocessing identity and approved value range, and
 * every sample is judged against that declaration: an out-of-scope input is
 * unavailable, a mismatched preprocessing identity or unit is incompatible, a
 * stale sample is unavailable, and a value outside the approved range lowers the
 * quality. Missing, stale, out-of-range and mismatched-preprocessing samples all
 * end as low quality rather than a confident answer.
 *
 * On the way out, an output has to carry provider and model identity, a
 * timestamp, a confidence figure and an explicit advisory flag. An output
 * without an advisory flag is denied, an output from an earlier provider epoch
 * is expired because a provider restart invalidates its work, and a score above
 * the metric's range is invalid. Confidence below the approved policy is not
 * refused at offer time: the output is recorded and the consumer marks it
 * unusable, so the record shows what the provider claimed.
 *
 * Nothing here can actuate. The advisory path owns no physical resource and the
 * deterministic call in this module always succeeds whatever the advisory state
 * is, which is the property a fixture has to demonstrate. No I/O. */

#define ZARC_ADVISORY_INPUTS 4u
#define ZARC_ADVISORY_OUTPUTS 4u

enum zarc_advisory_provider {
    ZARC_ADVISORY_LOCAL = 0,
    ZARC_ADVISORY_EXTERNAL
};

enum zarc_advisory_quality {
    ZARC_ADVISORY_MISSING = 0,
    ZARC_ADVISORY_LOW,
    ZARC_ADVISORY_GOOD
};

struct zarc_advisory_descriptor {
    uint32_t id;
    uint32_t provenance;
    uint32_t units;
    uint32_t preprocessing;
    uint32_t min_value;
    uint32_t max_value;
    bool in_scope;
};

struct zarc_advisory_sample {
    uint32_t id;
    uint32_t units;
    uint32_t preprocessing;
    uint32_t timestamp_ms;
    uint32_t value;
};

struct zarc_advisory_output {
    uint32_t provider_identity;
    uint32_t model_identity;
    uint32_t epoch;
    uint32_t timestamp_ms;
    uint32_t confidence;
    int32_t value;
    enum zarc_advisory_provider provider;
    bool advisory;
};

struct zarc_advisory_result {
    uint32_t provider_identity;
    uint32_t model_identity;
    uint32_t confidence;
    uint32_t age_ms;
    int32_t value;
    enum zarc_advisory_provider provider;
    enum zarc_advisory_quality quality;
    bool advisory;
    bool usable;
};

struct zarc_advisory_engine {
    struct zarc_advisory_descriptor inputs[ZARC_ADVISORY_INPUTS];
    struct zarc_advisory_output outputs[ZARC_ADVISORY_OUTPUTS];
    uint32_t provider_epoch;
    uint32_t min_confidence;
    uint32_t max_age_ms;
    uint32_t input_count;
    uint32_t output_count;
    uint32_t refusals;
    uint32_t conflicts;
    uint32_t expired;
    uint32_t restarts;
    uint32_t accepted;
    uint32_t deterministic;
    bool configured;
    bool available;
};

/* Admits the advisory provider and fixes the usable-confidence policy and the
 * output validity limit, separately for the allocated provider. Configured once. */
enum zarc_result zarc_advisory_configure(struct zarc_advisory_engine *engine,
    uint32_t min_confidence, uint32_t max_age_ms);
/* Declares one input with its provenance, units, preprocessing identity,
 * approved value range and whether the data policy puts it in scope. */
enum zarc_result zarc_advisory_declare(struct zarc_advisory_engine *engine,
    const struct zarc_advisory_descriptor *descriptor);
/* Judges one sample against its declaration and reports the resulting input
 * quality. Missing, stale, out-of-range and mismatched inputs are never good. */
enum zarc_result zarc_advisory_check(struct zarc_advisory_engine *engine,
    const struct zarc_advisory_sample *sample, uint32_t now_ms,
    enum zarc_advisory_quality *quality);
/* Offers one advisory output. It has to carry identity, epoch, timestamp, a
 * confidence figure and the advisory flag; it may not actuate. */
enum zarc_result zarc_advisory_offer(struct zarc_advisory_engine *engine,
    const struct zarc_advisory_output *output, uint32_t now_ms);
/* Takes the oldest still-valid advisory output and marks it usable or not under
 * the approved confidence policy. Stale outputs are expired, not returned. */
enum zarc_result zarc_advisory_take(struct zarc_advisory_engine *engine,
    uint32_t now_ms, struct zarc_advisory_result *result);
/* Provider restart at a strictly newer epoch invalidates every outstanding
 * output, because work started under the old provider generation is not known
 * to be sound. */
enum zarc_result zarc_advisory_restart(struct zarc_advisory_engine *engine,
    uint32_t provider_epoch);
/* Reports provider availability. Withdrawal drops outstanding output. */
enum zarc_result zarc_advisory_provider(struct zarc_advisory_engine *engine,
    bool available);
/* The deterministic call this path may never delay or disable. It always
 * succeeds once the engine is configured. */
enum zarc_result zarc_advisory_deterministic(struct zarc_advisory_engine *engine);
#ifdef __cplusplus
}
#endif
#endif
