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
#ifdef __cplusplus
extern "C" {
#endif
enum zarc_result zarc_native_init(struct zarc_native_app *,uint8_t,uint16_t,void *,uint32_t (*)(void *),int (*)(void *,uint8_t,uint32_t));
enum zarc_result zarc_native_register(struct zarc_native_app *,const struct zarc_native_descriptor *);
enum zarc_result zarc_native_route_add(struct zarc_native_app *,uint32_t,uint32_t,uint8_t);
enum zarc_result zarc_native_compose(struct zarc_native_app *);
enum zarc_result zarc_native_discover(const struct zarc_native_app *,uint32_t,uint32_t,enum zarc_state *);
enum zarc_result zarc_native_start(struct zarc_native_app *);
/* Explicit caller-supplied startup window, using the platform monotonic clock.
 * A late synchronous callback is refused and rolled back after it returns;
 * this API cannot preempt a callback that fails to return. */
enum zarc_result zarc_native_start_timed(struct zarc_native_app *,uint32_t startup_window_ms);
enum zarc_result zarc_native_stop(struct zarc_native_app *);
enum zarc_result zarc_native_pause(struct zarc_native_app *,uint32_t);
enum zarc_result zarc_native_resume(struct zarc_native_app *,uint32_t);
enum zarc_result zarc_native_access(struct zarc_native_app *,uint32_t,uint8_t,uint32_t);
enum zarc_result zarc_native_dispatch(struct zarc_native_app *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
/* Containment is opt-in and must be selected by the admitted profile/caller.
 * Legacy dispatch retains stop-all behavior. Recovery of a faulted service
 * requires explicit stop/reinitialization; no retained state is trusted. */
enum zarc_native_fault_policy { ZARC_NATIVE_STOP_ALL, ZARC_NATIVE_CONTAIN };
enum zarc_result zarc_native_dispatch_policy(struct zarc_native_app *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t,enum zarc_native_fault_policy);
#ifdef __cplusplus
}
#endif
#endif
