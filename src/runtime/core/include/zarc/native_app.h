/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_APP_H
#define ZARC_NATIVE_APP_H
#include "zarc/native_observation.h"
/* Single native owner thread. RTOS message queue/timer/ISR binding owns scheduling.
 * Trusted platform supplies identity, monotonic clock and mediated resource broker. */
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
struct zarc_native_app {
    struct zarc_runtime logical;
    struct zarc_native_descriptor app[ZARC_MAX_SERVICES];
    struct zarc_native_route routes[ZARC_NATIVE_ROUTES];
    struct zarc_timing timing;
    uint32_t epoch, generation[ZARC_MAX_SERVICES], active, delivered, refused;
    uint8_t count, capacity, route_count, order[ZARC_MAX_SERVICES];
    uint16_t allowed, started;
    bool running,busy,faulted;
    void *platform;
    uint32_t (*clock_ms)(void *);
    int (*resource)(void *,uint8_t,uint32_t);
};
enum zarc_result zarc_native_init(struct zarc_native_app *,uint8_t,uint16_t,void *,uint32_t (*)(void *),int (*)(void *,uint8_t,uint32_t));
enum zarc_result zarc_native_register(struct zarc_native_app *,const struct zarc_native_descriptor *);
enum zarc_result zarc_native_route_add(struct zarc_native_app *,uint32_t,uint32_t,uint8_t);
enum zarc_result zarc_native_compose(struct zarc_native_app *);
enum zarc_result zarc_native_discover(const struct zarc_native_app *,uint32_t,uint32_t,enum zarc_state *);
enum zarc_result zarc_native_start(struct zarc_native_app *);
enum zarc_result zarc_native_stop(struct zarc_native_app *);
enum zarc_result zarc_native_pause(struct zarc_native_app *,uint32_t);
enum zarc_result zarc_native_resume(struct zarc_native_app *,uint32_t);
enum zarc_result zarc_native_access(struct zarc_native_app *,uint32_t,uint8_t,uint32_t);
enum zarc_result zarc_native_dispatch(struct zarc_native_app *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
/* Additive profile-bound lifecycle entrypoints; existing ABI 1 structures
 * and calls are unchanged. The caller supplies allocated per-service budgets.
 * These are observed elapsed-time checks, not preemptive callback deadlines.
 * A cleanup callback must be retry-safe, including after an over-budget return. */
enum zarc_native_transition_kind { ZARC_NATIVE_START, ZARC_NATIVE_STOP, ZARC_NATIVE_PAUSE, ZARC_NATIVE_RESUME };
struct zarc_native_lifecycle_budget { uint32_t id, start_ms, stop_ms, pause_ms, resume_ms; };
struct zarc_native_transition_sample {
    uint32_t id, release_ms, complete_ms, deadline_ms;
    enum zarc_native_transition_kind kind;
    int callback_result;
    bool clock_valid, deadline_met;
};
/* At most one start and one cleanup per service in a single transaction. */
#define ZARC_NATIVE_TRANSITION_SAMPLES (2u*ZARC_MAX_SERVICES)
struct zarc_native_transition_report {
    struct zarc_native_transition_sample samples[ZARC_NATIVE_TRANSITION_SAMPLES];
    size_t count;
};
/* START/STOP use id=0; PAUSE/RESUME require an existing service ID.
 * All registered services must have one positive budget for each transition.
 * Invalid policy is refused before callbacks and leaves report unchanged. */
enum zarc_result zarc_native_transition(struct zarc_native_app *,enum zarc_native_transition_kind,uint32_t id,
    const struct zarc_native_lifecycle_budget *,size_t,struct zarc_native_transition_report *);
/* Apply the same explicit policy to cleanup caused by a failed event. */
enum zarc_result zarc_native_dispatch_timed(struct zarc_native_app *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t,
    const struct zarc_native_lifecycle_budget *,size_t,struct zarc_native_transition_report *);
#endif
