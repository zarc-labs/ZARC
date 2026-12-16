/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/ai_gate.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static const char *digest_for(char c)
{
    static char text[ZARC_AI_DIGEST_MAX];
    static const char hex[] = "0123456789abcdef";
    size_t i;
    for (i = 0; i + 1u < ZARC_AI_DIGEST_MAX; i++)
        text[i] = hex[((unsigned char)c + i) % 16u];
    text[ZARC_AI_DIGEST_MAX - 1u] = '\0';
    return text;
}

static struct zarc_ai_profile make_profile(void)
{
    struct zarc_ai_profile profile;
    memset(&profile, 0, sizeof(profile));
    strcpy(profile.runtime, "ort-1.18");
    strcpy(profile.schema_in, "vin-float32");
    strcpy(profile.schema_out, "rul-float32");
    strcpy(profile.preprocessing, "scaler-3");
    profile.precisions = (1u << ZARC_AI_FLOAT32) | (1u << ZARC_AI_INT8);
    profile.min_epoch = 2u;
    profile.min_confidence_ppm = 600000u;
    profile.max_output_age_ms = 500u;
    profile.drift_threshold_ppm = 50000u;
    profile.drift_delay_ms = 200u;
    profile.drift_retention_ms = 60000u;
    profile.budget.peak_memory_kib = 4096u;
    profile.budget.storage_kib = 8192u;
    profile.budget.deadline_us = 9000u;
    profile.budget.energy_mj = 120u;
    profile.budget.concurrency = 1u;
    profile.budget.uncertainty_ppm = 1000u;
    strcpy(profile.approval, "AN-AI-7");
    return profile;
}

static struct zarc_ai_model make_model(char tag)
{
    struct zarc_ai_model model;
    memset(&model, 0, sizeof(model));
    strcpy(model.identity, tag == 'a' ? "model-a" : "model-b");
    strcpy(model.digest, digest_for(tag));
    strcpy(model.schema_in, "vin-float32");
    strcpy(model.schema_out, "rul-float32");
    strcpy(model.preprocessing, "scaler-3");
    strcpy(model.runtime, "ort-1.18");
    strcpy(model.provenance, "registry-2026-11");
    model.precision = ZARC_AI_FLOAT32;
    model.security_epoch = 3u;
    model.authenticity_verified = true;
    return model;
}

static struct zarc_ai_output make_output(const char *model, uint32_t confidence, uint32_t at)
{
    struct zarc_ai_output output;
    memset(&output, 0, sizeof(output));
    strcpy(output.provider, "ort-1.18");
    strcpy(output.model, model);
    output.timestamp_ms = at;
    output.confidence_ppm = confidence;
    output.valid = true;
    output.advisory = true;
    return output;
}

static void test_init_and_admission(void)
{
    struct zarc_ai_gate gate;
    struct zarc_ai_profile profile = make_profile();
    struct zarc_ai_model model = make_model('a');

    profile.approval[0] = '\0';
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_INVALID);
    profile = make_profile();
    profile.budget.deadline_us = 0u;
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_INVALID);
    profile = make_profile();
    profile.min_confidence_ppm = 0u;
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_INVALID);
    profile = make_profile();
    profile.precisions = 0u;
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_INVALID);
    profile = make_profile();
    CHECK(zarc_ai_init(&gate, &profile, "") == ZARC_INVALID);
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_OK);
    CHECK(strcmp(gate.firmware, "fw-1") == 0);
    CHECK(!zarc_ai_advisory_available(&gate));

    model.authenticity_verified = false;
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_DENIED);
    model = make_model('a');
    model.digest[4] = 'q';
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_INVALID);
    model = make_model('a');
    model.digest[strlen(model.digest) - 1u] = '\0';
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_INVALID);
    model = make_model('a');
    strcpy(model.schema_out, "rul-int8");
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_INCOMPATIBLE);
    model = make_model('a');
    strcpy(model.runtime, "ort-2.0");
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_INCOMPATIBLE);
    model = make_model('a');
    model.precision = ZARC_AI_INT16;
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_INCOMPATIBLE);
    model = make_model('a');
    model.security_epoch = 1u;
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_DENIED);
    model = make_model('a');
    model.provenance[0] = '\0';
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_INVALID);
    model = make_model('a');
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_OK);
    CHECK(gate.admissions == 1u);
    /* Admission alone does not make the model active. */
    CHECK(!zarc_ai_advisory_available(&gate));
}

