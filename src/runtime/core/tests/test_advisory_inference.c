/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/advisory_inference.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void configure(struct zarc_advisory_engine *engine)
{
    memset(engine, 0, sizeof(*engine));
    CHECK(zarc_advisory_configure(engine, 60u, 100u) == ZARC_OK);
}

static void descriptor(struct zarc_advisory_descriptor *out, uint32_t id, bool in_scope)
{
    memset(out, 0, sizeof(*out));
    out->id = id;
    out->provenance = 1u;
    out->units = 2u;
    out->preprocessing = 3u;
    out->min_value = 10u;
    out->max_value = 1000u;
    out->in_scope = in_scope;
}

static void sample(struct zarc_advisory_sample *out, uint32_t id, uint32_t value,
    uint32_t timestamp_ms)
{
    memset(out, 0, sizeof(*out));
    out->id = id;
    out->units = 2u;
    out->preprocessing = 3u;
    out->timestamp_ms = timestamp_ms;
    out->value = value;
}

static void output(struct zarc_advisory_output *out, uint32_t model, uint32_t epoch,
    uint32_t timestamp_ms, uint32_t confidence)
{
    memset(out, 0, sizeof(*out));
    out->provider_identity = 100u;
    out->model_identity = model;
    out->epoch = epoch;
    out->timestamp_ms = timestamp_ms;
    out->confidence = confidence;
    out->value = 7;
    out->provider = ZARC_ADVISORY_LOCAL;
    out->advisory = true;
}

static void test_configure(void)
{
    struct zarc_advisory_engine engine;
    memset(&engine, 0, sizeof(engine));
    CHECK(zarc_advisory_configure(NULL, 60u, 100u) == ZARC_INVALID);
    CHECK(zarc_advisory_configure(&engine, 0u, 100u) == ZARC_INVALID);
    CHECK(zarc_advisory_configure(&engine, 101u, 100u) == ZARC_INVALID);
    CHECK(zarc_advisory_configure(&engine, 60u, 0u) == ZARC_INVALID);
    CHECK(zarc_advisory_configure(&engine, 60u, 100u) == ZARC_OK);
    CHECK(engine.available == true);
    CHECK(engine.provider_epoch == 1u);
    /* The policy and the allocation are fixed once. */
    CHECK(zarc_advisory_configure(&engine, 90u, 100u) == ZARC_CONFLICT);
    CHECK(engine.min_confidence == 60u);
}

static void test_declare(void)
{
    struct zarc_advisory_engine engine;
    struct zarc_advisory_descriptor decl;
    memset(&engine, 0, sizeof(engine));
    descriptor(&decl, 10u, true);
    /* Nothing is declared before the provider is admitted. */
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_UNAVAILABLE);
    CHECK(engine.refusals == 1u);

    configure(&engine);
    CHECK(zarc_advisory_declare(NULL, &decl) == ZARC_INVALID);
    CHECK(zarc_advisory_declare(&engine, NULL) == ZARC_INVALID);
    decl.id = 0u;
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_INVALID);
    descriptor(&decl, 10u, true);
    decl.provenance = 0u;
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_INVALID);
    descriptor(&decl, 10u, true);
    decl.units = 0u;
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_INVALID);
    descriptor(&decl, 10u, true);
    decl.preprocessing = 0u;
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_INVALID);
    /* An inverted range can never define "in range". */
    descriptor(&decl, 10u, true);
    decl.min_value = decl.max_value;
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_INVALID);

    descriptor(&decl, 10u, true);
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_OK);
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_CONFLICT);
    CHECK(engine.conflicts == 1u);
    descriptor(&decl, 11u, true);
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_OK);
    descriptor(&decl, 12u, true);
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_OK);
    descriptor(&decl, 13u, true);
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_OK);
    descriptor(&decl, 14u, true);
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_FULL);
}

static void test_check(void)
{
    struct zarc_advisory_engine engine;
    struct zarc_advisory_descriptor decl;
    struct zarc_advisory_sample taken = {0};
    enum zarc_advisory_quality quality = ZARC_ADVISORY_GOOD;
    configure(&engine);
    descriptor(&decl, 10u, true);
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_OK);
    descriptor(&decl, 11u, false);
    CHECK(zarc_advisory_declare(&engine, &decl) == ZARC_OK);

    CHECK(zarc_advisory_check(NULL, &taken, 100u, &quality) == ZARC_INVALID);
    sample(&taken, 10u, 500u, 100u);
    CHECK(zarc_advisory_check(&engine, &taken, 150u, NULL) == ZARC_INVALID);

    /* An undeclared input is unknown and has no quality at all. */
    sample(&taken, 99u, 500u, 100u);
    CHECK(zarc_advisory_check(&engine, &taken, 150u, &quality) == ZARC_UNKNOWN);
    CHECK(quality == ZARC_ADVISORY_MISSING);
    /* Data outside the approved scope is unavailable, not "good but ignored". */
    sample(&taken, 11u, 500u, 100u);
    CHECK(zarc_advisory_check(&engine, &taken, 150u, &quality) == ZARC_UNAVAILABLE);
    CHECK(quality == ZARC_ADVISORY_MISSING);
    /* A different preprocessing pipeline or unit is a different quantity. */
    sample(&taken, 10u, 500u, 100u);
    taken.preprocessing = 9u;
    CHECK(zarc_advisory_check(&engine, &taken, 150u, &quality) == ZARC_INCOMPATIBLE);
    CHECK(quality == ZARC_ADVISORY_LOW);
    sample(&taken, 10u, 500u, 100u);
    taken.units = 9u;
    CHECK(zarc_advisory_check(&engine, &taken, 150u, &quality) == ZARC_INCOMPATIBLE);
    CHECK(quality == ZARC_ADVISORY_LOW);

    /* Stale and out-of-range samples stay low quality. */
    sample(&taken, 10u, 500u, 10u);
    CHECK(zarc_advisory_check(&engine, &taken, 200u, &quality) == ZARC_UNAVAILABLE);
    CHECK(quality == ZARC_ADVISORY_LOW);
    sample(&taken, 10u, 2000u, 100u);
    CHECK(zarc_advisory_check(&engine, &taken, 150u, &quality) == ZARC_UNAVAILABLE);
    CHECK(quality == ZARC_ADVISORY_LOW);
    /* A sample from the future cannot be used at all. */
    sample(&taken, 10u, 500u, 300u);
    CHECK(zarc_advisory_check(&engine, &taken, 150u, &quality) == ZARC_INVALID);

    sample(&taken, 10u, 500u, 100u);
    CHECK(zarc_advisory_check(&engine, &taken, 150u, &quality) == ZARC_OK);
    CHECK(quality == ZARC_ADVISORY_GOOD);
}

