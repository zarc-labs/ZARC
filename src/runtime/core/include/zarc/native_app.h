/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_APP_H
#define ZARC_NATIVE_APP_H
#include "zarc/native_observation.h"
#include "zarc/native_records.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Single native owner thread. RTOS message queue/timer/ISR binding owns scheduling.
 * Trusted platform supplies identity, monotonic clock and mediated resource broker.
 * Descriptor callback context storage must outlive the admitted runtime. */
#define ZARC_NATIVE_APP_ABI 1u
#define ZARC_NATIVE_ROUTES 16u
struct zarc_native_descriptor {
    uint32_t id, abi, deadline_ms;
    char producer[33];
    uint16_t resources;
    bool mandatory;
    uint8_t dependency_count;
    uint32_t dependencies[ZARC_MAX_SERVICES-1];
    void *context;
    int (*start)(void *), (*stop)(void *), (*pause)(void *), (*resume)(void *);
    int (*event)(void *,const struct zarc_native_observation *);
};
struct zarc_native_route { uint32_t source,destination; uint8_t resource; };
struct zarc_native_diagnostic_gate;
enum zarc_native_fault_policy { ZARC_NATIVE_FAIL_STOP, ZARC_NATIVE_CONTAIN_DEPENDENTS };
struct zarc_native_transition_limits {
    uint32_t id, start_ms, stop_ms, pause_ms, resume_ms;
};
struct zarc_native_lifecycle_policy {
    const struct zarc_native_transition_limits *limits;
    size_t count;
    enum zarc_native_fault_policy fault_policy;
};
struct zarc_native_app {
    struct zarc_runtime logical;
    struct zarc_native_descriptor app[ZARC_MAX_SERVICES];
    struct zarc_native_route routes[ZARC_NATIVE_ROUTES];
    /* Lifetime totals since initialization; not reset by stop/epoch change. */
    struct zarc_timing timing;
    struct zarc_timing service_timing[ZARC_MAX_SERVICES];
    struct zarc_records *records;
    struct zarc_native_diagnostic_gate *diagnostic[ZARC_MAX_SERVICES];
    uint32_t epoch, generation[ZARC_MAX_SERVICES], active, delivered, refused;
    uint8_t count, capacity, route_count, order[ZARC_MAX_SERVICES];
    uint16_t allowed, started;
    bool running,busy,faulted;
    void *platform;
    uint32_t (*clock_ms)(void *);
    int (*resource)(void *,uint8_t,uint32_t);
    /* High-water of checked lifecycle callback clock samples, since init. */
    uint32_t lifecycle_clock_high_water;
    bool lifecycle_clock_seen;
    /* Owner-selected continuity policy for this admitted composition. */
    struct zarc_native_transition_limits bound_lifecycle_limits[ZARC_MAX_SERVICES];
    enum zarc_native_fault_policy bound_lifecycle_fault_policy;
    bool lifecycle_policy_bound;
};
/* Shared lookup of a registered application by identifier: the table index, or
 * -1 when the table is absent or the identifier is unknown. Callers must test
 * the result before indexing application tables. */
static inline int zarc_native_app_find(const struct zarc_native_app *r,uint32_t id)
{
    if (!r || r->count>ZARC_MAX_SERVICES) return -1;
    for (uint8_t i=0;i<r->count;++i) if (r->app[i].id==id) return (int)i;
    return -1;
}
/* Initialize fresh storage only. Before replacing an existing object, the
 * owner must complete shutdown, release all resources and retain evidence. */
enum zarc_result zarc_native_init(struct zarc_native_app *,uint8_t,uint16_t,void *,uint32_t (*)(void *),int (*)(void *,uint8_t,uint32_t));
/* Optional bounded records owned by this runtime; attach before first start. */
enum zarc_result zarc_native_attach_records(struct zarc_native_app *,struct zarc_records *);
enum zarc_result zarc_native_register(struct zarc_native_app *,const struct zarc_native_descriptor *);
enum zarc_result zarc_native_route_add(struct zarc_native_app *,uint32_t,uint32_t,uint8_t);
enum zarc_result zarc_native_compose(struct zarc_native_app *);
enum zarc_result zarc_native_discover(const struct zarc_native_app *,uint32_t,uint32_t,enum zarc_state *);
enum zarc_result zarc_native_start(struct zarc_native_app *);
/* Aggregate caller-supplied startup window; synchronous callbacks must return.
 * No production timing allocation or callback preemption is implied. */
enum zarc_result zarc_native_start_timed(struct zarc_native_app *,uint32_t startup_window_ms);
/* Stop retains admitted descriptors, routes and lifetime evidence. Restart
 * uses that same composition; replacement requires fresh owner-managed storage. */
enum zarc_result zarc_native_stop(struct zarc_native_app *);
/* Owner-only lifetime response-time observations for a destination service;
 * these are release-to-completion samples, not independent execution time.
 * Refusal leaves out untouched. */
