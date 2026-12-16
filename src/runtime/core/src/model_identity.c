/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/model_identity.h"

static struct zarc_artifact *find_artifact(struct zarc_artifact_registry *registry,
    uint32_t identity)
{
    size_t i;
    for (i = 0; i < registry->count && i < ZARC_ARTIFACTS; i++)
        if (registry->artifacts[i].identity == identity)
            return &registry->artifacts[i];
    return NULL;
}

enum zarc_result zarc_artifact_pin(struct zarc_artifact_registry *registry,
    uint32_t supported_operations)
{
    if (registry == NULL) return ZARC_INVALID;
    if (supported_operations == 0u) return ZARC_INVALID;
    /* The implemented operation set is what the target can execute; letting a
     * later caller widen it would allow an untested operation to run. */
    if (registry->pinned) {
        registry->conflicts++;
        return ZARC_CONFLICT;
    }
    registry->supported_operations = supported_operations;
    registry->pinned = true;
    return ZARC_OK;
}

enum zarc_result zarc_artifact_register(struct zarc_artifact_registry *registry,
    const struct zarc_artifact *artifact)
{
    if (registry == NULL || artifact == NULL) return ZARC_INVALID;
    if (!registry->pinned) {
        registry->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* Identity, both schemas, the preprocessing version and provenance are the
     * metadata an artifact is judged on, so none of them may be absent. */
    if (artifact->identity == 0u || artifact->input_schema == 0u ||
        artifact->output_schema == 0u || artifact->preprocessing == 0u ||
        artifact->provenance == 0u) return ZARC_INVALID;
    if (artifact->input_shape == 0u || artifact->output_shape == 0u)
        return ZARC_INVALID;
    if (artifact->precision != ZARC_ARTIFACT_FP32 &&
        artifact->precision != ZARC_ARTIFACT_FP16 &&
        artifact->precision != ZARC_ARTIFACT_INT8) return ZARC_INVALID;
    if (artifact->runtime_major == 0u) return ZARC_INVALID;
    /* An artifact that needs an operation the target does not implement can
     * never run correctly, so it is refused here rather than mid-inference. */
    if (artifact->operations == 0u ||
        (artifact->operations & ~registry->supported_operations) != 0u) {
        registry->refusals++;
        return ZARC_DENIED;
    }
    /* The identity is immutable: reusing it for any artifact, even an identical
     * one, is a conflict a reviewer has to resolve. */
    if (find_artifact(registry, artifact->identity) != NULL) {
        registry->conflicts++;
        return ZARC_CONFLICT;
    }
    if (registry->count >= ZARC_ARTIFACTS) return ZARC_FULL;
    registry->artifacts[registry->count] = *artifact;
    registry->count++;
    return ZARC_OK;
}

enum zarc_result zarc_artifact_admit(struct zarc_artifact_registry *registry,
    uint32_t identity, const struct zarc_artifact_request *request,
    struct zarc_artifact *admitted)
{
    const struct zarc_artifact *artifact;
    if (registry == NULL || request == NULL || admitted == NULL || identity == 0u)
        return ZARC_INVALID;
    if (!registry->pinned) {
        registry->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* A different digest is simply not an artifact this target knows. */
    artifact = find_artifact(registry, identity);
    if (artifact == NULL) {
        registry->refusals++;
        return ZARC_UNKNOWN;
    }
    /* A request built against a different schema, preprocessing pipeline,
     * runtime version or numeric precision would interpret the tensors
     * differently, so it cannot be admitted against this artifact. */
    if (request->input_schema != artifact->input_schema ||
        request->output_schema != artifact->output_schema ||
        request->preprocessing != artifact->preprocessing ||
        request->runtime_major != artifact->runtime_major ||
        request->runtime_minor != artifact->runtime_minor ||
        request->precision != artifact->precision) {
        registry->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    if (request->input_shape != artifact->input_shape ||
        request->output_shape != artifact->output_shape) {
        registry->refusals++;
        return ZARC_INVALID;
    }
    *admitted = *artifact;
    return ZARC_OK;
}
