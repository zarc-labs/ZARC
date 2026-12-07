/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_QUEUE_H
#define ZARC_NATIVE_QUEUE_H
#include "zarc/native_app.h"
/* Owner-thread queue for the existing native observation contract. Limits are
 * selected by the caller; storage ceiling reuses ZARC_EVENT_CAPACITY. */
struct zarc_native_route_limit { uint32_t source,destination; uint8_t resource,capacity; };
struct zarc_native_pending {
    uint32_t source,destination,epoch,generation,tick;
    uint8_t resource;
    size_t size;
    uint8_t wire[ZARC_NATIVE_OBSERVATION_MAX];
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
    bool reserved_routes;
    uint32_t dropped;
};
/* Policy, limits and report storage must outlive the queue; owner serializes
 * access and does not mutate the selected policy after initialization. */
#ifdef __cplusplus
extern "C" {
#endif
enum zarc_result zarc_native_queue_init(struct zarc_native_queue *,struct zarc_native_app *,uint8_t,uint8_t,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
/* Explicit per-route reservations enable fan-out. All reserved routes require
 * an initial authoritative snapshot; after loss, a newer snapshot is required.
 * Do not mix direct and queued delivery for a reserved route. */
enum zarc_result zarc_native_queue_init_routes(struct zarc_native_queue *,struct zarc_native_app *,uint8_t,const struct zarc_native_route_limit *,size_t,const struct zarc_native_lifecycle_policy *,struct zarc_native_transition_report *);
enum zarc_result zarc_native_enqueue(struct zarc_native_queue *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
enum zarc_result zarc_native_run_next(struct zarc_native_queue *);
/* Trusted selected transport explicitly identifies an authoritative snapshot.
 * The original codec, route and freshness checks still apply. */
enum zarc_result zarc_native_queue_snapshot(struct zarc_native_queue *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
/* Cancel pending work; invalidate those sources until explicit runtime epoch
 * recovery. No snapshot is synthesized from an incremental event. */
void zarc_native_queue_cancel(struct zarc_native_queue *);
#ifdef __cplusplus
}
#endif
#endif
