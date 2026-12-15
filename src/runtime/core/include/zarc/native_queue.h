/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_QUEUE_H
#define ZARC_NATIVE_QUEUE_H
#include "zarc/native_app.h"
/* Owner-thread queue for the existing native observation contract. Limits are
 * selected by the caller; storage ceiling reuses ZARC_EVENT_CAPACITY.
 * Allocate time for bounded array insertion/removal and route invalidation. */
struct zarc_native_route_limit { uint32_t source,destination; uint8_t resource,capacity; };
struct zarc_native_pending {
    uint32_t source,destination,epoch,generation,tick;
    uint8_t resource;
    size_t size;
    uint8_t wire[ZARC_NATIVE_OBSERVATION_MAX];
};
struct zarc_native_dispatch_sample {
    uint32_t source,destination,epoch,generation,release_ms,dispatch_ms,complete_ms,deadline_ms;
    uint8_t resource,queued;
    enum zarc_result result;
};
struct zarc_native_queue {
    struct zarc_native_app *app;
    const struct zarc_native_lifecycle_policy *policy;
    struct zarc_native_transition_report *report;
    struct zarc_native_pending items[ZARC_EVENT_CAPACITY];
    uint32_t epoch,high_water,refused,expired,cancelled;
    uint8_t limit,per_source,count;
    uint16_t invalid_routes;
    uint32_t floor[ZARC_NATIVE_ROUTES], generation[ZARC_NATIVE_ROUTES];
    uint8_t route_capacity[ZARC_NATIVE_ROUTES];
    uint8_t epoch_high_water, route_high_water[ZARC_NATIVE_ROUTES], route_epoch_high_water[ZARC_NATIVE_ROUTES];
    bool reserved_routes;
    uint16_t core_routes;
    uint8_t core_burst_limit, core_burst_used;
    uint32_t dropped,last_clock;
    uint32_t admitted,completed,failed_dispatch;
    struct zarc_native_observation latest[ZARC_NATIVE_ROUTES];
    /* Latest attempted callback, not the verdict of a later refused dispatch.
     * Compare its epoch, generation and route identity before using it. */
    struct zarc_native_dispatch_sample last_sample;
    bool clock_seen,clock_fault,sample_valid,counter_saturated;
};
/* Exact occupancy numerators and denominators; lifetime peaks cover the
 * entire initialization lifetime, including saturation tests. Epoch peaks
 * restart only at an admitted epoch transition. No approved workload or
 * timing verdict is encoded here. */
struct zarc_native_route_occupancy {
    uint32_t source,destination;
    uint8_t resource,capacity,pending,lifetime_peak,epoch_peak;
};
struct zarc_native_queue_metrics {
    uint32_t epoch,refused,expired,cancelled,dropped;
    uint8_t capacity,pending,lifetime_peak,epoch_peak,route_count;
    struct zarc_native_route_occupancy routes[ZARC_NATIVE_ROUTES];
    /* Enqueued incremental work only, excluding direct snapshots. When exact:
     * admitted = completed + failed_dispatch + cancelled + pending.
     * Failed dispatch is not a claim about physical effects. */
    uint32_t admitted,completed,failed_dispatch;
    bool counter_saturated; /* At least one lifetime count could not advance. */
};
/* Policy, limits and report storage must outlive the queue; owner serializes
 * access and does not mutate the selected policy after initialization. */
#ifdef __cplusplus
extern "C" {
#endif
enum zarc_result zarc_native_queue_init(struct zarc_native_queue *,struct zarc_native_app *,uint8_t,uint8_t,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
/* Explicit per-route reservations enable fan-out. All reserved routes require
 * an initial authoritative snapshot; after loss, a newer snapshot is required.
 * Reset while stopped at a new epoch before restarting reserved delivery.
 * Do not mix direct and queued delivery for a reserved route. */
enum zarc_result zarc_native_queue_init_routes(struct zarc_native_queue *,struct zarc_native_app *,uint8_t,const struct zarc_native_route_limit *,size_t,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
/* Optional fixed dispatch policy for a reserved-route queue. Configure once
 * before first start; route bits follow the composed app route inventory.
 * Consecutive core grants are bounded when bulk work is pending. This is
 * grant-order isolation, not a physical CPU or deadline guarantee. */
enum zarc_result zarc_native_queue_set_core_routes(struct zarc_native_queue *,uint16_t,uint8_t);
enum zarc_result zarc_native_queue_reset(struct zarc_native_queue *);
/* Non-mutating owner-thread observation of a live current-epoch queue.
 * A refused read leaves the output untouched. Neither a stale nor a stopped
 * queue is reported as an empty healthy queue. */
enum zarc_result zarc_native_queue_metrics_read(const struct zarc_native_queue *,struct zarc_native_queue_metrics *);
/* Reserved-route recovery view of the last accepted observation. Reads the
 * clock and may invalidate the route, so it mutates queue state; a refusal is
 * counted. Use zarc_native_queue_metrics_read for a read-only sample. */
enum zarc_result zarc_native_queue_advance_and_observe(struct zarc_native_queue *,uint32_t,uint32_t,uint8_t,struct zarc_native_observation *);
enum zarc_result zarc_native_enqueue(struct zarc_native_queue *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
enum zarc_result zarc_native_run_next(struct zarc_native_queue *);
/* Trusted selected transport explicitly identifies an authoritative snapshot.
 * The original codec, route and freshness checks still apply. */
enum zarc_result zarc_native_queue_snapshot(struct zarc_native_queue *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
/* Cancel pending work; invalidate those sources until explicit runtime epoch
 * recovery. No snapshot is synthesized from an incremental event. */
enum zarc_result zarc_native_queue_cancel(struct zarc_native_queue *);
#ifdef __cplusplus
}
#endif
#endif
