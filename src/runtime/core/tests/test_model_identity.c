/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/model_identity.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

#define OPS (0x1u | 0x2u | 0x4u)

static void pin(struct zarc_artifact_registry *registry)
{
    memset(registry, 0, sizeof(*registry));
    CHECK(zarc_artifact_pin(registry, OPS) == ZARC_OK);
}

static void artifact(struct zarc_artifact *out, uint32_t identity)
{
    memset(out, 0, sizeof(*out));
    out->identity = identity;
    out->input_schema = 0x11u;
    out->output_schema = 0x12u;
    out->preprocessing = 0x13u;
    out->provenance = 0x14u;
    out->input_shape = 4u;
    out->output_shape = 2u;
    out->runtime_major = 2u;
    out->runtime_minor = 1u;
    out->precision = ZARC_ARTIFACT_INT8;
    out->operations = 0x1u | 0x4u;
}

static void request(struct zarc_artifact_request *out)
{
    memset(out, 0, sizeof(*out));
    out->input_schema = 0x11u;
    out->output_schema = 0x12u;
    out->preprocessing = 0x13u;
    out->input_shape = 4u;
    out->output_shape = 2u;
    out->runtime_major = 2u;
    out->runtime_minor = 1u;
    out->precision = ZARC_ARTIFACT_INT8;
}

static void test_pin(void)
{
    struct zarc_artifact_registry registry;
    memset(&registry, 0, sizeof(registry));
    CHECK(zarc_artifact_pin(NULL, OPS) == ZARC_INVALID);
    CHECK(zarc_artifact_pin(&registry, 0u) == ZARC_INVALID);
    CHECK(zarc_artifact_pin(&registry, OPS) == ZARC_OK);
    CHECK(registry.supported_operations == OPS);
    /* The implemented set cannot be widened afterwards. */
    CHECK(zarc_artifact_pin(&registry, 0xFFu) == ZARC_CONFLICT);
    CHECK(registry.conflicts == 1u);
    CHECK(registry.supported_operations == OPS);
}

static void test_register(void)
{
    struct zarc_artifact_registry registry;
    struct zarc_artifact model;
    memset(&registry, 0, sizeof(registry));
    /* Nothing is admissible before the operation set is pinned. */
    artifact(&model, 7u);
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_UNAVAILABLE);
    CHECK(registry.refusals == 1u);

    pin(&registry);
    CHECK(zarc_artifact_register(NULL, &model) == ZARC_INVALID);
    CHECK(zarc_artifact_register(&registry, NULL) == ZARC_INVALID);

    model.identity = 0u;
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_INVALID);
    artifact(&model, 7u);
    model.preprocessing = 0u;
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_INVALID);
    artifact(&model, 7u);
    model.provenance = 0u;
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_INVALID);
    /* A zero shape is a shape the runtime can never feed. */
    artifact(&model, 7u);
    model.input_shape = 0u;
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_INVALID);
    artifact(&model, 7u);
    model.precision = (enum zarc_artifact_precision)9;
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_INVALID);
    /* An operation the target does not implement is refused here. */
    artifact(&model, 7u);
    model.operations = 0x8u;
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_DENIED);
    CHECK(registry.refusals == 1u);
    CHECK(registry.count == 0u);

    artifact(&model, 7u);
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_OK);
    CHECK(registry.count == 1u);
    /* The identity is immutable; re-registration is a conflict. */
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_CONFLICT);
    CHECK(registry.conflicts == 1u);

    artifact(&model, 8u);
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_OK);
    artifact(&model, 9u);
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_OK);
    artifact(&model, 10u);
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_OK);
    artifact(&model, 11u);
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_FULL);
    CHECK(registry.count == ZARC_ARTIFACTS);
}

static void test_admit(void)
{
    struct zarc_artifact_registry registry;
    struct zarc_artifact model;
    struct zarc_artifact admitted;
    struct zarc_artifact_request ask;
    pin(&registry);
    artifact(&model, 7u);
    CHECK(zarc_artifact_register(&registry, &model) == ZARC_OK);
    request(&ask);

    CHECK(zarc_artifact_admit(NULL, 7u, &ask, &admitted) == ZARC_INVALID);
    CHECK(zarc_artifact_admit(&registry, 0u, &ask, &admitted) == ZARC_INVALID);
    CHECK(zarc_artifact_admit(&registry, 7u, NULL, &admitted) == ZARC_INVALID);
    CHECK(zarc_artifact_admit(&registry, 7u, &ask, NULL) == ZARC_INVALID);

    /* A digest the registry never saw is unknown, not a silent fallback. */
    CHECK(zarc_artifact_admit(&registry, 99u, &ask, &admitted) == ZARC_UNKNOWN);

    /* Schema, preprocessing, runtime version and precision each have to match. */
    ask.input_schema = 0x99u;
    CHECK(zarc_artifact_admit(&registry, 7u, &ask, &admitted) == ZARC_INCOMPATIBLE);
    request(&ask);
    ask.preprocessing = 0x99u;
    CHECK(zarc_artifact_admit(&registry, 7u, &ask, &admitted) == ZARC_INCOMPATIBLE);
    request(&ask);
    ask.runtime_minor = 0u;
    CHECK(zarc_artifact_admit(&registry, 7u, &ask, &admitted) == ZARC_INCOMPATIBLE);
    request(&ask);
    ask.precision = ZARC_ARTIFACT_FP32;
    CHECK(zarc_artifact_admit(&registry, 7u, &ask, &admitted) == ZARC_INCOMPATIBLE);
    /* A different tensor shape is a different problem, not a version mismatch. */
    request(&ask);
    ask.input_shape = 8u;
    CHECK(zarc_artifact_admit(&registry, 7u, &ask, &admitted) == ZARC_INVALID);
    CHECK(registry.refusals == 6u);

    /* A matched request is admitted with the recorded, immutable values. */
    request(&ask);
    CHECK(zarc_artifact_admit(&registry, 7u, &ask, &admitted) == ZARC_OK);
    CHECK(admitted.identity == 7u);
    CHECK(admitted.provenance == 0x14u);
    CHECK(admitted.operations == model.operations);
}

int main(void)
{
    test_pin();
    test_register();
    test_admit();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-MODEL-IDENTITY PASS\n");
    return 0;
}
