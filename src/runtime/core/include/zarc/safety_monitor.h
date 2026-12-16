/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_SAFETY_MONITOR_H
#define ZARC_SAFETY_MONITOR_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Allocated safety mechanisms and their reported status (ZARC-ASR-012,
 * ZARC-ASR-013, ZARC-ASR-028, with the freedom-from-interference and safety
 * communication declarations of ZARC-ASR-002 and ZARC-ASR-010).
 *
 * The module never operates ECC, a self-test, a fault collection unit or an
 * external PMIC/clock/voltage/thermal monitor. It admits reports only for
 * mechanisms the configuration allocates from an approved vendor facility,
 * retains the reported validity and readiness, and refuses to represent an
 * external protection device as replaced by software. Fault reaction compares
 * an observed detection plus response against the allocated budget in normal,
 * degraded and reset modes; the caller supplies both intervals.
 *
 * No heap, no clock, no I/O: every entry point is a bounded state transition
 * that leaves the record unchanged on refusal. */

#define ZARC_SAFETY_NAME_MAX 33
#define ZARC_SAFETY_ASSUMPTION_MAX 49

enum zarc_silicon {
    ZARC_SILICON_ECC,
    ZARC_SILICON_SELF_TEST,
    ZARC_SILICON_FAULT_COLLECTION,
    ZARC_SILICON_COUNT
};
enum zarc_monitor {
    ZARC_MONITOR_PMIC,
    ZARC_MONITOR_CLOCK,
    ZARC_MONITOR_VOLTAGE,
    ZARC_MONITOR_THERMAL,
    ZARC_MONITOR_COUNT
};
enum zarc_interference_axis {
    ZARC_AXIS_TIMING,
    ZARC_AXIS_MEMORY,
    ZARC_AXIS_DMA,
    ZARC_AXIS_ACCELERATOR,
    ZARC_AXIS_POWER_RESET,
    ZARC_AXIS_COUNT
};
/* Reported state of one allocated mechanism. UNALLOCATED is never reported. */
enum zarc_mechanism_state {
    ZARC_MECHANISM_UNALLOCATED,
    ZARC_MECHANISM_INIT_PENDING,
    ZARC_MECHANISM_READY,
    ZARC_MECHANISM_DEGRADED,
    ZARC_MECHANISM_FAILED
};
/* Allocated escalations a detected fault may select. */
enum zarc_safety_action { ZARC_SAFETY_NONE, ZARC_SAFETY_DEGRADE, ZARC_SAFETY_RESET };
enum zarc_fault_mode { ZARC_FAULT_NORMAL, ZARC_FAULT_DEGRADED, ZARC_FAULT_RESET };

struct zarc_safety_config {
    uint32_t silicon_allocated;   /* bit mask of enum zarc_silicon */
    uint32_t monitors_allocated;  /* bit mask of enum zarc_monitor */
    uint32_t axes_allocated;      /* bit mask of enum zarc_interference_axis */
    uint32_t escalations;         /* bit mask of DEGRADE|RESET */
    uint32_t reaction_budget_us;  /* allocated detection-to-response budget */
    uint32_t reset_allowance_us;  /* extra allocated reset and re-init time */
    char approval_ref[ZARC_SAFETY_NAME_MAX]; /* approved analysis reference */
};

struct zarc_safety {
    struct zarc_safety_config config;
    enum zarc_mechanism_state silicon[ZARC_SILICON_COUNT];
    bool silicon_validity[ZARC_SILICON_COUNT];
    char silicon_provider[ZARC_SILICON_COUNT][ZARC_SAFETY_NAME_MAX];
    bool monitor_valid[ZARC_MONITOR_COUNT];
    char monitor_owner[ZARC_MONITOR_COUNT][ZARC_SAFETY_NAME_MAX];
    bool monitor_independent[ZARC_MONITOR_COUNT];
    uint32_t axes_with_evidence;
    char axis_evidence[ZARC_AXIS_COUNT][ZARC_SAFETY_NAME_MAX];
    char comm_assumption[ZARC_SAFETY_ASSUMPTION_MAX];
    uint32_t comm_residual_ppm;
    uint32_t reports, refusals, escalations, budget_misses, missing_evidence;
    bool comm_model_recorded, configured;
    uint32_t comm_fault_model_mask; /* retained allocated model identity */
};

/* Requires an analysis reference, a non-zero reaction budget and at least one
 * allocated mechanism, monitor or interference axis. */
enum zarc_result zarc_safety_init(struct zarc_safety *safety,
    const struct zarc_safety_config *config);
bool zarc_safety_allocated(const struct zarc_safety *safety, enum zarc_silicon kind);
/* Admits a status report for an allocated mechanism. An unapproved provider,
 * an unallocated mechanism or a missing validity statement is refused. */
enum zarc_result zarc_silicon_report(struct zarc_safety *safety,
    enum zarc_silicon kind, enum zarc_mechanism_state state, const char *provider,
    bool validity_reported, bool vendor_approved);
/* True only when every allocated mechanism reported READY with validity. */
bool zarc_silicon_ready(const struct zarc_safety *safety);
/* Selects the allocated escalation for the reported severity. Severity zero
 * yields NONE. An action that the configuration does not allocate is refused
 * with ZARC_DENIED rather than approximated. */
enum zarc_result zarc_safety_escalate(struct zarc_safety *safety,
    enum zarc_silicon kind, uint32_t severity, enum zarc_safety_action *action);
/* Admits an external monitor status. The owner must name the protection role;
 * a report that does not preserve independent protection is refused. */
enum zarc_result zarc_monitor_report(struct zarc_safety *safety,
    enum zarc_monitor monitor, bool valid, const char *owner,
    bool preserves_independent_protection);
bool zarc_monitor_valid(const struct zarc_safety *safety, enum zarc_monitor monitor);
/* Records allocated freedom-from-interference evidence per axis (ASR-002). */
enum zarc_result zarc_interference_declare(struct zarc_safety *safety,
    enum zarc_interference_axis axis, const char *evidence_ref);
/* OK only when every allocated axis carries evidence; otherwise reports the
 * unproven axes and refuses the configuration. */
enum zarc_result zarc_interference_accept(const struct zarc_safety *safety,
    uint32_t *missing_axes);
/* Records the allocated safety communication fault model and residual error
 * (ASR-010). An empty assumption reference or a zero fault-model mask is
 * refused: an unanalysed residual is not an accepted one. */
enum zarc_result zarc_safety_comm_model(struct zarc_safety *safety,
    uint32_t fault_model_mask, uint32_t residual_error_ppm,
    const char *assumption_ref);
/* Compares detection plus response against the allocated budget. Degraded mode
 * uses the budget; reset mode additionally consumes the reset allowance. A
 * miss is reported as ZARC_EXPIRED with within_budget false. Elapsed output
 * saturates at UINT32_MAX; the verdict uses the full detection/response sum. */
enum zarc_result zarc_fault_reaction(struct zarc_safety *safety,
    enum zarc_fault_mode mode, uint32_t detection_us, uint32_t response_us,
    uint32_t *elapsed_us, bool *within_budget);
#ifdef __cplusplus
}
#endif
#endif
