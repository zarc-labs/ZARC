/* SPDX-License-Identifier: MIT */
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
/* Registered descriptors are copied; the caller's structure is not retained.
 * Every callback for one service receives the same `context` pointer, which
 * must outlive registration, the last lifecycle callback and the last
 * dispatch for that service. Callbacks run on the serialized owner thread and
 * must return; they must not block, retain the observation pointer, or
 * re-enter lifecycle, dispatch or arbitration APIs. */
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
/* Declared resource accounting and the basis of its evidence. A
 * zero-initialized basis is a declared estimate and is never reported as
 * experimentally measured or formally approved unless the caller states it. */
enum zarc_native_allocation_basis { ZARC_ALLOCATION_DECLARED = 0,
    ZARC_ALLOCATION_MEASURED = 1, ZARC_ALLOCATION_APPROVED = 2 };
struct zarc_native_allocation {
    uint32_t ram_bytes, flash_bytes, cpu_permille;
    enum zarc_native_allocation_basis basis;
};
/* Trusted target capability, execution mode and resource budget for one
 * composition. allow_zero_allocation decides whether a selected entry may
 * declare no RAM, flash and CPU allocation at all. */
struct zarc_native_selection_target {
    uint32_t known_features, available_features, known_modes, mode;
    struct zarc_native_allocation budget;
    bool allow_zero_allocation;
};
struct zarc_native_placement { uint32_t service_id, allowed_controllers; };
struct zarc_native_app {
    struct zarc_runtime logical;
    struct zarc_native_descriptor app[ZARC_MAX_SERVICES];
    struct zarc_native_route routes[ZARC_NATIVE_ROUTES];
    /* Lifetime totals since initialization; not reset by stop/epoch change. */
    struct zarc_timing timing;
    struct zarc_records *records;
    struct zarc_native_diagnostic_gate *diagnostic[ZARC_MAX_SERVICES];
    uint32_t epoch, generation[ZARC_MAX_SERVICES], active, delivered, refused;
    uint8_t count, capacity, route_count, order[ZARC_MAX_SERVICES];
    uint16_t allowed, started;
    bool running,busy,faulted;
    void *platform;
    uint32_t (*clock_ms)(void *);
    int (*resource)(void *,uint8_t,uint32_t);
    /* Retained composition evidence for the last admitted selection. */
    struct zarc_native_selection_target target;
    struct zarc_native_allocation allocated;
    struct zarc_native_placement placements[ZARC_MAX_SERVICES];
    uint32_t placement_controller, placement_known, selection_stack;
    uint8_t placement_count;
    bool target_bound, placed, mixed_basis;
    /* Retained checked-lifecycle configuration identity and cross-operation
     * clock high-water. policy_digest identifies the admitted transition
     * limits and fault policy; a different policy is refused while any
     * service remains live. */
    uint32_t policy_digest, last_clock;
    bool policy_seen, clock_seen;
    /* Cumulative per-service dispatch evidence; not a latency guarantee and
     * reset only by re-initialization. */
    uint32_t service_samples[ZARC_MAX_SERVICES], service_misses[ZARC_MAX_SERVICES];
    uint32_t service_delivered[ZARC_MAX_SERVICES], service_last_ms[ZARC_MAX_SERVICES];
};
/* One transactional selection copies the complete candidate runtime to stack
 * storage (sizeof(struct zarc_native_app) bytes) so a rejected composition
 * leaves the caller's runtime unchanged. This transient stack requirement is
 * not charged to the declared RAM budget and must be provisioned separately. */
#define ZARC_NATIVE_SELECTION_STACK_BYTES (sizeof(struct zarc_native_app))
struct zarc_native_selection_report {
    struct zarc_native_selection_target target;
    struct zarc_native_allocation totals;
    struct zarc_native_placement placements[ZARC_MAX_SERVICES];
    uint32_t controller, known_controllers, stack_bytes;
    uint8_t count;
    bool placed, mixed_basis;
};
struct zarc_native_service_evidence {
    uint32_t samples, misses, delivered, last_ms;
};
/* Shared lookup of a registered application by identifier: the table index, or
 * -1 when the table is absent or the identifier is unknown. Preconditions:
 * the runtime must be zero-initialized or initialized by zarc_native_init, so
 * `count` never exceeds the registered-service capacity. Callers must test the
 * result before indexing application tables. */
static inline int zarc_native_app_find(const struct zarc_native_app *r,uint32_t id)
{
    if (!r || r->count>ZARC_MAX_SERVICES) return -1;
    for (uint8_t i=0;i<r->count;++i) if (r->app[i].id==id) return (int)i;
    return -1;
}
/* Cumulative dispatch evidence for one registered service. `samples` counts
 * completed callback attempts, `misses` counts deadline failures and
 * `delivered` counts successful deliveries. These are observed counts, not a
 * measured latency distribution or a scheduling guarantee. */
static inline enum zarc_result zarc_native_service_timing(const struct zarc_native_app *r,
    uint32_t id,struct zarc_native_service_evidence *out)
{
    if (!r || !out) return ZARC_INVALID;
    const int i=zarc_native_app_find(r,id);
    if (i<0) return ZARC_INVALID;
    *out=(struct zarc_native_service_evidence){r->service_samples[i],r->service_misses[i],
        r->service_delivered[i],r->service_last_ms[i]};
    return ZARC_OK;
}
/* Retained composition report of an admitted selection: the target capability
 * and budget configuration, aggregate allocation and its evidence basis, the
 * placement decision and the transient stack requirement. Returns false when
 * no selection has been admitted by this runtime. */
