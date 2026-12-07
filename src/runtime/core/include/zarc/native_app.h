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
/* Optional explicitly supplied startup budgets. No implied product deadline.
 * Limits must cover each registered service exactly once. Reports include only
 * attempted start callbacks, in dependency order, and survive rollback. */
struct zarc_native_start_limit { uint32_t id,deadline_ms; };
struct zarc_native_start_sample {
    uint32_t id,release_ms,complete_ms,deadline_ms;
    enum zarc_result result;
};
struct zarc_native_start_report {
    struct zarc_native_start_sample samples[ZARC_MAX_SERVICES];
    uint8_t count;
};
enum zarc_result zarc_native_start(struct zarc_native_app *);
enum zarc_result zarc_native_start_bounded(struct zarc_native_app *,const struct zarc_native_start_limit *,size_t,struct zarc_native_start_report *);
enum zarc_result zarc_native_stop(struct zarc_native_app *);
enum zarc_result zarc_native_pause(struct zarc_native_app *,uint32_t);
enum zarc_result zarc_native_resume(struct zarc_native_app *,uint32_t);
enum zarc_result zarc_native_access(struct zarc_native_app *,uint32_t,uint8_t,uint32_t);
enum zarc_result zarc_native_dispatch(struct zarc_native_app *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
/* Selected independent-service policy. Failed callback/deadline invalidates
 * its dependency closure. Uncertain clock or failed cleanup still fails closed.
 * Faulted services require a successful full stop before restarting. */
enum zarc_result zarc_native_dispatch_isolated(struct zarc_native_app *,uint32_t,uint32_t,uint8_t,const uint8_t *,size_t);
#ifdef __cplusplus
}
#endif
#endif
