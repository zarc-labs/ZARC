/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NETWORK_MANAGEMENT_H
#define ZARC_NETWORK_MANAGEMENT_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate per-network communication management contract (ZARC-SVC-019).
 *
 * Each network is coordinated under its own explicit policy: a bounded wake
 * window, selective wake, and coalescing of repeated or simultaneous wake
 * requests. Loss of one network is recorded against that network only, so the
 * remaining networks stay awake and their power allocations remain valid.
 * Callers supply the events and timestamps; this module never drives I/O. */

#define ZARC_NM_NETWORKS 6u
#define ZARC_NM_REASONS 8u

enum zarc_nm_state {
    ZARC_NM_SLEEP = 0,
    ZARC_NM_WAKE_REQUEST,
    ZARC_NM_AWAKE,
    ZARC_NM_SHUTDOWN
};

/* A policy is explicit: an unbounded wake window is not a policy and is
 * refused, because it cannot bound wake-event handling. */
struct zarc_nm_policy {
    uint32_t wake_window_ms;
    uint32_t sleep_hold_ms;
    bool allow_selective_wake;
    bool allow_shutdown;
};

struct zarc_nm_network {
    uint16_t id;
    struct zarc_nm_policy policy;
    enum zarc_nm_state state;
    uint32_t wake_requested_ms;
    uint32_t wake_latency_ms;
    uint32_t reasons;
    uint32_t repeated;
    bool registered;
    bool lost;
};

struct zarc_nm {
    struct zarc_nm_network networks[ZARC_NM_NETWORKS];
    uint32_t refusals;
    uint32_t expiries;
};

/* Registers one network and its policy. Identifiers are unique and non-zero. */
enum zarc_result zarc_nm_register(struct zarc_nm *nm, uint16_t network,
    const struct zarc_nm_policy *policy);
/* Requests wake for one network. A repeated request while already pending or
 * awake is coalesced: *repeat is set and repeated is counted, not re-queued.
 * A reason must occupy one of ZARC_NM_REASONS bits; a second distinct reason
 * arriving before wake is accumulated as a simultaneous reason. */
enum zarc_result zarc_nm_wake(struct zarc_nm *nm, uint16_t network,
    uint8_t reason, uint32_t now_ms, bool *repeat);
/* Wakes only the listed networks; every other network is left untouched.
 * Any unknown or not-permitted network refuses the whole request unchanged. */
enum zarc_result zarc_nm_wake_selective(struct zarc_nm *nm,
    const uint16_t *networks, size_t count, uint8_t reason, uint32_t now_ms,
    size_t *woken);
/* The provider reports the network reached awake. Wake latency is measured
 * against the requested time; a late wake is accepted but reported EXPIRED
 * and counted so a bounded wake event is never silently met. */
enum zarc_result zarc_nm_awake(struct zarc_nm *nm, uint16_t network,
    uint32_t now_ms);
/* Bounds a pending wake request: past the window the network falls back to
 * sleep and the expiry is counted. */
enum zarc_result zarc_nm_supervise(struct zarc_nm *nm, uint16_t network,
    uint32_t now_ms);
enum zarc_result zarc_nm_sleep(struct zarc_nm *nm, uint16_t network,
    uint32_t now_ms);
enum zarc_result zarc_nm_shutdown(struct zarc_nm *nm, uint16_t network);
/* Loss is per network: the lost network is unavailable until restored, and
 * all other networks keep their state, reasons and allocations. */
enum zarc_result zarc_nm_lost(struct zarc_nm *nm, uint16_t network);
enum zarc_result zarc_nm_restore(struct zarc_nm *nm, uint16_t network);
bool zarc_nm_available(const struct zarc_nm *nm, uint16_t network);
enum zarc_result zarc_nm_state_of(const struct zarc_nm *nm, uint16_t network,
    enum zarc_nm_state *state);
#ifdef __cplusplus
}
#endif
#endif