static inline bool zarc_native_selection_report_of(const struct zarc_native_app *r,
    struct zarc_native_selection_report *out)
{
    if (!r || !out || !r->target_bound) return false;
    *out=(struct zarc_native_selection_report){.target=r->target,.totals=r->allocated,
        .controller=r->placement_controller,.known_controllers=r->placement_known,
        .stack_bytes=r->selection_stack,.count=r->placement_count,.placed=r->placed,
        .mixed_basis=r->mixed_basis};
    for (uint8_t i=0;i<r->placement_count && i<ZARC_MAX_SERVICES;++i)
        out->placements[i]=r->placements[i];
    return true;
}
/* Initialize a fresh runtime. Precondition: `r` must not hold a live
 * instance. The call overwrites the complete previous state without invoking
 * any stop or release callback, so the caller must first complete shutdown of
 * the prior runtime and release its external records, diagnostic gates and
 * descriptor resources. `capacity` is the maximum registered services. */
enum zarc_result zarc_native_init(struct zarc_native_app *,uint8_t,uint16_t,void *,uint32_t (*)(void *),int (*)(void *,uint8_t,uint32_t));
/* Optional bounded records owned by this runtime; attach before first start.
 * Record offers are best-effort: a successful lifecycle or dispatch result
 * does not establish evidence retention. Consumers must reconcile each lane's
 * offered/dropped/evicted counters before treating the lane as complete. */
enum zarc_result zarc_native_attach_records(struct zarc_native_app *,struct zarc_records *);
enum zarc_result zarc_native_register(struct zarc_native_app *,const struct zarc_native_descriptor *);
enum zarc_result zarc_native_route_add(struct zarc_native_app *,uint32_t,uint32_t,uint8_t);
enum zarc_result zarc_native_compose(struct zarc_native_app *);
enum zarc_result zarc_native_discover(const struct zarc_native_app *,uint32_t,uint32_t,enum zarc_state *);
enum zarc_result zarc_native_start(struct zarc_native_app *);
/* Aggregate caller-supplied startup window; synchronous callbacks must return.
 * No production timing allocation or callback preemption is implied. */
enum zarc_result zarc_native_start_timed(struct zarc_native_app *,uint32_t startup_window_ms);
/* Stop every started service in reverse dependency order, then the logical
 * runtime. On success the observation epoch advances and per-service delivery
 * generations restart at zero; the cumulative `timing`, `delivered`, `refused`
 * and per-service evidence counters are lifetime totals that deliberately
 * survive a stop and are reset only by re-initialization. */
enum zarc_result zarc_native_stop(struct zarc_native_app *);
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
 * retains the effective allocation and entry epoch; clock continuity is
 * checked within the transaction, not across unrelated owner operations. */
 * The admitted limits and fault policy are reduced to a retained identity
 * digest on the first accepted operation. Later operations must present the
 * same identity while any service is live; a different policy is refused with
 * ZARC_CONFLICT and requires a completed stop first (controlled replacement). */
enum zarc_native_transition_kind { ZARC_NATIVE_START, ZARC_NATIVE_STOP,
    ZARC_NATIVE_PAUSE, ZARC_NATIVE_RESUME };
enum zarc_native_fault_policy { ZARC_NATIVE_FAIL_STOP, ZARC_NATIVE_CONTAIN_DEPENDENTS };
struct zarc_native_transition_limits {
    uint32_t id, start_ms, stop_ms, pause_ms, resume_ms;
};
struct zarc_native_lifecycle_policy {
    const struct zarc_native_transition_limits *limits;
    size_t count;
    enum zarc_native_fault_policy fault_policy;
};
/* Per-transition evidence. `epoch` is the runtime observation epoch the
 * transition belongs to and `policy` is the retained lifecycle policy digest,
 * so two reports can be compared without re-deriving the admitted limits. */
struct zarc_native_transition_record {
    uint32_t service, begin_ms, end_ms, limit_ms;
    enum zarc_native_transition_kind kind;
    enum zarc_result result;
    bool callback_succeeded, timing_valid;
    uint32_t epoch, policy;
};
/* Each operation attempts cleanup at most once per service; failed cleanup
 * is retried only by an explicit later stop. Retain the report capacity.
 * Once policy and owner admission succeeds, the report replaces the preceding
 * one even if the operation is subsequently refused. Blocked cleanups are
 * listed separately from callbacks actually attempted. Archive each report
 * before reuse. Record-lane loss counts remain separate from this report. */
 * An accepted operation replaces the caller's report; a call rejected before
 * its operation-specific preconditions has been checked leaves the previous
 * report untouched. */
#define ZARC_NATIVE_TRANSITION_RECORDS (3u * ZARC_MAX_SERVICES)
struct zarc_native_transition_report {
    struct zarc_native_transition_record records[ZARC_NATIVE_TRANSITION_RECORDS];
    size_t count;
    uint32_t omitted;
    uint32_t epoch;
    enum zarc_native_fault_policy fault_policy;
    struct zarc_native_transition_limits limits[ZARC_MAX_SERVICES];
    size_t policy_count;
    uint32_t blocked_cleanup[ZARC_MAX_SERVICES];
    size_t blocked_count;
    uint32_t startup_window_ms,startup_elapsed_ms;
    enum zarc_result startup_window_result;
    bool startup_window_sampled;
    /* Aggregate startup budget declared for this operation and its verdict.
     * window_declared is false for an untimed start; window_met is true only
     * when every started service and the logical runtime completed inside the
     * declared window. */
    uint32_t startup_window_ms;
    bool window_declared, window_met;
    /* Services whose cleanup was blocked by a retained dependent. A blocked
     * entry records no callback: begin_ms, end_ms and limit_ms are zero and
     * result is ZARC_CONFLICT. Retained dependents must be stopped first. */
    struct zarc_native_transition_record blocked[ZARC_MAX_SERVICES];
    size_t blocked_count;
    uint32_t blocked_omitted;
};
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
