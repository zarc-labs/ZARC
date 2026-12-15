/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_SESSION_RESET_H
#define ZARC_SESSION_RESET_H

#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate reset epoch and retained-state admission contract (ZARC-SVC-007).
 *
 * A reset opens a new epoch. Every prior session assumption is invalidated,
 * the old epoch is rejected, and a value is reusable only after a fresh
 * snapshot of state that the reset cause allows to be retained. A cold or
 * watchdog reset never reuses retained state, whatever the storage claims.
 * No I/O. */

#define ZARC_SESSION_ASSUMPTIONS 8u

enum zarc_reset_cause {
    ZARC_RESET_POWER_ON = 0,
    ZARC_RESET_WATCHDOG,
    ZARC_RESET_SOFTWARE,
    ZARC_RESET_EXTERNAL
};

struct zarc_session {
    uint32_t epoch;
    enum zarc_reset_cause cause;
    uint32_t assumptions[ZARC_SESSION_ASSUMPTIONS];
    uint8_t assumption_count;
    uint32_t refusals;
    uint32_t snapshot_ms;
    bool retained_reused;
    bool snapshot_fresh;
};

/* Opens the first epoch. A zero epoch is not a session identity. */
enum zarc_result zarc_session_init(struct zarc_session *session, uint32_t epoch,
    uint32_t now_ms);
/* Opens the next epoch and invalidates every prior assumption. Retained state
 * is reused only on a software reset, only when it is valid and only when it
 * belongs to the epoch being replaced; reuse still requires a fresh snapshot. */
enum zarc_result zarc_session_reset(struct zarc_session *session,
    enum zarc_reset_cause cause, bool retained_valid, uint32_t retained_epoch,
    uint32_t now_ms);
/* Takes the fresh snapshot that retained reuse depends on. */
enum zarc_result zarc_session_snapshot(struct zarc_session *session,
    uint32_t now_ms);
/* An assumption is refused until a fresh snapshot exists, so no assumption
 * from before the reset can be carried into the new epoch. */
enum zarc_result zarc_session_assume(struct zarc_session *session,
    uint32_t key, uint32_t now_ms);
/* A call carrying an old epoch is rejected; only the current epoch matches. */
bool zarc_session_epoch_matches(const struct zarc_session *session,
    uint32_t epoch);
#ifdef __cplusplus
}
#endif
#endif
