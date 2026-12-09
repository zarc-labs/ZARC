/* SPDX-License-Identifier: MIT */
#ifndef ZARC_CORE_H
#define ZARC_CORE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Candidate bounded bench contract, not an approved production ICD.
 * Single owner thread; callers serialize access. No hardware authority. */
#define ZARC_WIRE_SIZE 20u
#define ZARC_MAX_SERVICES 8u
#define ZARC_MAX_RESOURCES 16u
#define ZARC_EVENT_CAPACITY 8u
#define ZARC_RECORD_CLASSES 4u
#define ZARC_RECORD_SLOTS 8u
/* Shared diagnostic record kind codes; wire-visible identities. */
enum zarc_record_class { ZARC_RECORD_FAULT=0, ZARC_RECORD_LOG=1,
    ZARC_RECORD_TELEMETRY=2, ZARC_RECORD_TRACE=3 };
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
/* Synchronous single-owner invocation over the existing candidate contract.
 * The binding supplies the verified principal and authorization policy. The
 * return value describes admission; outcome is the actual handler result.
 * Refusal leaves the caller's output unchanged; only OK publishes a result.
 * Handler outcome is not independent effect confirmation. */
struct zarc_invocation_result {
    enum zarc_result outcome;
    uint32_t begin_ms, end_ms;
    bool repeat, outcome_valid, deadline_missed, timing_valid;
};
struct zarc_invocation {
    struct zarc_link link;
    uint32_t last_session, principal, last_clock, handler_limit_ms;
    bool busy;
    void *context;
    uint32_t (*clock_ms)(void *);
    bool (*authorize)(void *,uint32_t,const struct zarc_request *);
    enum zarc_result (*handle)(void *,const struct zarc_request *);
    struct zarc_invocation_result retained;
};
/* Zero-initialize before first open. Session identifiers increase without wrap;
 * zero handler limit means no allocated handler deadline, not zero latency. */
enum zarc_result zarc_invocation_open(struct zarc_invocation *,uint32_t,uint32_t,uint32_t,void *,uint32_t (*)(void *),bool (*)(void *,uint32_t,const struct zarc_request *),enum zarc_result (*)(void *,const struct zarc_request *));
enum zarc_result zarc_invocation_close(struct zarc_invocation *);
enum zarc_result zarc_invoke(struct zarc_invocation *,const struct zarc_request *,struct zarc_invocation_result *);
enum zarc_result zarc_reconcile(const struct zarc_observation *obs,uint32_t expected_epoch,
    uint32_t previous_generation);
/* Zero-initialize rt before first composition. Composition is refused while a
 * composition is admitted. zarc_stop only stops services; zarc_decompose is the
 * dedicated operation that releases admission so the runtime may be composed
 * again. */
enum zarc_result zarc_compose(struct zarc_runtime *rt,const struct zarc_service *services,size_t count);
enum zarc_result zarc_start(struct zarc_runtime *rt);
/* Logical stop of every service. Admission is retained; use zarc_decompose to
 * release the admitted composition. */
void zarc_stop(struct zarc_runtime *rt);
/* Release an admitted composition. Refused with ZARC_CONFLICT unless every
 * service is STOPPED; on ZARC_OK rt is restored to its zero-initialized state. */
enum zarc_result zarc_decompose(struct zarc_runtime *rt);
enum zarc_result zarc_quiesce(struct zarc_runtime *rt,uint8_t service);
enum zarc_result zarc_resume(struct zarc_runtime *rt,uint8_t service);
void zarc_fault(struct zarc_runtime *rt,uint8_t service);
bool zarc_ready(const struct zarc_runtime *rt);
bool zarc_owns(const struct zarc_runtime *rt,uint8_t service,uint8_t resource);
enum zarc_result zarc_push(struct zarc_queue *q,const struct zarc_event *event);
enum zarc_result zarc_pop(struct zarc_queue *q,struct zarc_event *event);
enum zarc_result zarc_measure(struct zarc_timing *t,uint32_t release_ms,
    uint32_t complete_ms,uint32_t deadline_ms);
#ifdef __cplusplus
}
#endif
#endif
