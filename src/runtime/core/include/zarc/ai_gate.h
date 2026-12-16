/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_AI_GATE_H
#define ZARC_AI_GATE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Advisory AI admission and output semantics (ZARC-ADOPT-054, 056, 057, 058,
 * 059, 061, 062, 067).
 *
 * Nothing in this interface actuates: there is no setpoint, no command and no
 * effect entry point, so an admitted model cannot acquire physical authority.
 * Deterministic operation is reported independently of inference state, and
 * every consumer entry point degrades to UNAVAILABLE or LOW_CONFIDENCE rather
 * than blocking or substituting advice for confirmed physical state.
 *
 * A model is admitted only with immutable identity, input/output schema,
 * preprocessing identity, supported precision, runtime compatibility,
 * provenance and a verified authenticity result, and only within the declared
 * resource budget for the exact target. Admission is separate from the
 * firmware identity recorded in the gate. The previously accepted model, or an
 * explicit disabled state, remains recoverable.
 *
 * No heap, no clock, no inference: the caller supplies measurements, inputs,
 * outputs and timestamps. */

#define ZARC_AI_ID_MAX 49
#define ZARC_AI_DIGEST_MAX 65
#define ZARC_AI_SCHEMA_MAX 33

enum zarc_ai_precision {
    ZARC_AI_FLOAT32,
    ZARC_AI_INT8,
    ZARC_AI_INT16,
    ZARC_AI_PRECISION_COUNT
};
enum zarc_ai_quality {
    ZARC_AI_QUALITY_UNAVAILABLE,
    ZARC_AI_QUALITY_LOW,
    ZARC_AI_QUALITY_USABLE
};

struct zarc_ai_budget {
    uint32_t peak_memory_kib;
    uint32_t storage_kib;
    uint32_t deadline_us;
    uint32_t energy_mj;
    uint32_t concurrency;
    uint32_t uncertainty_ppm;
};
struct zarc_ai_model {
    char identity[ZARC_AI_ID_MAX];
    char digest[ZARC_AI_DIGEST_MAX];
    char schema_in[ZARC_AI_SCHEMA_MAX];
    char schema_out[ZARC_AI_SCHEMA_MAX];
    char preprocessing[ZARC_AI_SCHEMA_MAX];
    char runtime[ZARC_AI_SCHEMA_MAX];
    char provenance[ZARC_AI_ID_MAX];
    enum zarc_ai_precision precision;
    uint32_t security_epoch;
    bool authenticity_verified;
};
struct zarc_ai_profile {
    char runtime[ZARC_AI_SCHEMA_MAX];
    char schema_in[ZARC_AI_SCHEMA_MAX];
    char schema_out[ZARC_AI_SCHEMA_MAX];
    char preprocessing[ZARC_AI_SCHEMA_MAX];
    uint32_t precisions;         /* bit mask of enum zarc_ai_precision */
    uint32_t min_epoch;
    uint32_t min_confidence_ppm;
    uint32_t max_output_age_ms;
    uint32_t drift_threshold_ppm;
    uint32_t drift_delay_ms;
    uint32_t drift_retention_ms;
    struct zarc_ai_budget budget;
    char approval[ZARC_AI_SCHEMA_MAX];
};
struct zarc_ai_input {
    char source[ZARC_AI_SCHEMA_MAX];
    char provenance[ZARC_AI_ID_MAX];
    char units[17];
    char preprocessing[ZARC_AI_SCHEMA_MAX];
    uint32_t age_ms, max_age_ms;
    int32_t value, min_value, max_value;
    bool present;
};
struct zarc_ai_output {
    char provider[ZARC_AI_SCHEMA_MAX];
    char model[ZARC_AI_ID_MAX];
    uint32_t timestamp_ms;
    uint32_t confidence_ppm;
    bool valid, advisory;
};
struct zarc_ai_gate {
    struct zarc_ai_profile profile;
    struct zarc_ai_model admitted, active, last_accepted;
    struct zarc_ai_budget observed;
    char firmware[ZARC_AI_SCHEMA_MAX];
    uint32_t drift_start_ms, drift_peak_ppm;
    uint32_t admissions, refusals, activations, rollbacks, unusable, drift_reports;
    bool has_admitted, has_active, has_last_accepted, disabled, drift_open;
    bool configured;
};

/* Requires an approved profile: runtime, schemas, preprocessing, at least one
 * supported precision, a non-zero execution deadline and confidence floor, and
 * an approval reference. The firmware identity is recorded separately. */
enum zarc_result zarc_ai_init(struct zarc_ai_gate *gate,
    const struct zarc_ai_profile *profile, const char *firmware);
/* Admits a model artifact without making it active. Any missing identity,
 * invalid digest, unmatched schema/preprocessing/runtime, unsupported
 * precision, unverified authenticity or insufficient epoch is refused. */
enum zarc_result zarc_ai_model_admit(struct zarc_ai_gate *gate,
    const struct zarc_ai_model *model);
/* Declares measured resource use for the exact target. Any dimension beyond
 * the approved budget refuses the allocation; the uncertainty is retained. */
enum zarc_result zarc_ai_measure(struct zarc_ai_gate *gate,
    const struct zarc_ai_budget *observed);
/* Activates the admitted model; the previous active model becomes the
 * recoverable last accepted model. */
enum zarc_result zarc_ai_activate(struct zarc_ai_gate *gate);
/* Restores the last accepted model when it still satisfies the profile, or
 * sets the explicit disabled state. Unsupported rollback is refused. */
enum zarc_result zarc_ai_rollback(struct zarc_ai_gate *gate, bool *restored);
enum zarc_result zarc_ai_disable(struct zarc_ai_gate *gate);
/* Advisory availability only; never gates deterministic operation. */
bool zarc_ai_advisory_available(const struct zarc_ai_gate *gate);
/* Independently allocated deterministic function continues whatever the
 * inference state is, including unavailable, expired, failed or disabled. */
bool zarc_ai_deterministic_continues(const struct zarc_ai_gate *gate);
/* Input policy: absent, stale, out-of-range or mismatched-preprocessing input
 * is reported UNAVAILABLE or LOW, never silently used. */
enum zarc_ai_quality zarc_ai_input_quality(const struct zarc_ai_gate *gate,
    const struct zarc_ai_input *input);
/* Output policy: identity, validity, confidence, advisory semantics and
 * timestamp freshness must hold; otherwise the output is unusable and counted.
 * A usable advisory is still advisory, never confirmed physical state. */
enum zarc_result zarc_ai_output_usable(struct zarc_ai_gate *gate,
    const struct zarc_ai_output *output, uint32_t now_ms);
/* Bounded on-device drift summary: reports when the configured deviation is
 * exceeded within the allocated delay and closes the summary at the retention
 * bound. */
enum zarc_result zarc_ai_drift_observe(struct zarc_ai_gate *gate,
    uint32_t deviation_ppm, uint32_t now_ms, bool *report);
#ifdef __cplusplus
}
#endif
#endif
