/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/host_services.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0u) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static bool named(const char *text) { return text != NULL && text[0] != '\0'; }

static bool one_bit(uint32_t value) { return value != 0u && (value & (value - 1u)) == 0u; }

enum zarc_result zarc_quota_configure(struct zarc_quota_broker *broker,
    uint32_t total, uint32_t reserved)
{
    if (broker == NULL) return ZARC_INVALID;
    if (total == 0u || reserved == 0u || reserved >= total) return ZARC_INVALID;
    memset(broker, 0, sizeof(*broker));
    broker->total = total;
    broker->reserved = reserved;
    broker->configured = true;
    return ZARC_OK;
}

static struct zarc_quota_client *find_client(struct zarc_quota_broker *broker,
    uint32_t client)
{
    size_t i;
    for (i = 0; i < broker->client_count && i < ZARC_QUOTA_CLIENTS; i++)
        if (broker->clients[i].client == client) return &broker->clients[i];
    return NULL;
}

enum zarc_result zarc_quota_register(struct zarc_quota_broker *broker,
    uint32_t client, uint32_t quota)
{
    struct zarc_quota_client *slot;
    if (broker == NULL || !broker->configured) return ZARC_INVALID;
    if (client == 0u || quota == 0u) return ZARC_INVALID;
    if (find_client(broker, client) != NULL) return ZARC_CONFLICT;
    if (broker->client_count >= ZARC_QUOTA_CLIENTS) return ZARC_FULL;
    /* Reserved capacity is never handed out as a client quota. */
    if (broker->committed + quota > broker->total - broker->reserved) {
        broker->denials++;
        return ZARC_DENIED;
    }
    slot = &broker->clients[broker->client_count];
    memset(slot, 0, sizeof(*slot));
    slot->client = client;
    slot->quota = quota;
    slot->registered = true;
    broker->client_count++;
    broker->committed += quota;
    return ZARC_OK;
}

enum zarc_result zarc_quota_acquire(struct zarc_quota_broker *broker,
    uint32_t client, uint32_t units)
{
    struct zarc_quota_client *slot;
    if (broker == NULL || !broker->configured) return ZARC_INVALID;
    if (units == 0u) return ZARC_INVALID;
    slot = find_client(broker, client);
    if (slot == NULL) return ZARC_UNAVAILABLE;
    /* Issue #1212: units is chosen by the requesting client, and the guard used
     * to evaluate `in_use + units` before comparing it against the quota. That
     * sum overflows: a client whose account is full asks for exactly
     * 2^32 - in_use units, the sum wraps to zero, the comparison passes, and the
     * admission both grants the block and resets in_use to zero - so the
     * ZARC-HOST-003 per-client ceiling is defeated by its own arithmetic. The
     * request is therefore tested against the remaining headroom, which cannot
     * overflow: in_use never exceeds quota (it starts at zero, only an admitted
     * request advances it and release only lowers it), so the subtraction never
     * underflows, and an account already at or past its ceiling has no headroom
     * left to be smuggled through. An oversized request is refused, never
     * clamped. */
    if (slot->in_use > slot->quota || units > slot->quota - slot->in_use) {
        broker->denials++;
        return ZARC_DENIED;
    }
    slot->in_use += units;
    return ZARC_OK;
}

enum zarc_result zarc_quota_release(struct zarc_quota_broker *broker,
    uint32_t client, uint32_t units)
{
    struct zarc_quota_client *slot;
    if (broker == NULL || !broker->configured) return ZARC_INVALID;
    if (units == 0u) return ZARC_INVALID;
    slot = find_client(broker, client);
    if (slot == NULL) return ZARC_UNAVAILABLE;
    if (units > slot->in_use) return ZARC_CONFLICT;
    slot->in_use -= units;
    return ZARC_OK;
}

enum zarc_result zarc_quota_admit_core(struct zarc_quota_broker *broker,
    uint32_t units)
{
    if (broker == NULL || !broker->configured) return ZARC_INVALID;
    if (units == 0u) return ZARC_INVALID;
    if (units > broker->reserved - broker->reserved_used) {
        broker->reserved_denials++;
        return ZARC_DENIED;
    }
    broker->reserved_used += units;
    return ZARC_OK;
}

