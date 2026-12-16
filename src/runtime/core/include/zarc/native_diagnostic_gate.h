/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_DIAGNOSTIC_GATE_H
#define ZARC_NATIVE_DIAGNOSTIC_GATE_H
#include "zarc/native_app.h"
#include "zarc/diagnostic_event.h"

/* Candidate selected benign-service integration. Caller-owned storage must
 * outlive the runtime, be initialized to zero, and not be modified outside
 * the serialized runtime owner. Composition approval is an external duty.
 * No physical actuator or safety-function behavior is claimed. */
#define ZARC_NATIVE_DIAG_EVENTS 4u
/* A selected provider owns authenticated, rollback-protected persistence.
 * Explicit empty history is a valid versioned record, never an I/O failure.
 * Read/write must be synchronous and bounded by the selected product budget.
 * Context, service and code jointly identify the allocated block.
 * Uncertain/failed persistence requires external durable disposition before
 * restart; this API cannot guarantee a failure marker reached storage. */
struct zarc_native_diagnostic_storage {
    void *context;
    bool (*read)(void *,uint32_t,uint16_t,struct zarc_diag_history *);
    bool (*write)(void *,uint32_t,uint16_t,const struct zarc_diag_history *);
};
/* A zero budget is not an allocation. Timed admission requires both
 * nonzero read and write budgets; callbacks remain synchronous. */
struct zarc_native_diagnostic_storage_budget { uint32_t read_ms, write_ms; };
struct zarc_native_diagnostic_io_sample {
    uint32_t begin_ms,end_ms,budget_ms;
    bool attempted,callback_succeeded,timing_valid,deadline_met;
};
struct zarc_native_diagnostic_gate {
    struct zarc_diag_policy policies[ZARC_NATIVE_DIAG_EVENTS];
    struct zarc_diag_event events[ZARC_NATIVE_DIAG_EVENTS];
    uint32_t frame_epoch[ZARC_NATIVE_DIAG_EVENTS];
    uint32_t epoch;
    struct zarc_native_diagnostic_storage storage;
    struct zarc_native_diagnostic_storage_budget budget;
    struct zarc_native_diagnostic_io_sample last_read[ZARC_NATIVE_DIAG_EVENTS];
    struct zarc_native_diagnostic_io_sample last_write[ZARC_NATIVE_DIAG_EVENTS];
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
#ifdef __cplusplus
extern "C" {
#endif
/* Bind once before first start. Policy and mapping are copied. The selected
 * service remains unavailable until its own current-epoch evidence qualifies. */
enum zarc_result zarc_native_diagnostic_bind(
    struct zarc_native_app *, uint32_t service,
    struct zarc_native_diagnostic_gate *, const struct zarc_diag_policy *,
    size_t count, bool composition_admitted);
/* Attach once after diagnostic bind and before first start. A failed restore
 * leaves the selected service inhibited; do not silently substitute defaults.
 * Structurally valid incomplete/legacy history can be retained (restore_result
 * OK) but makes the aggregate attachment unavailable and latches failure.
 * An unselected volatile-only gate does not imply durable history. */
enum zarc_result zarc_native_diagnostic_attach_storage(
    struct zarc_native_app *,uint32_t service,
    const struct zarc_native_diagnostic_storage *);
/* Optional timed storage attachment. Late successful I/O is retained as
 * attempted, but cannot establish timely admission. No forced preemption. */
enum zarc_result zarc_native_diagnostic_attach_storage_timed(
    struct zarc_native_app *,uint32_t service,
    const struct zarc_native_diagnostic_storage *,
    struct zarc_native_diagnostic_storage_budget);
enum zarc_result zarc_native_diagnostic_io_status(
    const struct zarc_native_app *,uint32_t service,uint16_t code,
    struct zarc_native_diagnostic_storage_budget *,
    struct zarc_native_diagnostic_io_sample *read,
    struct zarc_native_diagnostic_io_sample *write);
/* Deliberately immutable attachment: replacement is a new admitted
 * composition after owner shutdown and archive/disposition of old history.
 * Never remove an active diagnostic dependency to make a service available. */
/* Owner-only observation; valid even when stopped after a partial restore.
 * Refusal leaves out untouched. No I/O or authorization is performed. */
enum zarc_result zarc_native_diagnostic_storage_status(
    const struct zarc_native_app *,uint32_t service,uint16_t code,
    struct zarc_native_diagnostic_history_status *out);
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
