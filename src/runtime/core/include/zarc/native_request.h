/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_REQUEST_H
#define ZARC_NATIVE_REQUEST_H
#include "zarc/native_app.h"
/* Selected existing fixed request contract (not an approved production ICD).
 * Single-owner caller binds verified local principal and policy externally.
 * One retained result matches zarc_link's existing retention semantics.
 * Retain evidence externally before closure or epoch change; historical
 * outcomes are deliberately not readable through an unavailable live route. */
struct zarc_native_request_outcome {
    enum zarc_result handler_status, verdict;
    uint32_t epoch,id,started_ms,completed_ms;
    bool retained;
};
/* Zero-initialize before first open; close preserves session history. */
struct zarc_native_request_link {
    struct zarc_link admission;
    struct zarc_native_app *runtime;
    uint32_t last_session,epoch,principal,source,destination;
    uint32_t last_clock; /* Local nonwrapping clock, scoped to this session. */
    uint8_t resource;
    void *context;
    enum zarc_result (*handler)(void *,const struct zarc_request *);
    struct zarc_native_request_outcome result;
    /* Per-session, counts new handler attempts only (not retained retries). */
    uint64_t attempted,ambiguous,late,clock_regressions;
    bool counter_saturated;
};
#ifdef __cplusplus
extern "C" {
#endif
enum zarc_result zarc_native_request_open(struct zarc_native_request_link *,struct zarc_native_app *,uint32_t,uint32_t,uint32_t,uint32_t,uint8_t,void *,enum zarc_result (*)(void *,const struct zarc_request *));
enum zarc_result zarc_native_request_close(struct zarc_native_request_link *);
enum zarc_result zarc_native_request_invoke(struct zarc_native_request_link *,uint32_t,bool,const uint8_t *,size_t,struct zarc_native_request_outcome *);
enum zarc_result zarc_native_request_outcome_read(const struct zarc_native_request_link *,uint32_t,bool,uint32_t,uint32_t,struct zarc_native_request_outcome *);
#ifdef __cplusplus
}
#endif
#endif