enum zarc_result zarc_quota_release_core(struct zarc_quota_broker *broker,
    uint32_t units)
{
    if (broker == NULL || !broker->configured) return ZARC_INVALID;
    if (units == 0u) return ZARC_INVALID;
    if (units > broker->reserved_used) return ZARC_CONFLICT;
    broker->reserved_used -= units;
    return ZARC_OK;
}

enum zarc_result zarc_delegation_grant(struct zarc_delegation_table *table,
    uint32_t principal, uint32_t capability, uint32_t scope, bool reviewed)
{
    struct zarc_delegation *slot;
    size_t i;
    if (table == NULL) return ZARC_INVALID;
    if (principal == 0u || capability == 0u || scope == 0u) return ZARC_INVALID;
    /* An unreviewed delegation is not a delegation. */
    if (!reviewed) {
        table->denials++;
        return ZARC_DENIED;
    }
    /* (principal, capability) is the delegation identity, so a repeat grant of a
     * pair the table already holds is refused as a conflict and the stored entry
     * is never rewritten. Two consequences are deliberate and are pinned by the
     * module test (MD-D1-08):
     *  - a wider scope cannot be smuggled in over an existing grant. Authority
     *    only ever arrives through the reviewed grant that created the entry, so a
     *    caller that misremembers a scope gets a refusal, not a silent escalation.
     *  - the match ignores `active`, so a revoked delegation stays revoked for the
     *    life of the table. Revocation cannot be undone by re-granting the same
     *    capability: reinstating it means provisioning a fresh table, which is the
     *    auditable event. A slot is not freed for reuse by an emergency grant.
     * Anything else (a different capability for the same principal) is an ordinary
     * new entry. */
    for (i = 0; i < table->count && i < ZARC_DELEGATIONS; i++)
        if (table->entries[i].principal == principal &&
            table->entries[i].capability == capability) return ZARC_CONFLICT;
    if (table->count >= ZARC_DELEGATIONS) return ZARC_FULL;
    slot = &table->entries[table->count];
    slot->principal = principal;
    slot->capability = capability;
    slot->scope = scope;
    slot->reviewed = true;
    slot->active = true;
    table->count++;
    return ZARC_OK;
}

enum zarc_result zarc_delegation_check(const struct zarc_delegation_table *table,
    uint32_t authenticated_principal, uint32_t capability, uint32_t required_scope)
{
    size_t i;
    if (table == NULL || authenticated_principal == 0u || capability == 0u ||
        required_scope == 0u) return ZARC_INVALID;
    for (i = 0; i < table->count && i < ZARC_DELEGATIONS; i++) {
        const struct zarc_delegation *entry = &table->entries[i];
        if (!entry->active || !entry->reviewed) continue;
        if (entry->principal != authenticated_principal) continue;
        if (entry->capability != capability) continue;
        if ((entry->scope & required_scope) != required_scope) return ZARC_DENIED;
        return ZARC_OK;
    }
    return ZARC_DENIED;
}

enum zarc_result zarc_delegation_revoke(struct zarc_delegation_table *table,
    uint32_t principal, uint32_t capability)
{
    size_t i;
    if (table == NULL || principal == 0u || capability == 0u) return ZARC_INVALID;
    for (i = 0; i < table->count && i < ZARC_DELEGATIONS; i++) {
        struct zarc_delegation *entry = &table->entries[i];
        if (entry->principal != principal || entry->capability != capability) continue;
        if (!entry->active) return ZARC_CONFLICT;
        entry->active = false;
        return ZARC_OK;
    }
    return ZARC_UNAVAILABLE;
}

enum zarc_result zarc_telemetry_configure(struct zarc_telemetry_channel *channel,
    const struct zarc_telemetry_policy *policy)
{
    if (channel == NULL || policy == NULL) return ZARC_INVALID;
    if (policy->controller == 0u) return ZARC_INVALID;
    if (!named(policy->controller_identity) ||
        strlen(policy->controller_identity) >= ZARC_TELEMETRY_NAME_MAX) return ZARC_INVALID;
    if (!named(policy->data_policy) ||
        strlen(policy->data_policy) >= ZARC_TELEMETRY_NAME_MAX) return ZARC_INVALID;
    if (policy->approved_mask == 0u || policy->max_buffer == 0u ||
        policy->freshness_ms == 0u) return ZARC_INVALID;
    memset(channel, 0, sizeof(*channel));
    channel->policy = *policy;
    channel->configured = true;
    return ZARC_OK;
}

