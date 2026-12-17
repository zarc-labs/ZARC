/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_HOST_SERVICES_H
#define ZARC_HOST_SERVICES_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate host service-boundary contract (ZARC-HOST-003/010/014/015).
 *
 * Quotas protect capacity that is reserved for core admission, delegation maps
 * an already-authenticated principal to a scoped capability, telemetry export
 * refuses anything outside the approved data policy, and rollout reporting
 * publishes the actual cohort state so a stop criterion cannot be bypassed.
 * No heap, no clock, no I/O, no fleet cloud. */

#define ZARC_QUOTA_CLIENTS 6u
#define ZARC_DELEGATIONS 8u
#define ZARC_TELEMETRY_NAME_MAX 24u
#define ZARC_ROLLOUT_COHORTS 8u

/* ZARC-HOST-003: the broker enforces per-client quotas and never lets agreed
 * benign client load consume the capacity reserved for core admission. */
struct zarc_quota_client {
    uint32_t client;
    uint32_t quota;
    uint32_t in_use;
    bool registered;
};

struct zarc_quota_broker {
    struct zarc_quota_client clients[ZARC_QUOTA_CLIENTS];
    uint8_t client_count;
    uint32_t total;
    uint32_t reserved;
    uint32_t reserved_used;
    uint32_t committed;
    uint32_t denials;
    uint32_t reserved_denials;
    bool configured;
};

enum zarc_result zarc_quota_configure(struct zarc_quota_broker *broker,
    uint32_t total, uint32_t reserved);
/* A registration that would over-commit the unreserved capacity is refused. */
enum zarc_result zarc_quota_register(struct zarc_quota_broker *broker,
    uint32_t client, uint32_t quota);
enum zarc_result zarc_quota_acquire(struct zarc_quota_broker *broker,
    uint32_t client, uint32_t units);
enum zarc_result zarc_quota_release(struct zarc_quota_broker *broker,
    uint32_t client, uint32_t units);
/* Core admission draws on reserved capacity only; client load cannot take it. */
enum zarc_result zarc_quota_admit_core(struct zarc_quota_broker *broker,
    uint32_t units);
enum zarc_result zarc_quota_release_core(struct zarc_quota_broker *broker,
    uint32_t units);

/* ZARC-HOST-010: reviewed identity delegation from an authenticated principal
 * to scoped service authority, verified against the authenticated principal.
 * A grant is one-shot per (principal, capability) pair: a repeat of a pair the
 * table already holds is refused with ZARC_CONFLICT and never rewrites the
 * stored scope, and a revoked pair cannot be re-granted into the same table. */
struct zarc_delegation {
    uint32_t principal;
    uint32_t capability;
    uint32_t scope;
    bool reviewed;
    bool active;
};

struct zarc_delegation_table {
    struct zarc_delegation entries[ZARC_DELEGATIONS];
    uint8_t count;
    uint32_t denials;
};

enum zarc_result zarc_delegation_grant(struct zarc_delegation_table *table,
    uint32_t principal, uint32_t capability, uint32_t scope, bool reviewed);
/* The principal argument is the authenticated identity, never a claimant. */
enum zarc_result zarc_delegation_check(const struct zarc_delegation_table *table,
    uint32_t authenticated_principal, uint32_t capability, uint32_t required_scope);
/* Revokes an active delegation. The entry is retained as a conflict marker, so
 * the same (principal, capability) pair cannot be granted again in this table;
 * reinstating authority means provisioning a fresh table. */
enum zarc_result zarc_delegation_revoke(struct zarc_delegation_table *table,
    uint32_t principal, uint32_t capability);

/* ZARC-HOST-014: bounded telemetry export limited to approved data, carrying
 * controller identity, provenance, freshness and the actual installed identity
 * where one is known. Out-of-scope export and buffer pressure are refused. */
struct zarc_telemetry_policy {
    uint32_t controller;
    char controller_identity[ZARC_TELEMETRY_NAME_MAX];
    char data_policy[ZARC_TELEMETRY_NAME_MAX];
    uint32_t approved_mask;
    uint32_t max_buffer;
    uint32_t freshness_ms;
};

struct zarc_telemetry_record {
    uint32_t controller;
    uint32_t data_class;
    uint32_t sequence;
    uint32_t generated_ms;
    bool installed_known;
    char installed_identity[ZARC_TELEMETRY_NAME_MAX];
};

struct zarc_telemetry_channel {
    struct zarc_telemetry_policy policy;
    uint32_t queued;
    uint32_t dropped;
    uint32_t refusals;
    uint32_t last_sequence;
    bool configured;
};

enum zarc_result zarc_telemetry_configure(struct zarc_telemetry_channel *channel,
    const struct zarc_telemetry_policy *policy);
enum zarc_result zarc_telemetry_offer(struct zarc_telemetry_channel *channel,
    const struct zarc_telemetry_record *record, uint32_t now_ms);
enum zarc_result zarc_telemetry_drain(struct zarc_telemetry_channel *channel,
    uint32_t count);
/* Never invents an installed identity: unknown is reported as unavailable. */
enum zarc_result zarc_telemetry_installed(const struct zarc_telemetry_record *record,
    char *out, size_t capacity);
/* A delayed report that arrives out of order is not folded into current state. */
enum zarc_result zarc_telemetry_reconcile(struct zarc_telemetry_channel *channel,
    const struct zarc_telemetry_record *record);

/* ZARC-HOST-015: deployment progress reporting with a policy-defined stop
 * criterion and coordinator-visible pause and recovery decisions. */
enum zarc_rollout_state {
    ZARC_ROLLOUT_PLANNED = 0,
    ZARC_ROLLOUT_STAGED = 1,
    ZARC_ROLLOUT_INSTALLED = 2,
    ZARC_ROLLOUT_UNAVAILABLE = 3,
    ZARC_ROLLOUT_FAILED = 4,
    ZARC_ROLLOUT_RECOVERED = 5
};

#define ZARC_ROLLOUT_STATES 6u

enum zarc_rollout_decision {
    ZARC_ROLLOUT_CONTINUE = 0,
    ZARC_ROLLOUT_PAUSE = 1,
    ZARC_ROLLOUT_RECOVER = 2
};

struct zarc_rollout_cohort {
    uint32_t id;
    enum zarc_rollout_state state;
    bool registered;
};

struct zarc_rollout_policy {
    uint32_t max_unavailable;
    bool pause_on_failure;
};

struct zarc_rollout {
    struct zarc_rollout_cohort cohorts[ZARC_ROLLOUT_COHORTS];
    uint8_t cohort_count;
    struct zarc_rollout_policy policy;
    uint32_t transitions;
    uint32_t refusals;
    bool paused;
};

enum zarc_result zarc_rollout_configure(struct zarc_rollout *rollout,
    const struct zarc_rollout_policy *policy);
enum zarc_result zarc_rollout_cohort_add(struct zarc_rollout *rollout, uint32_t id);
/* A paused rollout refuses further activation until the coordinator resumes. */
enum zarc_result zarc_rollout_report(struct zarc_rollout *rollout, uint32_t id,
    enum zarc_rollout_state state);
enum zarc_result zarc_rollout_decision(struct zarc_rollout *rollout,
    enum zarc_rollout_decision *decision);
enum zarc_result zarc_rollout_resume(struct zarc_rollout *rollout);
/* Actual cohort state counts, in zarc_rollout_state order. */
enum zarc_result zarc_rollout_counts(const struct zarc_rollout *rollout,
    uint32_t counts[ZARC_ROLLOUT_STATES]);
#ifdef __cplusplus
}
#endif
#endif