static void test_output(void)
{
    struct zarc_advisory_engine engine;
    struct zarc_advisory_output advice = {0};
    struct zarc_advisory_result result;
    configure(&engine);

    CHECK(zarc_advisory_offer(NULL, &advice, 150u) == ZARC_INVALID);
    output(&advice, 200u, 1u, 100u, 80u);
    CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_OK);
    CHECK(engine.accepted == 1u);
    /* One outstanding output per model. */
    CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_CONFLICT);
    CHECK(engine.conflicts == 1u);

    CHECK(zarc_advisory_take(&engine, 150u, &result) == ZARC_OK);
    CHECK(result.model_identity == 200u);
    CHECK(result.provider == ZARC_ADVISORY_LOCAL);
    CHECK(result.value == 7);
    CHECK(result.age_ms == 50u);
    /* A consumer can never read an advisory as confirmed physical state. */
    CHECK(result.advisory == true);
    CHECK(result.usable == true);
    CHECK(result.quality == ZARC_ADVISORY_GOOD);
    CHECK(zarc_advisory_take(&engine, 150u, &result) == ZARC_UNAVAILABLE);

    /* Low confidence is recorded, then marked unusable by policy. */
    output(&advice, 201u, 1u, 100u, 40u);
    CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_OK);
    CHECK(zarc_advisory_take(&engine, 150u, &result) == ZARC_OK);
    CHECK(result.usable == false);
    CHECK(result.quality == ZARC_ADVISORY_LOW);

    /* An output that is not declared advisory is refused. */
    output(&advice, 202u, 1u, 100u, 80u);
    advice.advisory = false;
    CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_DENIED);
    /* A missing identity cannot be attributed. */
    output(&advice, 202u, 1u, 100u, 80u);
    advice.provider_identity = 0u;
    CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_INVALID);
    output(&advice, 202u, 1u, 100u, 80u);
    advice.confidence = 101u;
    CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_INVALID);

    /* Overload refuses rather than growing the outstanding set. */
    {
        uint32_t model;
        for (model = 300u; model < 300u + ZARC_ADVISORY_OUTPUTS; model++) {
            output(&advice, model, 1u, 100u, 80u);
            CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_OK);
        }
        output(&advice, 400u, 1u, 100u, 80u);
        CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_FULL);
    }
}

static void test_validity_and_independence(void)
{
    struct zarc_advisory_engine engine;
    struct zarc_advisory_output advice = {0};
    struct zarc_advisory_result result;
    configure(&engine);

    /* An output that aged out is expired, not delivered late. */
    output(&advice, 200u, 1u, 100u, 80u);
    CHECK(zarc_advisory_offer(&engine, &advice, 110u) == ZARC_OK);
    CHECK(zarc_advisory_take(&engine, 400u, &result) == ZARC_UNAVAILABLE);
    CHECK(engine.expired == 1u);
    CHECK(engine.output_count == 0u);

    /* A provider restart advances the generation and invalidates old work. */
    output(&advice, 200u, 1u, 100u, 80u);
    CHECK(zarc_advisory_offer(&engine, &advice, 110u) == ZARC_OK);
    CHECK(zarc_advisory_restart(&engine, 1u) == ZARC_CONFLICT);
    CHECK(zarc_advisory_restart(&engine, 2u) == ZARC_OK);
    CHECK(engine.restarts == 1u);
    CHECK(engine.output_count == 0u);
    output(&advice, 200u, 1u, 100u, 80u);
    CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_EXPIRED);
    CHECK(engine.expired == 2u);

    /* A withdrawn provider accepts nothing and drops what was outstanding. */
    output(&advice, 203u, 2u, 100u, 80u);
    CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_OK);
    CHECK(zarc_advisory_provider(&engine, false) == ZARC_OK);
    CHECK(engine.output_count == 0u);
    CHECK(zarc_advisory_offer(&engine, &advice, 150u) == ZARC_UNAVAILABLE);
    CHECK(zarc_advisory_take(&engine, 150u, &result) == ZARC_UNAVAILABLE);

    /* Deterministic operation keeps running through every advisory failure. */
    CHECK(zarc_advisory_deterministic(&engine) == ZARC_OK);
    CHECK(zarc_advisory_deterministic(&engine) == ZARC_OK);
    CHECK(engine.deterministic == 2u);
    CHECK(zarc_advisory_provider(&engine, true) == ZARC_OK);
    CHECK(zarc_advisory_deterministic(&engine) == ZARC_OK);
    CHECK(engine.deterministic == 3u);
}

int main(void)
{
    test_configure();
    test_declare();
    test_check();
    test_output();
    test_validity_and_independence();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-ADVISORY-INFERENCE PASS\n");
    return 0;
}