static void test_measure_and_activate(void)
{
    struct zarc_ai_gate gate;
    struct zarc_ai_profile profile = make_profile();
    struct zarc_ai_budget observed;
    struct zarc_ai_model first = make_model('a'), second = make_model('b');
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_OK);
    CHECK(zarc_ai_model_admit(&gate, &first) == ZARC_OK);

    /* Activation without a declared measurement is not possible. */
    CHECK(zarc_ai_activate(&gate) == ZARC_UNAVAILABLE);

    memset(&observed, 0, sizeof(observed));
    observed.peak_memory_kib = 2048u;
    observed.storage_kib = 4096u;
    observed.deadline_us = 8000u;
    observed.energy_mj = 100u;
    observed.concurrency = 1u;
    observed.uncertainty_ppm = 500u;
    CHECK(zarc_ai_measure(&gate, &observed) == ZARC_OK);

    observed.peak_memory_kib = 4097u;
    CHECK(zarc_ai_measure(&gate, &observed) == ZARC_FULL);
    observed.peak_memory_kib = 2048u;
    CHECK(zarc_ai_measure(&gate, &observed) == ZARC_OK);

    CHECK(zarc_ai_activate(&gate) == ZARC_OK);
    CHECK(zarc_ai_advisory_available(&gate));
    CHECK(zarc_ai_deterministic_continues(&gate));
    CHECK(zarc_ai_deterministic_continues(NULL));

    /* A second admitted model replaces the active one; the first is retained. */
    CHECK(zarc_ai_model_admit(&gate, &second) == ZARC_OK);
    CHECK(zarc_ai_activate(&gate) == ZARC_OK);
    CHECK(strcmp(gate.active.identity, "model-b") == 0);
    CHECK(gate.has_last_accepted);
    CHECK(strcmp(gate.last_accepted.identity, "model-a") == 0);
}

static void test_rollback_and_disable(void)
{
    struct zarc_ai_gate gate;
    struct zarc_ai_profile profile = make_profile();
    struct zarc_ai_budget observed;
    struct zarc_ai_model first = make_model('a'), second = make_model('b');
    bool restored = false;
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_OK);
    memset(&observed, 0, sizeof(observed));
    observed.peak_memory_kib = 1024u;
    observed.storage_kib = 2048u;
    observed.deadline_us = 7000u;
    observed.energy_mj = 80u;
    observed.concurrency = 1u;
    CHECK(zarc_ai_measure(&gate, &observed) == ZARC_OK);

    CHECK(zarc_ai_model_admit(&gate, &first) == ZARC_OK);
    CHECK(zarc_ai_activate(&gate) == ZARC_OK);
    CHECK(zarc_ai_model_admit(&gate, &second) == ZARC_OK);
    CHECK(zarc_ai_activate(&gate) == ZARC_OK);

    CHECK(zarc_ai_rollback(&gate, &restored) == ZARC_OK);
    CHECK(restored);
    CHECK(strcmp(gate.active.identity, "model-a") == 0);

    /* Nothing accepted remains: rollback yields the explicit disabled state. */
    CHECK(zarc_ai_rollback(&gate, &restored) == ZARC_OK);
    CHECK(!restored);
    CHECK(gate.disabled);
    CHECK(!zarc_ai_advisory_available(&gate));
    /* Deterministic operation is unaffected by a disabled model. */
    CHECK(zarc_ai_deterministic_continues(&gate));

    /* An unsupported rollback is refused, not approximated. */
    CHECK(zarc_ai_model_admit(&gate, &first) == ZARC_OK);
    CHECK(zarc_ai_activate(&gate) == ZARC_OK);
    gate.last_accepted = first;
    gate.last_accepted.security_epoch = 1u;
    gate.has_last_accepted = true;
    CHECK(zarc_ai_rollback(&gate, &restored) == ZARC_INCOMPATIBLE);
    CHECK(strcmp(gate.active.identity, "model-a") == 0);

    CHECK(zarc_ai_disable(&gate) == ZARC_OK);
    CHECK(!zarc_ai_advisory_available(&gate));
}

