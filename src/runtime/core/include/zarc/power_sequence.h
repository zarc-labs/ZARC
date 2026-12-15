/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_POWER_SEQUENCE_H
#define ZARC_POWER_SEQUENCE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate power-sequencing state (ZARC-SVC-023). An ordered plan energises
 * graded rails and de-energises them in reverse order. Each step requires the
 * rail feedback bit and honours the per-rail settle interval, which bounds
 * inrush. A required rail that does not report within step_timeout_ms faults
 * the sequence; the caller then applies the configured fallback state instead
 * of retrying implicitly. Optional rails are skipped and counted.
 *
 * The module is pure state: the caller drives GPIO, reads feedback and calls
 * advance. No heap, no timers, no implicit fallback. */
#define ZARC_POWER_RAILS 8u

struct zarc_power_rail {
    uint32_t id;        /* bit position in the feedback and state masks */
    uint32_t settle_ms; /* minimum interval before the next step */
    bool required;
};

struct zarc_power_plan {
    struct zarc_power_rail rails[ZARC_POWER_RAILS];
    uint32_t count;
    uint32_t step_timeout_ms;
    uint32_t fallback_mask;
};

struct zarc_power_sequence {
    struct zarc_power_plan plan;
    uint32_t index;
    uint32_t on_mask;
    uint32_t last_ms;
    uint32_t steps, faults, timeouts, skipped;
    bool started, complete, faulted, descending;
};

enum zarc_result zarc_power_plan_init(struct zarc_power_plan *plan,
    uint32_t step_timeout_ms, uint32_t fallback_mask);
enum zarc_result zarc_power_plan_add(struct zarc_power_plan *plan, uint32_t id,
    uint32_t settle_ms, bool required);
enum zarc_result zarc_power_start(struct zarc_power_sequence *sequence,
    const struct zarc_power_plan *plan, uint32_t now_ms);
/* Completes the running direction one rail at a time. ZARC_UNAVAILABLE means
 * "not yet" (settle interval or missing feedback) and leaves state intact. */
enum zarc_result zarc_power_advance(struct zarc_power_sequence *sequence,
    uint32_t now_ms, uint32_t feedback_mask);
enum zarc_result zarc_power_down(struct zarc_power_sequence *sequence,
    uint32_t now_ms);
/* Applies the plan fallback mask and latches the fault. */
enum zarc_result zarc_power_fallback(struct zarc_power_sequence *sequence);
bool zarc_power_complete(const struct zarc_power_sequence *sequence);
uint32_t zarc_power_on(const struct zarc_power_sequence *sequence);
#ifdef __cplusplus
}
#endif
#endif
