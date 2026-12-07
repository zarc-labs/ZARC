/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_DIAGNOSTIC_GATE_H
#define ZARC_NATIVE_DIAGNOSTIC_GATE_H
#include "zarc/native_app.h"
#include "zarc/diagnostic_event.h"

/* Candidate selected benign-service integration. Caller-owned storage must
 * outlive the runtime, be initialized to zero, and not be modified outside
 * the serialized runtime owner. Composition approval is an external duty.
 * No physical actuator or safety-function behavior is claimed. */
#define ZARC_NATIVE_DIAG_EVENTS 4u
struct zarc_native_diagnostic_gate {
    struct zarc_diag_policy policies[ZARC_NATIVE_DIAG_EVENTS];
    struct zarc_diag_event events[ZARC_NATIVE_DIAG_EVENTS];
    uint32_t frame_epoch[ZARC_NATIVE_DIAG_EVENTS];
    uint32_t epoch;
    uint8_t count;
    bool bound;
};
/* Bind once before first start. Policy and mapping are copied. The selected
 * service remains unavailable until its own current-epoch evidence qualifies. */
enum zarc_result zarc_native_diagnostic_bind(
    struct zarc_native_app *, uint32_t service,
    struct zarc_native_diagnostic_gate *, const struct zarc_diag_policy *,
    size_t count, bool composition_admitted);
/* Only the trusted serialized owner may supply measured quality and the
 * independently retained evidence callback. No diagnostic wire input. */
enum zarc_result zarc_native_diagnostic_sample(
    struct zarc_native_app *, uint32_t service, uint16_t code,
    enum zarc_diag_quality, bool enabled, bool storage, int32_t measurement,
    zarc_diag_evidence, void *ctx);
#endif
