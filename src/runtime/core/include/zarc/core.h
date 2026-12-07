/* SPDX-License-Identifier: MIT */
#ifndef ZARC_CORE_H
#define ZARC_CORE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Candidate bounded bench contract, not an approved production ICD.
 * Single owner thread; callers serialize access. No hardware authority. */
#define ZARC_WIRE_SIZE 20u
#define ZARC_MAX_SERVICES 8u
#define ZARC_MAX_RESOURCES 16u
#define ZARC_EVENT_CAPACITY 8u
enum zarc_result { ZARC_OK, ZARC_INVALID, ZARC_INCOMPATIBLE, ZARC_DENIED,
    ZARC_EXPIRED, ZARC_CONFLICT, ZARC_UNAVAILABLE, ZARC_FULL, ZARC_UNKNOWN };
enum zarc_state { ZARC_STOPPED, ZARC_READY, ZARC_QUIESCENT, ZARC_FAULT };
struct zarc_request {
    uint8_t major, method, value, reserved;
    uint32_t session, id, valid_until_ms;
    uint32_t principal;
};
struct zarc_link {
    uint32_t session, last_id;
    struct zarc_request retained;
    bool available, retained_valid;
};
/* Additive synchronous executor for the existing scalar bench contract.
 * One retained outcome per link (the same retention scope as zarc_admit).
 * Zero-initialize before first open. Session numbers increase per executor;
 * the trusted binding supplies authenticated principal and monotonic ticks.
 * A handler result is not independent feedback or a physical-effect verdict. */
struct zarc_request_executor {
    struct zarc_link link;
    uint32_t last_session, principal, last_tick;
    enum zarc_result retained_result;
    bool busy, completed, clock_seen;
};
struct zarc_request_outcome { enum zarc_result handler_result; bool repeat; };
typedef enum zarc_result (*zarc_request_handler)(void *,const struct zarc_request *);
enum zarc_result zarc_request_executor_open(struct zarc_request_executor *,uint32_t session,uint32_t principal);
enum zarc_result zarc_request_executor_close(struct zarc_request_executor *);
/* Returns admission status. On OK, out reports the actual handler result or
 * the retained result of an identical retry. On refusal out is unchanged. */
enum zarc_result zarc_request_execute(struct zarc_request_executor *,const struct zarc_request *,
    uint32_t authenticated_principal,bool authorized,uint32_t now_ms,
    zarc_request_handler,void *,struct zarc_request_outcome *);
struct zarc_observation {
    uint32_t epoch, generation, timestamp_ms;
    uint8_t measured_value;
    bool valid;
};
struct zarc_service {
    uint16_t dependencies, resources;
    bool mandatory, hardware_ready;
    enum zarc_state state;
};
struct zarc_runtime {
    struct zarc_service services[ZARC_MAX_SERVICES];
    uint8_t count;
    bool admitted;
};
struct zarc_event {
    uint32_t epoch, sequence, timestamp_ms;
    uint16_t code;
};
struct zarc_queue {
    struct zarc_event events[ZARC_EVENT_CAPACITY];
    uint32_t dropped, high_water;
    uint8_t head, count;
};
struct zarc_timing {
    uint32_t samples, misses, max_elapsed_ms;
};

enum zarc_result zarc_decode(const uint8_t *wire,size_t len,struct zarc_request *out);
enum zarc_result zarc_encode(const struct zarc_request *request,uint8_t *wire,size_t len);
void zarc_link_open(struct zarc_link *link,uint32_t session);
void zarc_link_close(struct zarc_link *link);
/* Authorization refers to a pre-authenticated local principal supplied by
 * the caller. The wire principal is never proof of identity.
 * OK = admission only, not effect confirmation. repeat is explicitly set. */
enum zarc_result zarc_admit(struct zarc_link *link,const struct zarc_request *request,
    uint32_t authenticated_principal,bool authorized,uint32_t now_ms,bool *repeat);
enum zarc_result zarc_reconcile(const struct zarc_observation *obs,uint32_t expected_epoch,
    uint32_t previous_generation);
enum zarc_result zarc_compose(struct zarc_runtime *rt,const struct zarc_service *services,size_t count);
enum zarc_result zarc_start(struct zarc_runtime *rt);
void zarc_stop(struct zarc_runtime *rt);
enum zarc_result zarc_quiesce(struct zarc_runtime *rt,uint8_t service);
enum zarc_result zarc_resume(struct zarc_runtime *rt,uint8_t service);
void zarc_fault(struct zarc_runtime *rt,uint8_t service);
bool zarc_ready(const struct zarc_runtime *rt);
bool zarc_owns(const struct zarc_runtime *rt,uint8_t service,uint8_t resource);
enum zarc_result zarc_push(struct zarc_queue *q,const struct zarc_event *event);
enum zarc_result zarc_pop(struct zarc_queue *q,struct zarc_event *event);
enum zarc_result zarc_measure(struct zarc_timing *t,uint32_t release_ms,
    uint32_t complete_ms,uint32_t deadline_ms);
#endif
