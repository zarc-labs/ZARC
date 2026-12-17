/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_EXECUTION_C_H
#define ZARC_EXECUTION_C_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define ZARC_EXEC_ABI 1u
#define ZARC_EXEC_CAP_ABSOLUTE_STEP 1u
#define ZARC_EXEC_CAP_RESET 2u
#define ZARC_EXEC_CAP_MESSAGE 4u
#define ZARC_EXEC_WIRE_SIZE 40u
/* Trusted host ABI, not a wire struct or a security boundary. Time is ns.
 * Callbacks return zero for success; context stays alive until shutdown.
 * Caller owns aligned storage; create/destroy require exclusive access. */
typedef struct zarc_exec zarc_exec;
enum zarc_exec_result { ZARC_EXEC_OK, ZARC_EXEC_INVALID, ZARC_EXEC_CONFLICT,
    ZARC_EXEC_DENIED, ZARC_EXEC_FULL, ZARC_EXEC_UNAVAILABLE, ZARC_EXEC_FAULT };
struct zarc_exec_limits {
    size_t providers, messages;
    uint64_t resources, callback_budget_ns;
    int require_seals;
};
struct zarc_exec_message {
    uint64_t time, sequence, epoch;
    uint32_t source, destination, value;
};
struct zarc_exec_callbacks {
    uint32_t abi, capabilities;
    void *context;
    int (*configure)(void *, uint32_t, uint64_t);
    int (*initialize)(void *);
    int (*receive)(void *, const struct zarc_exec_message *);
    int (*step)(void *, uint64_t);
    int (*reset)(void *);
    int (*shutdown)(void *);
};
struct zarc_exec_health {
    uint64_t time, epoch, grants, rejected, callbacks, max_callback_ns, deadline_misses;
    size_t queued, high_water, providers;
    int state, busy; /* state: 0 stopped, 1 ready, 2 fault */
};
struct zarc_exec_progress {
    uint64_t active_callback_ns;
    int callback_active, callback_overdue;
};
struct zarc_exec_provider_info {
    uint32_t id, capabilities, abi;
    uint64_t resources;
    size_t queue_limit;
    int available;
};
/* Additive API; existing C ABI records and wire layout are unchanged. */
enum zarc_exec_callback_kind { ZARC_EXEC_CALLBACK_NONE, ZARC_EXEC_CALLBACK_CONFIGURE,
    ZARC_EXEC_CALLBACK_INITIALIZE, ZARC_EXEC_CALLBACK_RECEIVE, ZARC_EXEC_CALLBACK_STEP,
    ZARC_EXEC_CALLBACK_RESET, ZARC_EXEC_CALLBACK_SHUTDOWN };
struct zarc_exec_provider_stats {
    size_t pending, high_water;
    uint64_t accepted, delivered, cancelled, uncertain, saturated;
    uint64_t callbacks, deadline_misses, last_begin_ns, last_end_ns, last_logical_time, last_epoch;
    int last_kind, last_callback_ok, last_overdue;
    uint64_t last_budget_ns;
    size_t last_queue_depth;
    uint64_t max_callback_ns;
};
/* Latest completed callback; output unchanged if no sample exists. */
struct zarc_exec_callback_sample {
    uint64_t epoch, logical_time, release_ns, complete_ns, budget_ns, sequence;
    uint32_t provider, source;
    size_t queued;
    int kind, callback_ok, deadline_met; /* zarc_exec_callback_kind; zero budget is not assessed */
};
int zarc_exec_last_callback_read(zarc_exec *,struct zarc_exec_callback_sample *);
/* Previous completed epoch and lifetime lifecycle-discard count. */
struct zarc_exec_queue_metrics {
    uint64_t previous_epoch, discarded_entries;
    size_t queued, high_water, previous_queued, previous_high_water;
};
int zarc_exec_queue_metrics_read(zarc_exec *,struct zarc_exec_queue_metrics *);
/* Additive lifetime grant evidence; source 0 aggregates all sources.
 * Refuses while a callback/grant is active; output remains unchanged on refusal.
 * counter_precision_lost mirrors the C++ QueueEvidence sticky saturation
 * disclosure (MD-D1-05): a nonzero value means an aggregate lifetime counter
 * reached the 64-bit width and is held there, so the sums are lower bounds.
 * Appended last so no existing field offset moves. */
struct zarc_exec_queue_evidence {
    uint64_t admitted, committed, cancelled, unresolved, full;
    size_t queued, high_water;
    int counter_precision_lost; /* 0 = exact, 1 = saturated aggregate */
};
int zarc_exec_queue_evidence_read(zarc_exec *,uint32_t source,struct zarc_exec_queue_evidence *);
/* Per-epoch source queue evidence; capacity is the admitted source limit. */
struct zarc_exec_provider_queue_health {
    uint64_t epoch, refused_full;
    size_t queued, high_water, capacity;
};
int zarc_exec_provider_queue_read(zarc_exec *,uint32_t,struct zarc_exec_provider_queue_health *);
size_t zarc_exec_size(void);
size_t zarc_exec_alignment(void);
zarc_exec *zarc_exec_create(void *, size_t, const struct zarc_exec_limits *);
int zarc_exec_destroy(zarc_exec *); /* refuses until stopped */
int zarc_exec_register(zarc_exec *, uint32_t, uint64_t, const struct zarc_exec_callbacks *,
                       const uint32_t *, size_t, size_t);
int zarc_exec_set_policy(zarc_exec *, uint32_t required, int explicit_routes, int reserved_queues);
int zarc_exec_allow_route(zarc_exec *, uint32_t, uint32_t, uint64_t);
int zarc_exec_discover(zarc_exec *, uint32_t, struct zarc_exec_provider_info *);
/* Positive provider override, only while stopped; existing global default retained. */
int zarc_exec_set_callback_budget(zarc_exec *,uint32_t provider,uint64_t budget_ns);
int zarc_exec_start(zarc_exec *);
int zarc_exec_submit(zarc_exec *, uint32_t, uint64_t, const struct zarc_exec_message *);
int zarc_exec_submit_wire(zarc_exec *, uint32_t, uint64_t, const uint8_t *, size_t);
int zarc_exec_encode(const struct zarc_exec_message *, uint8_t *, size_t);
int zarc_exec_seal(zarc_exec *, uint32_t, uint64_t, uint64_t);
int zarc_exec_step(zarc_exec *, uint64_t);
int zarc_exec_cancel(zarc_exec *,uint32_t source,uint64_t epoch,uint64_t sequence);
int zarc_exec_provider_stats_read(zarc_exec *,uint32_t,struct zarc_exec_provider_stats *);
int zarc_exec_reset(zarc_exec *);
int zarc_exec_shutdown(zarc_exec *);
int zarc_exec_health_read(zarc_exec *, struct zarc_exec_health *);
int zarc_exec_progress_read(zarc_exec *, struct zarc_exec_progress *);
/* Combined observation from one locked engine snapshot. */
int zarc_exec_snapshot_read(zarc_exec *,struct zarc_exec_health *,struct zarc_exec_progress *);
#ifdef __cplusplus
}
#endif
#endif
