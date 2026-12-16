/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/advisory_inference.h"

static struct zarc_advisory_descriptor *find_input(
    struct zarc_advisory_engine *engine, uint32_t id)
{
    size_t i;
    for (i = 0; i < engine->input_count && i < ZARC_ADVISORY_INPUTS; i++)
        if (engine->inputs[i].id == id) return &engine->inputs[i];
    return NULL;
}

static bool model_outstanding(const struct zarc_advisory_engine *engine,
    uint32_t model_identity)
{
    size_t i;
    for (i = 0; i < engine->output_count && i < ZARC_ADVISORY_OUTPUTS; i++)
        if (engine->outputs[i].model_identity == model_identity) return true;
    return false;
}

static void drop_outputs(struct zarc_advisory_engine *engine)
{
    engine->output_count = 0u;
}

enum zarc_result zarc_advisory_configure(struct zarc_advisory_engine *engine,
    uint32_t min_confidence, uint32_t max_age_ms)
{
    if (engine == NULL) return ZARC_INVALID;
    /* Confidence is a percentage-scale policy and the validity limit has to be
     * stated, otherwise "usable" and "expired" would both be meaningless. */
    if (min_confidence == 0u || min_confidence > 100u || max_age_ms == 0u)
        return ZARC_INVALID;
    if (engine->configured) return ZARC_CONFLICT;
    engine->min_confidence = min_confidence;
    engine->max_age_ms = max_age_ms;
    engine->provider_epoch = 1u;
    engine->configured = true;
    /* Configuration is the admission of the provider for this allocation. */
    engine->available = true;
    return ZARC_OK;
}