static inline enum zarc_result zarc_native_service_timing(const struct zarc_native_app *r,
    uint32_t service,struct zarc_timing *out)
{
    if (!r || !out) return ZARC_INVALID;
    if (r->busy) return ZARC_CONFLICT;
    const int i=zarc_native_app_find(r,service);
    if (i<0) return ZARC_UNAVAILABLE;
    *out=r->service_timing[i];
    return ZARC_OK;
}
enum zarc_result zarc_native_pause(struct zarc_native_app *,uint32_t);
enum zarc_result zarc_native_resume(struct zarc_native_app *,uint32_t);
/* Function availability is separate from service lifecycle readiness.
 * Evaluate using the serialized owner's current monotonic time. */
enum zarc_result zarc_native_function_available(const struct zarc_native_app *,uint32_t service,uint32_t now);
enum zarc_result zarc_native_access(struct zarc_native_app *,uint32_t,uint8_t,uint32_t);
enum zarc_result zarc_native_dispatch(struct zarc_native_app *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
/* Additive checked lifecycle API. Limits are caller-selected, per service;
 * no default or product timing allocation is implied. Callbacks are synchronous
 * and must return; observed elapsed time is not a preemption guarantee.
 * The caller supplies policy independently for each operation. The report
 * retains the effective allocation and entry epoch. Checked lifecycle callback
 * samples must remain monotonic across operations, including cleanup and stop.
 * This does not measure unrelated platform calls or establish physical timing. */
enum zarc_native_transition_kind { ZARC_NATIVE_START, ZARC_NATIVE_STOP,
    ZARC_NATIVE_PAUSE, ZARC_NATIVE_RESUME };
struct zarc_native_transition_record {
    uint32_t service, begin_ms, end_ms, limit_ms;
    enum zarc_native_transition_kind kind;
    enum zarc_result result;
    bool callback_succeeded, timing_valid;
};
/* The report holds the effective policy before any callback runs. The owner
 * must keep report storage exclusive during the call.
 * Each operation attempts cleanup at most once per service; failed cleanup
 * is retried only by an explicit later stop. Retain the report capacity.
 * Once policy and owner admission succeeds, the report replaces the preceding
 * one even if the operation is subsequently refused. Blocked cleanups are
 * listed separately from callbacks actually attempted. Archive each report
 * before reuse. Record-lane loss counts remain separate from this report. */
#define ZARC_NATIVE_TRANSITION_RECORDS (3u * ZARC_MAX_SERVICES)
struct zarc_native_transition_report {
    struct zarc_native_transition_record records[ZARC_NATIVE_TRANSITION_RECORDS];
    size_t count;
    uint32_t omitted;
    uint32_t epoch;
    enum zarc_native_fault_policy fault_policy;
    /* Exact policy identity: fault_policy and the first policy_count entries,
     * sorted by service ID. Compare fields independently of the entry epoch. */
    struct zarc_native_transition_limits limits[ZARC_MAX_SERVICES];
    size_t policy_count;
    uint32_t blocked_cleanup[ZARC_MAX_SERVICES];
    size_t blocked_count;
    uint32_t startup_window_ms,startup_elapsed_ms;
    enum zarc_result startup_window_result;
    bool startup_window_sampled;
};
/* Opt in after composition while fully stopped. The owner supplies a policy
 * covering every registered service. The runtime copies it, refuses a change
 * to any checked operation's policy, and refuses unchecked start, stop,
 * pause, resume and dispatch. The binding survives stop/restart; replacement
 * uses a fresh composition after checked shutdown and evidence retention. */
enum zarc_result zarc_native_bind_lifecycle_policy(struct zarc_native_app *,
    const struct zarc_native_lifecycle_policy *);
enum zarc_result zarc_native_start_checked(struct zarc_native_app *,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
/* Combine per-transition limits and a nonzero aggregate startup window. */
enum zarc_result zarc_native_start_checked_timed(struct zarc_native_app *,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *,uint32_t startup_window_ms);
/* Controller readiness is published only outside transitions. Query on the owner thread. */
bool zarc_native_ready(const struct zarc_native_app *);
enum zarc_result zarc_native_stop_checked(struct zarc_native_app *,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
enum zarc_result zarc_native_pause_checked(struct zarc_native_app *,uint32_t,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
enum zarc_result zarc_native_resume_checked(struct zarc_native_app *,uint32_t,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
enum zarc_result zarc_native_dispatch_checked(struct zarc_native_app *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
/* Trusted transport must establish snapshot authority before recovery. */
enum zarc_result zarc_native_dispatch_snapshot_checked(struct zarc_native_app *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
/* Internal single-owner route cursor, with actual callback boundary evidence. */
struct zarc_native_callback_sample { uint32_t begin_ms,end_ms; bool attempted,clock_regressed; };
enum zarc_result zarc_native_dispatch_route_checked(struct zarc_native_app *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *,uint32_t *,bool,uint32_t,struct zarc_native_callback_sample *);
/* Explicit local recovery; routed services require a new runtime epoch and
 * validated external reconciliation, so this API refuses them. */
enum zarc_result zarc_native_recover_checked(struct zarc_native_app *,uint32_t,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
#ifdef __cplusplus
}
#endif
#endif