static void test_input_and_output_policy(void)
{
    struct zarc_ai_gate gate;
    struct zarc_ai_profile profile = make_profile();
    struct zarc_ai_budget observed;
    struct zarc_ai_model model = make_model('a');
    struct zarc_ai_input input;
    struct zarc_ai_output output;
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_OK);
    memset(&observed, 0, sizeof(observed));
    observed.peak_memory_kib = 1024u;
    observed.storage_kib = 2048u;
    observed.deadline_us = 7000u;
    observed.energy_mj = 80u;
    observed.concurrency = 1u;
    CHECK(zarc_ai_measure(&gate, &observed) == ZARC_OK);
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_OK);
    CHECK(zarc_ai_activate(&gate) == ZARC_OK);

    memset(&input, 0, sizeof(input));
    CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_UNAVAILABLE);
    strcpy(input.source, "vin-bus");
    strcpy(input.provenance, "frame-77");
    strcpy(input.units, "km/h");
    strcpy(input.preprocessing, "scaler-3");
    input.value = 50;
    input.min_value = 0;
    input.max_value = 200;
    input.age_ms = 20u;
    input.max_age_ms = 100u;
    input.present = true;
    CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_USABLE);

    input.present = false;
    CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_UNAVAILABLE);
    input.present = true;
    input.age_ms = 101u;
    CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_UNAVAILABLE);
    input.age_ms = 20u;
    input.value = 201;
    CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_UNAVAILABLE);
    input.value = 50;
    strcpy(input.preprocessing, "scaler-2");
    CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_LOW);
    strcpy(input.preprocessing, "scaler-3");
    input.units[0] = '\0';
    CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_LOW);

    output = make_output("model-a", 800000u, 1000u);
    CHECK(zarc_ai_output_usable(&gate, &output, 1200u) == ZARC_OK);
    output.advisory = false;
    CHECK(zarc_ai_output_usable(&gate, &output, 1200u) == ZARC_DENIED);
    output.advisory = true;
    output.model[0] = 'x';
    CHECK(zarc_ai_output_usable(&gate, &output, 1200u) == ZARC_INCOMPATIBLE);
    output = make_output("model-a", 599999u, 1000u);
    CHECK(zarc_ai_output_usable(&gate, &output, 1200u) == ZARC_DENIED);
    output = make_output("model-a", 900000u, 1000u);
    CHECK(zarc_ai_output_usable(&gate, &output, 1501u) == ZARC_EXPIRED);
    CHECK(zarc_ai_output_usable(&gate, &output, 1000u) == ZARC_OK);
    CHECK(gate.unusable >= 4u);

    CHECK(zarc_ai_disable(&gate) == ZARC_OK);
    output = make_output("model-a", 900000u, 1000u);
    CHECK(zarc_ai_output_usable(&gate, &output, 1100u) == ZARC_UNAVAILABLE);
    CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_UNAVAILABLE);
}

static void test_drift_summary(void)
{
    struct zarc_ai_gate gate;
    struct zarc_ai_profile profile = make_profile();
    bool report = true;
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_OK);
    CHECK(zarc_ai_drift_observe(&gate, 10000u, 100u, &report) == ZARC_OK);
    CHECK(!report);
    CHECK(zarc_ai_drift_observe(&gate, 60000u, 250u, &report) == ZARC_OK);
    CHECK(report);
    CHECK(gate.drift_reports == 1u);
    CHECK(gate.drift_peak_ppm == 60000u);
    /* Retention bound closes the bounded summary. */
    CHECK(zarc_ai_drift_observe(&gate, 60000u, 100000u, &report) == ZARC_OK);
    CHECK(!report);
    CHECK(!gate.drift_open);
}

int main(void)
{
    test_init_and_admission();
    test_measure_and_activate();
    test_rollback_and_disable();
    test_input_and_output_policy();
    test_drift_summary();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-AI-GATE PASS\n");
    return 0;
}
