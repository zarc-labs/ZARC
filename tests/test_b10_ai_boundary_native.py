# SPDX-License-Identifier: Apache-2.0
"""B10 locally runnable checks of the runtime advisory AI boundary modules.

These fixtures compile the owned runtime sources (ai_gate.c and
advisory_inference.c) with a host C compiler and verify the B10 acceptance
criteria directly: advisory-only authority, refusals of unapproved models and
unapproved inputs, output identity/freshness/confidence enforcement, model
rollback recovery, bounded drift summaries and deterministic independence.

No network and no target hardware is involved. These are software checks of a
reference gate implementation; they are not physical or automotive safety
assurance results.
"""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "src" / "runtime" / "core"

DRIVER = r'''
/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/ai_gate.h"
#include "zarc/advisory_inference.h"
#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static const char *digest_for(char c)
{
    static char text[ZARC_AI_DIGEST_MAX];
    size_t i;
    for (i = 0; i + 1u < ZARC_AI_DIGEST_MAX; i++)
        text[i] = "0123456789abcdef"[(unsigned char)c % 16u];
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
    profile.budget.energy_mj = 500u;
    profile.budget.concurrency = 1u;
    strcpy(profile.approval, "approval-1");
    return profile;
}

static struct zarc_ai_model make_model(char c)
{
    struct zarc_ai_model model;
    char identity[16];
    memset(&model, 0, sizeof(model));
    snprintf(identity, sizeof(identity), "model-%c", c);
    strcpy(model.identity, identity);
    strcpy(model.digest, digest_for(c));
    strcpy(model.schema_in, "vin-float32");
    strcpy(model.schema_out, "rul-float32");
    strcpy(model.preprocessing, "scaler-3");
    strcpy(model.runtime, "ort-1.18");
    strcpy(model.provenance, "supplier-1");
    model.precision = ZARC_AI_FLOAT32;
    model.security_epoch = 2u;
    model.authenticity_verified = true;
    return model;
}

static void gate_refusals(void)
{
    struct zarc_ai_gate gate;
    struct zarc_ai_profile profile = make_profile();
    struct zarc_ai_model model = make_model('a');
    struct zarc_ai_budget budget;

    CHECK(zarc_ai_init(&gate, NULL, "fw-1") == ZARC_INVALID);
    profile.approval[0] = '\0';
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_INVALID);
    profile.approval[0] = '\0';
    CHECK(zarc_ai_init(&gate, &profile, "") == ZARC_INVALID);
    profile = make_profile();
    CHECK(zarc_ai_init(&gate, &profile, "fw-1") == ZARC_OK);

    /* Unapproved model artifacts are refused, and each refusal is counted. */
    model.authenticity_verified = false;
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_DENIED);
    model.authenticity_verified = true;
    strcpy(model.digest, "short");
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_INVALID);
    strcpy(model.digest, digest_for('a'));
    strcpy(model.digest, "ZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZ");
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_INVALID);
    strcpy(model.digest, digest_for('a'));
    strcpy(model.schema_out, "other-schema");
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_INCOMPATIBLE);
    strcpy(model.schema_out, "rul-float32");
    model.precision = ZARC_AI_INT16;
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_INCOMPATIBLE);
    model.precision = ZARC_AI_FLOAT32;
    model.security_epoch = 1u;
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_DENIED);
    model.security_epoch = 2u;
    CHECK(zarc_ai_model_admit(&gate, &model) == ZARC_OK);
    CHECK(gate.refusals == 6u && gate.admissions == 1u);

    /* Budget refusal is measured, not assumed. */
    memset(&budget, 0, sizeof(budget));
    budget.peak_memory_kib = 4097u;
    CHECK(zarc_ai_measure(&gate, &budget) == ZARC_FULL);
    budget.peak_memory_kib = 4096u;
    budget.deadline_us = 9000u;
    CHECK(zarc_ai_measure(&gate, &budget) == ZARC_OK);

    /* Activation without a measurement is unavailable, not guessed. */
    {
        struct zarc_ai_gate fresh;
        fresh = gate;
        memset(&fresh.observed, 0, sizeof(fresh.observed));
        fresh.has_admitted = true;
        CHECK(zarc_ai_activate(&fresh) == ZARC_UNAVAILABLE);
    }
    CHECK(zarc_ai_activate(&gate) == ZARC_OK);

    /* Output policy: every unapproved output form is refused and counted. */
    {
        struct zarc_ai_output output;
        memset(&output, 0, sizeof(output));
        strcpy(output.provider, "ort-1.18");
        strcpy(output.model, "model-a");
        output.timestamp_ms = 900u;
        output.confidence_ppm = 700000u;
        output.valid = true;
        output.advisory = true;
        output.advisory = false;
        CHECK(zarc_ai_output_usable(&gate, &output, 1000u) == ZARC_DENIED);
        output.advisory = true;
        strcpy(output.provider, "other-runtime");
        CHECK(zarc_ai_output_usable(&gate, &output, 1000u) == ZARC_INCOMPATIBLE);
        strcpy(output.provider, "ort-1.18");
        strcpy(output.model, "model-b");
        CHECK(zarc_ai_output_usable(&gate, &output, 1000u) == ZARC_INCOMPATIBLE);
        strcpy(output.model, "model-a");
        output.confidence_ppm = 599999u;
        CHECK(zarc_ai_output_usable(&gate, &output, 1000u) == ZARC_DENIED);
        output.confidence_ppm = 1000001u;
        CHECK(zarc_ai_output_usable(&gate, &output, 1000u) == ZARC_DENIED);
        output.confidence_ppm = 700000u;
        output.timestamp_ms = 100u;
        CHECK(zarc_ai_output_usable(&gate, &output, 1000u) == ZARC_EXPIRED);
        output.timestamp_ms = 900u;
        output.valid = false;
        CHECK(zarc_ai_output_usable(&gate, &output, 1000u) == ZARC_DENIED);
        output.valid = true;
        CHECK(zarc_ai_output_usable(&gate, &output, 1000u) == ZARC_OK);
        CHECK(gate.unusable == 7u);
    }

    /* Input policy: missing, stale and out-of-range input is never usable. */
    {
        struct zarc_ai_input input;
        memset(&input, 0, sizeof(input));
        strcpy(input.source, "sensor-1");
        strcpy(input.provenance, "supplier-1");
        strcpy(input.units, "kPa");
        strcpy(input.preprocessing, "scaler-3");
        input.max_age_ms = 100u;
        input.min_value = 0;
        input.max_value = 10;
        input.value = 5;
        input.present = true;
        input.present = false;
        CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_UNAVAILABLE);
        input.present = true;
        input.age_ms = 200u;
        CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_UNAVAILABLE);
        input.age_ms = 0u;
        input.value = 50;
        CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_UNAVAILABLE);
        input.value = 5;
        strcpy(input.preprocessing, "other-scaler");
        CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_LOW);
        strcpy(input.preprocessing, "scaler-3");
        input.units[0] = '\0';
        CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_LOW);
        strcpy(input.units, "kPa");
        CHECK(zarc_ai_input_quality(&gate, &input) == ZARC_AI_QUALITY_USABLE);
    }

    /* Deterministic operation is independent of every inference state. */
    CHECK(zarc_ai_deterministic_continues(&gate));
    CHECK(zarc_ai_disable(&gate) == ZARC_OK);
    CHECK(!zarc_ai_advisory_available(&gate));
    CHECK(zarc_ai_deterministic_continues(&gate));

    /* Rollback recovers the last accepted model, then the disabled state. */
    {
        struct zarc_ai_gate two;
        bool restored = false;
        struct zarc_ai_budget measured;
        two = gate;
        two.has_active = false;
        two.disabled = false;
        two.has_last_accepted = false;
        strcpy(two.profile.approval, "approval-1");
        {
            struct zarc_ai_model b = make_model('b');
            struct zarc_ai_model c = make_model('c');
            CHECK(zarc_ai_model_admit(&two, &b) == ZARC_OK);
            CHECK(zarc_ai_activate(&two) == ZARC_OK); /* no predecessor yet */
            CHECK(zarc_ai_model_admit(&two, &c) == ZARC_OK);
            CHECK(zarc_ai_activate(&two) == ZARC_OK); /* 'b' becomes recoverable */
        }
        CHECK(zarc_ai_rollback(&two, &restored) == ZARC_OK);
        CHECK(restored && two.has_active && !two.disabled);
        CHECK(strcmp(two.active.identity, "model-b") == 0);
        CHECK(zarc_ai_rollback(&two, &restored) == ZARC_OK);
        CHECK(!restored && !two.has_active && two.disabled);
        CHECK(zarc_ai_deterministic_continues(&two));
        memset(&measured, 0, sizeof(measured));
        measured.deadline_us = 9000u;
        CHECK(zarc_ai_measure(&two, &measured) == ZARC_OK);
    }

    /* Bounded drift summary and its unconfigured refusal. */
    {
        struct zarc_ai_gate drift;
        bool report = false;
        struct zarc_ai_profile plain = make_profile();
        plain.drift_threshold_ppm = 0u;
        plain.drift_retention_ms = 0u;
        CHECK(zarc_ai_init(&drift, &plain, "fw-1") == ZARC_OK);
        CHECK(zarc_ai_drift_observe(&drift, 60000u, 100u, &report) == ZARC_UNAVAILABLE);
        CHECK(!report);
        CHECK(zarc_ai_init(&drift, &profile, "fw-1") == ZARC_OK);
        CHECK(zarc_ai_drift_observe(&drift, 10000u, 100u, &report) == ZARC_OK);
        CHECK(!report);
        CHECK(zarc_ai_drift_observe(&drift, 60000u, 250u, &report) == ZARC_OK);
        CHECK(report && drift.drift_reports == 1u && drift.drift_peak_ppm == 60000u);
        CHECK(zarc_ai_drift_observe(&drift, 60000u, 100000u, &report) == ZARC_OK);
        CHECK(!drift.drift_open);
    }
}

static void advisory_boundary(void)
{
    struct zarc_advisory_engine engine;
    struct zarc_advisory_descriptor descriptor;
    struct zarc_advisory_sample sample;
    struct zarc_advisory_output output;
    struct zarc_advisory_result result;
    enum zarc_advisory_quality quality;

    memset(&engine, 0, sizeof(engine));
    memset(&descriptor, 0, sizeof(descriptor));
    descriptor.id = 1u;
    descriptor.provenance = 1u;
    descriptor.units = 1u;
    descriptor.preprocessing = 1u;
    descriptor.min_value = 0u;
    descriptor.max_value = 10u;
    descriptor.in_scope = true;

    /* Nothing is accepted before the provider allocation is configured. */
    CHECK(zarc_advisory_declare(&engine, &descriptor) == ZARC_UNAVAILABLE);
    CHECK(zarc_advisory_configure(&engine, 0u, 100u) == ZARC_INVALID);
    CHECK(zarc_advisory_configure(&engine, 101u, 100u) == ZARC_INVALID);
    CHECK(zarc_advisory_configure(&engine, 50u, 0u) == ZARC_INVALID);
    CHECK(zarc_advisory_configure(&engine, 50u, 100u) == ZARC_OK);
    CHECK(zarc_advisory_configure(&engine, 50u, 100u) == ZARC_CONFLICT);

    /* Declarations without provenance identity or with an empty range fail. */
    descriptor.provenance = 0u;
    CHECK(zarc_advisory_declare(&engine, &descriptor) == ZARC_INVALID);
    descriptor.provenance = 1u;
    descriptor.min_value = 10u;
    CHECK(zarc_advisory_declare(&engine, &descriptor) == ZARC_INVALID);
    descriptor.min_value = 0u;
    CHECK(zarc_advisory_declare(&engine, &descriptor) == ZARC_OK);
    CHECK(zarc_advisory_declare(&engine, &descriptor) == ZARC_CONFLICT);

    /* Unapproved inputs: unknown, out-of-scope, mismatched, stale, future. */
    memset(&sample, 0, sizeof(sample));
    sample.id = 99u;
    CHECK(zarc_advisory_check(&engine, &sample, 1000u, &quality) == ZARC_UNKNOWN);
    sample.id = 1u;
    sample.units = 1u;
    sample.preprocessing = 1u;
    sample.timestamp_ms = 950u;
    sample.value = 5;
    CHECK(zarc_advisory_check(&engine, &sample, 1000u, &quality) == ZARC_OK);
    CHECK(quality == ZARC_ADVISORY_GOOD);
    {
        struct zarc_advisory_descriptor out_of_scope;
        out_of_scope = descriptor;
        out_of_scope.id = 2u;
        out_of_scope.in_scope = false;
        CHECK(zarc_advisory_declare(&engine, &out_of_scope) == ZARC_OK);
        sample.id = 2u;
        CHECK(zarc_advisory_check(&engine, &sample, 1000u, &quality) == ZARC_UNAVAILABLE);
        sample.id = 1u;
    }
    sample.units = 2u;
    CHECK(zarc_advisory_check(&engine, &sample, 1000u, &quality) == ZARC_INCOMPATIBLE);
    CHECK(quality == ZARC_ADVISORY_LOW);
    sample.units = 1u;
    sample.timestamp_ms = 1100u;
    CHECK(zarc_advisory_check(&engine, &sample, 1000u, &quality) == ZARC_INVALID);
    sample.timestamp_ms = 800u;
    CHECK(zarc_advisory_check(&engine, &sample, 1000u, &quality) == ZARC_UNAVAILABLE);
    CHECK(quality == ZARC_ADVISORY_LOW);
    sample.timestamp_ms = 950u;
    sample.value = 50u;
    CHECK(zarc_advisory_check(&engine, &sample, 1000u, &quality) == ZARC_UNAVAILABLE);
    CHECK(quality == ZARC_ADVISORY_LOW);
    sample.value = 5u;

    /* Outputs must declare identity, advisory semantics and a sound epoch. */
    memset(&output, 0, sizeof(output));
    output.provider_identity = 1u;
    output.model_identity = 1u;
    output.epoch = 1u;
    output.timestamp_ms = 990u;
    output.confidence = 60u;
    output.value = 5;
    output.provider = ZARC_ADVISORY_LOCAL;
    output.advisory = true;
    output.advisory = false;
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_DENIED);
    output.advisory = true;
    output.provider_identity = 0u;
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_INVALID);
    output.provider_identity = 1u;
    output.epoch = 2u;
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_EXPIRED);
    output.epoch = 1u;
    output.confidence = 101u;
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_INVALID);
    output.confidence = 60u;
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_OK);
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_CONFLICT);

    /* Consumption is always advisory and confidence-bounded. */
    CHECK(zarc_advisory_take(&engine, 1000u, &result) == ZARC_OK);
    CHECK(result.advisory && result.usable && result.quality == ZARC_ADVISORY_GOOD);
    CHECK(result.model_identity == 1u && result.age_ms == 10u);
    CHECK(zarc_advisory_take(&engine, 1000u, &result) == ZARC_UNAVAILABLE);
    output.confidence = 40u;
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_OK);
    CHECK(zarc_advisory_take(&engine, 1000u, &result) == ZARC_OK);
    CHECK(!result.usable && result.quality == ZARC_ADVISORY_LOW);
    output.timestamp_ms = 800u;
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_OK);
    CHECK(zarc_advisory_take(&engine, 1000u, &result) == ZARC_UNAVAILABLE);
    CHECK(engine.expired >= 1u);

    /* Provider restart and withdrawal invalidate outstanding advice. */
    CHECK(zarc_advisory_restart(&engine, 1u) == ZARC_CONFLICT);
    output.timestamp_ms = 990u;
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_OK);
    CHECK(zarc_advisory_restart(&engine, 2u) == ZARC_OK);
    CHECK(engine.output_count == 0u && engine.restarts == 1u);
    CHECK(zarc_advisory_provider(&engine, false) == ZARC_OK);
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_UNAVAILABLE);
    CHECK(zarc_advisory_provider(&engine, true) == ZARC_OK);
    output.epoch = 2u;
    CHECK(zarc_advisory_offer(&engine, &output, 1000u) == ZARC_OK);

    /* The deterministic path never depends on any advisory state. */
    CHECK(zarc_advisory_deterministic(&engine) == ZARC_OK);
    CHECK(zarc_advisory_deterministic(&engine) == ZARC_OK);
    CHECK(engine.deterministic == 2u);
}

int main(void)
{
    gate_refusals();
    advisory_boundary();
    if (failures != 0) {
        fprintf(stderr, "%d B10 boundary check(s) failed\n", failures);
        return 1;
    }
    printf("B10 native AI boundary checks passed\n");
    return 0;
}
'''


class AiBoundaryNativeTests(unittest.TestCase):
    def test_owned_runtime_modules_enforce_advisory_boundaries(self):
        compiler = os.environ.get("ZARC_HOST_CC") or next(
            (path for name in ("cc", "gcc", "clang") if (path := shutil.which(name))), None)
        self.assertIsNotNone(compiler, "native host C compiler required")
        with TemporaryDirectory() as tmp:
            driver = Path(tmp) / "b10_ai_boundary.c"
            driver.write_text(DRIVER, encoding="ascii")
            exe = Path(tmp) / ("b10_ai_boundary.exe" if os.name == "nt" else "b10_ai_boundary")
            subprocess.run(
                [compiler, "-std=c11", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
                 "-UNDEBUG", "-I", str(CORE / "include"), str(driver),
                 str(CORE / "src" / "ai_gate.c"),
                 str(CORE / "src" / "advisory_inference.c"), "-o", str(exe)],
                check=True, capture_output=True, text=True)
            completed = subprocess.run([str(exe)], check=False, capture_output=True,
                                       text=True, timeout=30)
            self.assertEqual(completed.returncode, 0,
                             completed.stderr or completed.stdout)


if __name__ == "__main__":
    unittest.main()