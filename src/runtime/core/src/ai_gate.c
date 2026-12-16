/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/ai_gate.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static bool named(const char *text) { return text != NULL && text[0] != '\0'; }

static bool hex_digest(const char *digest)
{
    size_t i;
    if (digest == NULL || strlen(digest) != ZARC_AI_DIGEST_MAX - 1u) return false;
    for (i = 0; i < ZARC_AI_DIGEST_MAX - 1u; i++) {
        char c = digest[i];
        bool ok = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
        if (!ok) return false;
    }
    return true;
}

static bool holds(const char *value, const char *expected)
{
    return named(value) && strcmp(value, expected) == 0;
}

static bool over(uint32_t observed, uint32_t budget)
{
    return observed > budget;
}

static bool model_satisfies_profile(const struct zarc_ai_gate *gate,
    const struct zarc_ai_model *model)
{
    const struct zarc_ai_profile *profile = &gate->profile;
    if (model->precision < 0 || model->precision >= ZARC_AI_PRECISION_COUNT)
        return false;
    if ((profile->precisions & (1u << model->precision)) == 0u) return false;
    if (model->security_epoch < profile->min_epoch) return false;
    return holds(model->runtime, profile->runtime) &&
        holds(model->schema_in, profile->schema_in) &&
        holds(model->schema_out, profile->schema_out) &&
        holds(model->preprocessing, profile->preprocessing);
}

enum zarc_result zarc_ai_init(struct zarc_ai_gate *gate,
    const struct zarc_ai_profile *profile, const char *firmware)
{
    if (gate == NULL || profile == NULL) return ZARC_INVALID;
    if (!named(profile->runtime) || !named(profile->schema_in) ||
        !named(profile->schema_out) || !named(profile->preprocessing) ||
        !named(profile->approval)) return ZARC_INVALID;
    if (profile->precisions == 0u ||
        (profile->precisions & ~((1u << ZARC_AI_PRECISION_COUNT) - 1u)) != 0u)
        return ZARC_INVALID;
    if (profile->budget.deadline_us == 0u || profile->min_confidence_ppm > 1000000u ||
        profile->min_confidence_ppm == 0u || profile->max_output_age_ms == 0u)
        return ZARC_INVALID;
    if (!named(firmware)) return ZARC_INVALID;
    memset(gate, 0, sizeof(*gate));
    gate->profile = *profile;
    copy_text(gate->firmware, ZARC_AI_SCHEMA_MAX, firmware);
    gate->configured = true;
    return ZARC_OK;
}

