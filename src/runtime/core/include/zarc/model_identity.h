/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_MODEL_IDENTITY_H
#define ZARC_MODEL_IDENTITY_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Immutable model artifact identity (ZARC-ADOPT-056).
 *
 * Every admitted model artifact carries an immutable content identity, its
 * input and output schema, the preprocessing version it was built against, the
 * numeric precision it supports, the runtime version it requires and its
 * provenance. These are recorded once and never rewritten: the runtime's
 * supported operation set is pinned first, so an artifact that needs an
 * operation the target does not implement is refused at registration rather
 * than failing halfway through inference.
 *
 * Admission is a separate step from registration. A caller presents the
 * identity and the request it is about to run, and the request has to match the
 * recorded artifact exactly — a different digest is unknown, a different
 * schema, preprocessing, runtime version or precision is incompatible, and a
 * different tensor shape is invalid. On success the caller receives the stored
 * artifact, so the values actually used come from the reviewed record and not
 * from the caller's copy. No I/O. */

#define ZARC_ARTIFACTS 4u

enum zarc_artifact_precision {
    ZARC_ARTIFACT_FP32 = 0,
    ZARC_ARTIFACT_FP16,
    ZARC_ARTIFACT_INT8
};

struct zarc_artifact {
    uint32_t identity;
    uint32_t input_schema;
    uint32_t output_schema;
    uint32_t preprocessing;
    uint32_t provenance;
    uint16_t input_shape;
    uint16_t output_shape;
    uint8_t runtime_major;
    uint8_t runtime_minor;
    enum zarc_artifact_precision precision;
    uint32_t operations;
};

struct zarc_artifact_request {
    uint32_t input_schema;
    uint32_t output_schema;
    uint32_t preprocessing;
    uint16_t input_shape;
    uint16_t output_shape;
    uint8_t runtime_major;
    uint8_t runtime_minor;
    enum zarc_artifact_precision precision;
};

struct zarc_artifact_registry {
    struct zarc_artifact artifacts[ZARC_ARTIFACTS];
    uint32_t supported_operations;
    uint8_t count;
    uint32_t refusals;
    uint32_t conflicts;
    bool pinned;
};

/* Pins the operation set the target runtime actually implements. Pinned once so
 * a later caller cannot widen what the target is allowed to execute. */
enum zarc_result zarc_artifact_pin(struct zarc_artifact_registry *registry,
    uint32_t supported_operations);
/* Records one reviewed artifact. An artifact needing an unimplemented
 * operation, a zero identity, schema, preprocessing, provenance or shape, an
 * out-of-range precision or a reused identity is refused. */
enum zarc_result zarc_artifact_register(struct zarc_artifact_registry *registry,
    const struct zarc_artifact *artifact);
/* Admits one inference request against the recorded artifact, returning the
 * immutable record that has to be used. */
enum zarc_result zarc_artifact_admit(struct zarc_artifact_registry *registry,
    uint32_t identity, const struct zarc_artifact_request *request,
    struct zarc_artifact *admitted);
#ifdef __cplusplus
}
#endif
#endif
