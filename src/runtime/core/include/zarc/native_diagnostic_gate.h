/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_DIAGNOSTIC_GATE_H
#define ZARC_NATIVE_DIAGNOSTIC_GATE_H
#include "zarc/native_app.h"
#include "zarc/diagnostic_event.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate selected benign-service integration. Caller-owned storage must
 * outlive the runtime, be initialized to zero, and not be modified outside
 * the serialized runtime owner. Composition approval is an external duty.
 * No physical actuator or safety-function behavior is claimed. */
#define ZARC_NATIVE_DIAG_EVENTS 4u
/* A selected provider owns authenticated, rollback-protected persistence.
 * Explicit empty history is a valid versioned record, never an I/O failure.
 * Read/write must be synchronous and bounded by the retained product budget
 * declared here; exceeding a declared budget is a provider defect, not an
 * accepted timing outcome. Context, service and code jointly identify the
 * allocated block. */
struct zarc_native_diagnostic_storage {
    void *context;
    bool (*read)(void *,uint32_t,uint16_t,struct zarc_diag_history *);
    bool (*write)(void *,uint32_t,uint16_t,const struct zarc_diag_history *);
    uint32_t read_budget_us, write_budget_us;
};
struct zarc_native_diagnostic_gate {
    struct zarc_diag_policy policies[ZARC_NATIVE_DIAG_EVENTS];
    struct zarc_diag_event events[ZARC_NATIVE_DIAG_EVENTS];
    uint32_t frame_epoch[ZARC_NATIVE_DIAG_EVENTS];
    uint32_t epoch;
    struct zarc_native_diagnostic_storage storage;
    uint8_t count;
    bool bound, storage_bound;
    bool history_admitted[ZARC_NATIVE_DIAG_EVENTS];
    enum zarc_result restore_status[ZARC_NATIVE_DIAG_EVENTS];
};
struct zarc_native_diagnostic_history_status {
    enum zarc_result restore_result; /* Initial attach outcome, not a live verdict. */
    uint32_t frame_epoch;
    bool history_admitted,evidence_failed;
};
/* Per-event outcome of the last storage attachment. A partially restored gate
 * keeps each event's individual result instead of collapsing to one status. */
struct zarc_native_diagnostic_restore {
    uint16_t code;
    bool admitted;        /* stored history was read and validated for this event */
    bool storage_bound;   /* a provider was attached for the gate */
    bool evidence_failed; /* a restore or write failure is latched for this event */
    uint32_t epoch;       /* live qualification epoch, 0 before the first sample */
};
/* Bind once before the first start, or after a completed stop as the first
 * half of a controlled replacement. Policy and mapping are copied. The selected
 * service remains unavailable until its own current-epoch evidence qualifies. */
enum zarc_result zarc_native_diagnostic_bind(
    struct zarc_native_app *, uint32_t service,
    struct zarc_native_diagnostic_gate *, const struct zarc_diag_policy *,
    size_t count, bool composition_admitted);
/* Attach once after diagnostic bind and before the next start. A failed restore
 * leaves the selected service inhibited; do not silently substitute defaults.
 * An unselected volatile-only gate does not imply durable history. */
enum zarc_result zarc_native_diagnostic_attach_storage(
    struct zarc_native_app *,uint32_t service,
    const struct zarc_native_diagnostic_storage *);
/* Owner-only observation; valid even when stopped after a partial restore.
 * Refusal leaves out untouched. No I/O or authorization is performed. */
enum zarc_result zarc_native_diagnostic_storage_status(
    const struct zarc_native_app *,uint32_t service,uint16_t code,
    struct zarc_native_diagnostic_history_status *out);
/* Per-event restoration state of the attached provider. Returns ZARC_DENIED
 * when the service has no bound gate and ZARC_INVALID for an unknown code. */
enum zarc_result zarc_native_diagnostic_restore_status(
    const struct zarc_native_app *, uint32_t service, uint16_t code,
    struct zarc_native_diagnostic_restore *);
/* Controlled replacement: release the bound gate and its storage provider so a
 * changed product policy or persistence provider can be admitted. Only legal
 * while the runtime is admitted, idle, stopped and not faulted. Retained
 * diagnostic history of the released gate is discarded with it; the caller
 * must complete shutdown first and re-bind and re-attach afterwards. */
enum zarc_result zarc_native_diagnostic_release(
    struct zarc_native_app *, uint32_t service);
/* Only the trusted serialized owner may supply measured quality and the
 * independently retained evidence callback. No diagnostic wire input. */
enum zarc_result zarc_native_diagnostic_sample(
    struct zarc_native_app *, uint32_t service, uint16_t code,
    enum zarc_diag_quality, bool enabled, bool storage, int32_t measurement,
    zarc_diag_evidence, void *ctx);
#ifdef __cplusplus
}
#endif
#endif