enum zarc_result zarc_telemetry_offer(struct zarc_telemetry_channel *channel,
    const struct zarc_telemetry_record *record, uint32_t now_ms)
{
    if (channel == NULL || record == NULL) return ZARC_INVALID;
    if (!channel->configured) return ZARC_INVALID;
    if (record->controller == 0u || !one_bit(record->data_class)) return ZARC_INVALID;
    /* Only the exporting controller's own identity may be presented. */
    if (record->controller != channel->policy.controller) {
        channel->refusals++;
        return ZARC_DENIED;
    }
    /* Anything outside the approved data policy is refused, not minimised. */
    if ((channel->policy.approved_mask & record->data_class) == 0u) {
        channel->refusals++;
        return ZARC_DENIED;
    }
    if (now_ms - record->generated_ms > channel->policy.freshness_ms) return ZARC_EXPIRED;
    if (channel->queued >= channel->policy.max_buffer) {
        channel->dropped++;
        return ZARC_FULL;
    }
    channel->queued++;
    channel->last_sequence = record->sequence;
    return ZARC_OK;
}

enum zarc_result zarc_telemetry_drain(struct zarc_telemetry_channel *channel,
    uint32_t count)
{
    if (channel == NULL || !channel->configured) return ZARC_INVALID;
    if (count == 0u) return ZARC_INVALID;
    if (count > channel->queued) return ZARC_CONFLICT;
    channel->queued -= count;
    return ZARC_OK;
}

enum zarc_result zarc_telemetry_installed(const struct zarc_telemetry_record *record,
    char *out, size_t capacity)
{
    if (record == NULL || out == NULL || capacity == 0u) return ZARC_INVALID;
    if (!record->installed_known) {
        out[0] = '\0';
        return ZARC_UNAVAILABLE;
    }
    if (!named(record->installed_identity)) {
        out[0] = '\0';
        return ZARC_UNAVAILABLE;
    }
    copy_text(out, capacity, record->installed_identity);
    return ZARC_OK;
}

enum zarc_result zarc_telemetry_reconcile(struct zarc_telemetry_channel *channel,
    const struct zarc_telemetry_record *record)
{
    if (channel == NULL || record == NULL) return ZARC_INVALID;
    if (!channel->configured) return ZARC_INVALID;
    if (record->controller != channel->policy.controller) {
        channel->refusals++;
        return ZARC_DENIED;
    }
    /* A delayed report cannot overwrite a newer observed sequence. */
    if (record->sequence <= channel->last_sequence) {
        channel->refusals++;
        return ZARC_CONFLICT;
    }
    channel->last_sequence = record->sequence;
    return ZARC_OK;
}

static struct zarc_rollout_cohort *find_cohort(struct zarc_rollout *rollout,
    uint32_t id)
{
    size_t i;
    for (i = 0; i < rollout->cohort_count && i < ZARC_ROLLOUT_COHORTS; i++)
        if (rollout->cohorts[i].id == id) return &rollout->cohorts[i];
    return NULL;
}

enum zarc_result zarc_rollout_configure(struct zarc_rollout *rollout,
    const struct zarc_rollout_policy *policy)
{
    if (rollout == NULL || policy == NULL) return ZARC_INVALID;
    if (policy->max_unavailable > ZARC_ROLLOUT_COHORTS) return ZARC_INVALID;
    memset(rollout, 0, sizeof(*rollout));
    rollout->policy = *policy;
    return ZARC_OK;
}

enum zarc_result zarc_rollout_cohort_add(struct zarc_rollout *rollout, uint32_t id)
{
    struct zarc_rollout_cohort *slot;
    if (rollout == NULL) return ZARC_INVALID;
    if (id == 0u) return ZARC_INVALID;
    if (find_cohort(rollout, id) != NULL) return ZARC_CONFLICT;
    if (rollout->cohort_count >= ZARC_ROLLOUT_COHORTS) return ZARC_FULL;
    slot = &rollout->cohorts[rollout->cohort_count];
    memset(slot, 0, sizeof(*slot));
    slot->id = id;
    slot->state = ZARC_ROLLOUT_PLANNED;
    slot->registered = true;
    rollout->cohort_count++;
    return ZARC_OK;
}