enum zarc_result zarc_ai_model_admit(struct zarc_ai_gate *gate,
    const struct zarc_ai_model *model)
{
    if (gate == NULL || model == NULL || !gate->configured) return ZARC_INVALID;
    if (!model->authenticity_verified) { gate->refusals++; return ZARC_DENIED; }
    if (!named(model->identity) || !named(model->provenance)) { gate->refusals++; return ZARC_INVALID; }
    if (!hex_digest(model->digest)) { gate->refusals++; return ZARC_INVALID; }
    if (model->precision < 0 || model->precision >= ZARC_AI_PRECISION_COUNT ||
        (gate->profile.precisions & (1u << model->precision)) == 0u) {
        gate->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    if (!holds(model->runtime, gate->profile.runtime) ||
        !holds(model->schema_in, gate->profile.schema_in) ||
        !holds(model->schema_out, gate->profile.schema_out) ||
        !holds(model->preprocessing, gate->profile.preprocessing)) {
        gate->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    if (model->security_epoch < gate->profile.min_epoch) { gate->refusals++; return ZARC_DENIED; }
    gate->admitted = *model;
    gate->has_admitted = true;
    gate->admissions++;
    return ZARC_OK;
}

enum zarc_result zarc_ai_measure(struct zarc_ai_gate *gate,
    const struct zarc_ai_budget *observed)
{
    const struct zarc_ai_budget *budget;
    if (gate == NULL || observed == NULL || !gate->configured) return ZARC_INVALID;
    budget = &gate->profile.budget;
    if (over(observed->peak_memory_kib, budget->peak_memory_kib) ||
        over(observed->storage_kib, budget->storage_kib) ||
        over(observed->deadline_us, budget->deadline_us) ||
        over(observed->energy_mj, budget->energy_mj) ||
        over(observed->concurrency, budget->concurrency)) {
        gate->refusals++;
        return ZARC_FULL;
    }
    gate->observed = *observed;
    return ZARC_OK;
}

enum zarc_result zarc_ai_activate(struct zarc_ai_gate *gate)
{
    if (gate == NULL || !gate->configured) return ZARC_INVALID;
    if (!gate->has_admitted) return ZARC_INVALID;
    if (gate->observed.deadline_us == 0u) return ZARC_UNAVAILABLE;
    if (!model_satisfies_profile(gate, &gate->admitted)) return ZARC_INCOMPATIBLE;
    if (gate->has_active) {
        gate->last_accepted = gate->active;
        gate->has_last_accepted = true;
    }
    gate->active = gate->admitted;
    gate->has_active = true;
    gate->has_admitted = false;
    gate->disabled = false;
    gate->activations++;
    return ZARC_OK;
}

enum zarc_result zarc_ai_rollback(struct zarc_ai_gate *gate, bool *restored)
{
    if (gate == NULL || !gate->configured) return ZARC_INVALID;
    if (restored != NULL) *restored = false;
    if (!gate->has_last_accepted) {
        /* No accepted predecessor: the explicit disabled state is recoverable. */
        gate->has_active = false;
        gate->disabled = true;
        gate->rollbacks++;
        return ZARC_OK;
    }
    if (!model_satisfies_profile(gate, &gate->last_accepted)) return ZARC_INCOMPATIBLE;
    gate->active = gate->last_accepted;
    gate->has_active = true;
    gate->disabled = false;
    gate->has_last_accepted = false;
    gate->rollbacks++;
    if (restored != NULL) *restored = true;
    return ZARC_OK;
}

enum zarc_result zarc_ai_disable(struct zarc_ai_gate *gate)
{
    if (gate == NULL || !gate->configured) return ZARC_INVALID;
    gate->has_active = false;
    gate->disabled = true;
    return ZARC_OK;
}

bool zarc_ai_advisory_available(const struct zarc_ai_gate *gate)
{
    return gate != NULL && gate->configured && gate->has_active && !gate->disabled;
}

bool zarc_ai_deterministic_continues(const struct zarc_ai_gate *gate)
{
    /* Deliberately independent of gate state: unavailable, failed, expired or
     * disabled inference never suspends an allocated deterministic function. */
    (void)gate;
    return true;
}

enum zarc_ai_quality zarc_ai_input_quality(const struct zarc_ai_gate *gate,
    const struct zarc_ai_input *input)
{
    if (gate == NULL || input == NULL || !gate->configured) return ZARC_AI_QUALITY_UNAVAILABLE;
    if (!zarc_ai_advisory_available(gate)) return ZARC_AI_QUALITY_UNAVAILABLE;
    if (!input->present || !named(input->source)) return ZARC_AI_QUALITY_UNAVAILABLE;
    if (input->age_ms > input->max_age_ms) return ZARC_AI_QUALITY_UNAVAILABLE;
    if (input->value < input->min_value || input->value > input->max_value)
        return ZARC_AI_QUALITY_UNAVAILABLE;
    if (!holds(input->preprocessing, gate->profile.preprocessing))
        return ZARC_AI_QUALITY_LOW;
    if (!named(input->provenance) || !named(input->units)) return ZARC_AI_QUALITY_LOW;
    return ZARC_AI_QUALITY_USABLE;
}

enum zarc_result zarc_ai_output_usable(struct zarc_ai_gate *gate,
    const struct zarc_ai_output *output, uint32_t now_ms)
{
    if (gate == NULL || output == NULL || !gate->configured) return ZARC_INVALID;
    if (!zarc_ai_advisory_available(gate)) { gate->unusable++; return ZARC_UNAVAILABLE; }
    if (!output->valid || !output->advisory) { gate->unusable++; return ZARC_DENIED; }
    if (!holds(output->provider, gate->profile.runtime) ||
        !holds(output->model, gate->active.identity)) { gate->unusable++; return ZARC_INCOMPATIBLE; }
    if (output->confidence_ppm < gate->profile.min_confidence_ppm ||
        output->confidence_ppm > 1000000u) { gate->unusable++; return ZARC_DENIED; }
    if (now_ms - output->timestamp_ms > gate->profile.max_output_age_ms) {
        gate->unusable++;
        return ZARC_EXPIRED;
    }
    return ZARC_OK;
}

enum zarc_result zarc_ai_drift_observe(struct zarc_ai_gate *gate,
    uint32_t deviation_ppm, uint32_t now_ms, bool *report)
{
    if (gate == NULL || !gate->configured) return ZARC_INVALID;
    if (report != NULL) *report = false;
    if (!gate->profile.drift_retention_ms || !gate->profile.drift_threshold_ppm)
        return ZARC_UNAVAILABLE;
    if (gate->drift_open && now_ms - gate->drift_start_ms > gate->profile.drift_retention_ms) {
        /* Retention bound reached: the bounded summary closes. */
        gate->drift_open = false;
        return ZARC_OK;
    }
    if (!gate->drift_open) {
        gate->drift_open = true;
        gate->drift_start_ms = now_ms;
        gate->drift_peak_ppm = 0u;
    }
    if (deviation_ppm > gate->drift_peak_ppm) gate->drift_peak_ppm = deviation_ppm;
    if (deviation_ppm > gate->profile.drift_threshold_ppm) {
        if (report != NULL) *report = true;
        gate->drift_reports++;
    }
    return ZARC_OK;
}
