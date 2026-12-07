/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_QUEUE_H
#define ZARC_NATIVE_QUEUE_H
#include "zarc/native_app.h"
/* Owner-thread queue for the existing flat observation candidate. The supplied
 * source is a trusted local binding, never the wire producer string alone.
 * Each route has a reserved budget and an independent snapshot/generation.
 * The compiled capacities are bench storage ceilings, not approved limits. */
struct zarc_native_queue_limit { uint32_t source,destination; uint8_t resource,capacity; };
struct zarc_native_stream_state {
    struct zarc_native_observation latest;
    uint32_t floor;
    uint8_t limit,pending;
    bool synchronized;
};
struct zarc_native_pending { struct zarc_native_observation observation; uint8_t route; };
struct zarc_native_dispatch_sample {
    uint32_t source,destination,epoch,generation,release_ms,dispatch_ms,complete_ms,deadline_ms;
    uint8_t resource,queued;
    enum zarc_result result;
};
struct zarc_native_queue {
    struct zarc_native_app *owner;
    struct zarc_native_stream_state streams[ZARC_NATIVE_ROUTES];
    struct zarc_native_pending items[ZARC_EVENT_CAPACITY];
    uint32_t epoch,last_clock,dropped,canceled,expired;
    uint8_t capacity,count,high_water;
    bool clock_seen,clock_fault,sample_valid;
    struct zarc_native_dispatch_sample last_sample;
};
#ifdef __cplusplus
extern "C" {
#endif
enum zarc_result zarc_native_queue_init(struct zarc_native_queue *,struct zarc_native_app *,uint8_t,const struct zarc_native_queue_limit *,size_t);
enum zarc_result zarc_native_queue_reset(struct zarc_native_queue *);
enum zarc_result zarc_native_queue_cancel(struct zarc_native_queue *);
enum zarc_result zarc_native_queue_snapshot(struct zarc_native_queue *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
enum zarc_result zarc_native_queue_submit(struct zarc_native_queue *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
enum zarc_result zarc_native_queue_dispatch(struct zarc_native_queue *);
enum zarc_result zarc_native_queue_observe(struct zarc_native_queue *,uint32_t,uint32_t,uint8_t,struct zarc_native_observation *);
#ifdef __cplusplus
}
#endif
#endif