static bool transition_allowed(enum zarc_rollout_state from,
    enum zarc_rollout_state to)
{
    switch (from) {
    case ZARC_ROLLOUT_PLANNED:
        return to == ZARC_ROLLOUT_STAGED || to == ZARC_ROLLOUT_FAILED;
    case ZARC_ROLLOUT_STAGED:
        return to == ZARC_ROLLOUT_INSTALLED || to == ZARC_ROLLOUT_UNAVAILABLE ||
            to == ZARC_ROLLOUT_FAILED;
    case ZARC_ROLLOUT_INSTALLED:
        return to == ZARC_ROLLOUT_UNAVAILABLE || to == ZARC_ROLLOUT_FAILED;
    case ZARC_ROLLOUT_UNAVAILABLE:
        return to == ZARC_ROLLOUT_INSTALLED || to == ZARC_ROLLOUT_FAILED;
    case ZARC_ROLLOUT_FAILED:
        return to == ZARC_ROLLOUT_RECOVERED;
    case ZARC_ROLLOUT_RECOVERED:
        return to == ZARC_ROLLOUT_INSTALLED;
    }
    return false;
}

enum zarc_result zarc_rollout_report(struct zarc_rollout *rollout, uint32_t id,
    enum zarc_rollout_state state)
{
    struct zarc_rollout_cohort *cohort;
    if (rollout == NULL) return ZARC_INVALID;
    if ((unsigned)state >= ZARC_ROLLOUT_STATES) return ZARC_INVALID;
    cohort = find_cohort(rollout, id);
    if (cohort == NULL) {
        rollout->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* Once the stop criterion is met the coordinator must resume explicitly. */
    if (rollout->paused) {
        rollout->refusals++;
        return ZARC_DENIED;
    }
    if (!transition_allowed(cohort->state, state)) {
        rollout->refusals++;
        return ZARC_CONFLICT;
    }
    cohort->state = state;
    rollout->transitions++;
    /* A failure that the policy pauses on takes effect with the report, so the
     * coordinator sees the stop before the next activation is attempted. */
    if (state == ZARC_ROLLOUT_FAILED && rollout->policy.pause_on_failure)
        rollout->paused = true;
    return ZARC_OK;
}

enum zarc_result zarc_rollout_counts(const struct zarc_rollout *rollout,
    uint32_t counts[ZARC_ROLLOUT_STATES])
{
    size_t i;
    if (rollout == NULL || counts == NULL) return ZARC_INVALID;
    memset(counts, 0, sizeof(uint32_t) * ZARC_ROLLOUT_STATES);
    for (i = 0; i < rollout->cohort_count && i < ZARC_ROLLOUT_COHORTS; i++) {
        unsigned state = (unsigned)rollout->cohorts[i].state;
        if (!rollout->cohorts[i].registered || state >= ZARC_ROLLOUT_STATES) continue;
        counts[state]++;
    }
    return ZARC_OK;
}

enum zarc_result zarc_rollout_decision(struct zarc_rollout *rollout,
    enum zarc_rollout_decision *decision)
{
    uint32_t counts[ZARC_ROLLOUT_STATES];
    if (rollout == NULL || decision == NULL) return ZARC_INVALID;
    if (rollout->cohort_count == 0u) return ZARC_UNAVAILABLE;
    if (rollout->paused) { *decision = ZARC_ROLLOUT_PAUSE; return ZARC_OK; }
    if (zarc_rollout_counts(rollout, counts) != ZARC_OK) return ZARC_INVALID;
    if (counts[ZARC_ROLLOUT_UNAVAILABLE] > rollout->policy.max_unavailable) {
        rollout->paused = true;
        *decision = ZARC_ROLLOUT_PAUSE;
        return ZARC_OK;
    }
    if (counts[ZARC_ROLLOUT_FAILED] > 0u) {
        *decision = ZARC_ROLLOUT_RECOVER;
        return ZARC_OK;
    }
    *decision = ZARC_ROLLOUT_CONTINUE;
    return ZARC_OK;
}

enum zarc_result zarc_rollout_resume(struct zarc_rollout *rollout)
{
    if (rollout == NULL) return ZARC_INVALID;
    if (!rollout->paused) return ZARC_CONFLICT;
    rollout->paused = false;
    return ZARC_OK;
}