enum zarc_result zarc_advisory_declare(struct zarc_advisory_engine *engine,
    const struct zarc_advisory_descriptor *descriptor)
{
    if (engine == NULL || descriptor == NULL) return ZARC_INVALID;
    if (!engine->configured) {
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* Provenance, units and preprocessing identity are what a sample is judged
     * on, so a declaration without them could never be checked. */
    if (descriptor->id == 0u || descriptor->provenance == 0u ||
        descriptor->units == 0u || descriptor->preprocessing == 0u)
        return ZARC_INVALID;
    /* An empty or inverted range would make every value "in range" or none. */
    if (descriptor->min_value >= descriptor->max_value) return ZARC_INVALID;
    if (find_input(engine, descriptor->id) != NULL) {
        engine->conflicts++;
        return ZARC_CONFLICT;
    }
    if (engine->input_count >= ZARC_ADVISORY_INPUTS) return ZARC_FULL;
    engine->inputs[engine->input_count] = *descriptor;
    engine->input_count++;
    return ZARC_OK;
}

enum zarc_result zarc_advisory_check(struct zarc_advisory_engine *engine,
    const struct zarc_advisory_sample *sample, uint32_t now_ms,
    enum zarc_advisory_quality *quality)
{
    const struct zarc_advisory_descriptor *descriptor;
    uint32_t age;
    if (engine == NULL || sample == NULL || quality == NULL) return ZARC_INVALID;
    if (!engine->configured) {
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    *quality = ZARC_ADVISORY_MISSING;
    descriptor = find_input(engine, sample->id);
    if (descriptor == NULL) {
        engine->refusals++;
        return ZARC_UNKNOWN;
    }
    /* Data the policy does not put in scope never reaches inference as if it
     * were a normal input. */
    if (!descriptor->in_scope) {
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* A sample produced by another preprocessing pipeline or in another unit is
     * a different quantity; it is usable only at reduced quality. */
    if (sample->preprocessing != descriptor->preprocessing ||
        sample->units != descriptor->units) {
        *quality = ZARC_ADVISORY_LOW;
        engine->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    /* A sample cannot come from the future of the caller's clock. */
    if (sample->timestamp_ms == 0u || now_ms < sample->timestamp_ms) {
        engine->refusals++;
        return ZARC_INVALID;
    }
    age = (uint32_t)(now_ms - sample->timestamp_ms);
    if (age > engine->max_age_ms) {
        *quality = ZARC_ADVISORY_LOW;
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* Out of the approved range the value describes something the model was not
     * approved for, so it stays low quality even though it arrived intact. */
    if (sample->value < descriptor->min_value || sample->value > descriptor->max_value) {
        *quality = ZARC_ADVISORY_LOW;
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    *quality = ZARC_ADVISORY_GOOD;
    return ZARC_OK;
}

enum zarc_result zarc_advisory_offer(struct zarc_advisory_engine *engine,
    const struct zarc_advisory_output *output, uint32_t now_ms)
{
    if (engine == NULL || output == NULL) return ZARC_INVALID;
    if (!engine->configured) {
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    if (!engine->available) {
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* Without provider and model identity the output cannot be attributed. */
    if (output->provider_identity == 0u || output->model_identity == 0u)
        return ZARC_INVALID;
    /* An output that does not declare itself advisory is claiming authority
     * this path does not have. */
    if (!output->advisory) {
        engine->refusals++;
        return ZARC_DENIED;
    }
    /* A provider restart invalidates work begun under the previous generation. */
    if (output->epoch != engine->provider_epoch) {
        engine->expired++;
        return ZARC_EXPIRED;
    }
    if (output->timestamp_ms == 0u || now_ms < output->timestamp_ms)
        return ZARC_INVALID;
    if (output->confidence > 100u) return ZARC_INVALID;
    if (model_outstanding(engine, output->model_identity)) {
        engine->conflicts++;
        return ZARC_CONFLICT;
    }
    /* The outstanding set is bounded: overload refuses rather than growing. */
    if (engine->output_count >= ZARC_ADVISORY_OUTPUTS) return ZARC_FULL;
    engine->outputs[engine->output_count] = *output;
    engine->output_count++;
    engine->accepted++;
    return ZARC_OK;
}

enum zarc_result zarc_advisory_take(struct zarc_advisory_engine *engine,
    uint32_t now_ms, struct zarc_advisory_result *result)
{
    size_t i;
    size_t oldest = 0u;
    uint32_t age;
    if (engine == NULL || result == NULL) return ZARC_INVALID;
    if (!engine->configured) {
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* Expire everything that aged out, keeping the rest in arrival order. */
    i = 0u;
    while (i < engine->output_count && i < ZARC_ADVISORY_OUTPUTS) {
        uint32_t waited;
        if (now_ms < engine->outputs[i].timestamp_ms) return ZARC_INVALID;
        waited = (uint32_t)(now_ms - engine->outputs[i].timestamp_ms);
        if (waited > engine->max_age_ms) {
            size_t j;
            for (j = i; j + 1u < engine->output_count; j++)
                engine->outputs[j] = engine->outputs[j + 1u];
            engine->output_count--;
            engine->expired++;
            continue;
        }
        i++;
    }
    if (engine->output_count == 0u) return ZARC_UNAVAILABLE;

    for (i = 1u; i < engine->output_count; i++)
        if (engine->outputs[i].timestamp_ms < engine->outputs[oldest].timestamp_ms)
            oldest = i;

    age = (uint32_t)(now_ms - engine->outputs[oldest].timestamp_ms);
    result->provider_identity = engine->outputs[oldest].provider_identity;
    result->model_identity = engine->outputs[oldest].model_identity;
    result->confidence = engine->outputs[oldest].confidence;
    result->value = engine->outputs[oldest].value;
    result->provider = engine->outputs[oldest].provider;
    result->age_ms = age;
    /* The advisory flag is unconditional: a consumer can never read this as
     * confirmed physical state. */
    result->advisory = true;
    if (engine->outputs[oldest].confidence >= engine->min_confidence) {
        result->quality = ZARC_ADVISORY_GOOD;
        result->usable = true;
    } else {
        result->quality = ZARC_ADVISORY_LOW;
        result->usable = false;
    }

    for (i = oldest; i + 1u < engine->output_count; i++)
        engine->outputs[i] = engine->outputs[i + 1u];
    engine->output_count--;
    return ZARC_OK;
}

enum zarc_result zarc_advisory_restart(struct zarc_advisory_engine *engine,
    uint32_t provider_epoch)
{
    if (engine == NULL) return ZARC_INVALID;
    if (!engine->configured) {
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* The epoch is a generation: it only ever moves forward. */
    if (provider_epoch <= engine->provider_epoch) return ZARC_CONFLICT;
    engine->provider_epoch = provider_epoch;
    drop_outputs(engine);
    engine->restarts++;
    engine->available = true;
    return ZARC_OK;
}

enum zarc_result zarc_advisory_provider(struct zarc_advisory_engine *engine,
    bool available)
{
    if (engine == NULL) return ZARC_INVALID;
    if (!engine->configured) {
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* A withdrawn provider's outstanding advice is no longer backed by it. */
    if (!available) drop_outputs(engine);
    engine->available = available;
    return ZARC_OK;
}

enum zarc_result zarc_advisory_deterministic(struct zarc_advisory_engine *engine)
{
    if (engine == NULL) return ZARC_INVALID;
    if (!engine->configured) {
        engine->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* Independent of provider availability, outstanding output and overload:
     * deterministic operation is allocated separately and is never gated here. */
    engine->deterministic++;
    return ZARC_OK;
}
