/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/session_reset.h"

#include <string.h>

enum zarc_result zarc_session_init(struct zarc_session *session, uint32_t epoch,
    uint32_t now_ms)
{
    if (session == NULL) return ZARC_INVALID;
    if (epoch == 0u) return ZARC_INVALID;
    memset(session, 0, sizeof(*session));
    session->epoch = epoch;
    session->cause = ZARC_RESET_POWER_ON;
    session->snapshot_ms = now_ms;
    /* Nothing was snapshotted yet, so no assumption can be made. */
    session->snapshot_fresh = false;
    return ZARC_OK;
}

enum zarc_result zarc_session_reset(struct zarc_session *session,
    enum zarc_reset_cause cause, bool retained_valid, uint32_t retained_epoch,
    uint32_t now_ms)
{
    uint32_t previous;
    if (session == NULL) return ZARC_INVALID;
    if ((unsigned)cause > (unsigned)ZARC_RESET_EXTERNAL) return ZARC_INVALID;
    if (session->epoch == 0u) return ZARC_INVALID;
    previous = session->epoch;
    session->epoch = previous + 1u;
    if (session->epoch == 0u) return ZARC_INVALID;
    session->cause = cause;
    /* Every prior assumption dies with the old epoch. */
    session->assumption_count = 0u;
    session->snapshot_fresh = false;
    session->snapshot_ms = now_ms;
    /* Retained state survives a software reset only: a cold, watchdog or
     * external reset has no approved retained-state reuse. */
    session->retained_reused = cause == ZARC_RESET_SOFTWARE && retained_valid &&
        retained_epoch == previous;
    return ZARC_OK;
}

enum zarc_result zarc_session_snapshot(struct zarc_session *session,
    uint32_t now_ms)
{
    if (session == NULL) return ZARC_INVALID;
    if (session->epoch == 0u) return ZARC_INVALID;
    session->snapshot_ms = now_ms;
    session->snapshot_fresh = true;
    return ZARC_OK;
}

enum zarc_result zarc_session_assume(struct zarc_session *session, uint32_t key,
    uint32_t now_ms)
{
    size_t i;
    if (session == NULL) return ZARC_INVALID;
    if (session->epoch == 0u) return ZARC_INVALID;
    if (key == 0u) return ZARC_INVALID;
    /* An assumption without a fresh snapshot could be a pre-reset one. */
    if (!session->snapshot_fresh) {
        session->refusals++;
        return ZARC_DENIED;
    }
    for (i = 0; i < session->assumption_count; i++)
        if (session->assumptions[i] == key) return ZARC_CONFLICT;
    if (session->assumption_count >= ZARC_SESSION_ASSUMPTIONS) {
        session->refusals++;
        return ZARC_FULL;
    }
    session->assumptions[session->assumption_count] = key;
    session->assumption_count++;
    session->snapshot_ms = now_ms;
    return ZARC_OK;
}

bool zarc_session_epoch_matches(const struct zarc_session *session,
    uint32_t epoch)
{
    if (session == NULL) return false;
    if (session->epoch == 0u || epoch == 0u) return false;
    return session->epoch == epoch;
}
