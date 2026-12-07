/* SPDX-License-Identifier: MIT */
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
/* Configure, initialize, step and shutdown are mandatory. Receive and reset
 * may be NULL only if the corresponding capability is not advertised.
 * Non-advertised operations are unavailable even if a callback is supplied. */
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
enum zarc_exec_callback_kind { ZARC_EXEC_CONFIGURE, ZARC_EXEC_INITIALIZE, ZARC_EXEC_RECEIVE,
    ZARC_EXEC_STEP, ZARC_EXEC_RESET, ZARC_EXEC_SHUTDOWN };
/* Latest completed callback only. Host monotonic ns relative to engine creation;
 * logical_time is the grant or current logical time. No sample before execution.
 * deadline_met is false when budget_ns is zero (deadline not assessed). */
struct zarc_exec_callback_sample {
    uint64_t epoch, logical_time, release_ns, complete_ns, budget_ns, sequence;
    uint32_t provider, source;
    size_t queued;
    int kind, callback_ok, deadline_met;
};
/* Previous completed epoch and cumulative discarded queue-record accounting.
 * Discard does not assert reversal of any partially executed effect. */
struct zarc_exec_queue_metrics {
    uint64_t previous_epoch, discarded_entries;
    size_t queued, high_water, previous_queued, previous_high_water;
};
struct zarc_exec_provider_info {
    uint32_t id, capabilities, abi;
    uint64_t resources;
    size_t queue_limit;
    int available;
};
size_t zarc_exec_size(void);
size_t zarc_exec_alignment(void);
zarc_exec *zarc_exec_create(void *, size_t, const struct zarc_exec_limits *);
int zarc_exec_destroy(zarc_exec *); /* refuses until stopped */
int zarc_exec_register(zarc_exec *, uint32_t, uint64_t, const struct zarc_exec_callbacks *,
                       const uint32_t *, size_t, size_t);
int zarc_exec_set_policy(zarc_exec *, uint32_t required, int explicit_routes, int reserved_queues);
int zarc_exec_allow_route(zarc_exec *, uint32_t, uint32_t, uint64_t);
int zarc_exec_discover(zarc_exec *, uint32_t, struct zarc_exec_provider_info *);
int zarc_exec_start(zarc_exec *);
int zarc_exec_submit(zarc_exec *, uint32_t, uint64_t, const struct zarc_exec_message *);
int zarc_exec_submit_wire(zarc_exec *, uint32_t, uint64_t, const uint8_t *, size_t);
int zarc_exec_encode(const struct zarc_exec_message *, uint8_t *, size_t);
int zarc_exec_seal(zarc_exec *, uint32_t, uint64_t, uint64_t);
int zarc_exec_step(zarc_exec *, uint64_t);
int zarc_exec_reset(zarc_exec *);
int zarc_exec_shutdown(zarc_exec *);
int zarc_exec_health_read(zarc_exec *, struct zarc_exec_health *);
int zarc_exec_progress_read(zarc_exec *, struct zarc_exec_progress *);
int zarc_exec_last_callback_read(zarc_exec *, struct zarc_exec_callback_sample *);
int zarc_exec_queue_metrics_read(zarc_exec *, struct zarc_exec_queue_metrics *);
#ifdef __cplusplus
}
#endif
#endif
