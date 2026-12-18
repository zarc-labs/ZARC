/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/host_services.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void test_quota_and_reserved_capacity(void)
{
    struct zarc_quota_broker broker;
    memset(&broker, 0, sizeof(broker));

    CHECK(zarc_quota_configure(&broker, 0u, 1u) == ZARC_INVALID);
    CHECK(zarc_quota_configure(&broker, 10u, 0u) == ZARC_INVALID);
    CHECK(zarc_quota_configure(&broker, 10u, 10u) == ZARC_INVALID);
    CHECK(zarc_quota_configure(&broker, 10u, 4u) == ZARC_OK);
    CHECK(broker.reserved == 4u);

    CHECK(zarc_quota_register(&broker, 0u, 1u) == ZARC_INVALID);
    CHECK(zarc_quota_register(&broker, 1u, 0u) == ZARC_INVALID);
    CHECK(zarc_quota_register(&broker, 1u, 3u) == ZARC_OK);
    CHECK(zarc_quota_register(&broker, 1u, 3u) == ZARC_CONFLICT);
    /* 3 + 4 exceeds the 6 units that are not reserved. */
    CHECK(zarc_quota_register(&broker, 2u, 4u) == ZARC_DENIED);
    CHECK(zarc_quota_register(&broker, 2u, 3u) == ZARC_OK);
    CHECK(broker.committed == 6u);
    CHECK(zarc_quota_register(&broker, 3u, 1u) == ZARC_DENIED);

    CHECK(zarc_quota_acquire(&broker, 1u, 3u) == ZARC_OK);
    CHECK(zarc_quota_acquire(&broker, 1u, 1u) == ZARC_DENIED);
    CHECK(zarc_quota_acquire(&broker, 9u, 1u) == ZARC_UNAVAILABLE);
    CHECK(zarc_quota_release(&broker, 1u, 4u) == ZARC_CONFLICT);
    CHECK(zarc_quota_release(&broker, 1u, 3u) == ZARC_OK);

    /* Benign client load never reaches the reserved capacity. */
    CHECK(zarc_quota_admit_core(&broker, 4u) == ZARC_OK);
    CHECK(zarc_quota_admit_core(&broker, 1u) == ZARC_DENIED);
    CHECK(broker.reserved_denials == 1u);
    CHECK(zarc_quota_release_core(&broker, 4u) == ZARC_OK);
    CHECK(zarc_quota_release_core(&broker, 5u) == ZARC_CONFLICT);
    CHECK(broker.denials == 3u);
}

/* Issue #1212: the per-client quota is the ZARC-HOST-003 ceiling, so the guard
 * that enforces it must not be evaluated in a type that can wrap around it. */
static void test_quota_acquire_overflow(void)
{
    struct zarc_quota_broker broker;
    memset(&broker, 0, sizeof(broker));

    CHECK(zarc_quota_configure(&broker, 1000u, 100u) == ZARC_OK);
    CHECK(zarc_quota_register(&broker, 7u, 50u) == ZARC_OK);
    CHECK(zarc_quota_acquire(&broker, 7u, 50u) == ZARC_OK);
    CHECK(broker.clients[0].in_use == 50u);

    /* The full account asks for exactly 2^32 - in_use. Pre-fix the guard summed
     * 50 + 0xFFFFFFCE == 2^32, wrapped the sum to 0, saw 0 <= 50, admitted the
     * block and reset in_use to 0 - a second 50-unit block against a 50-unit
     * quota. The bound is taken on the headroom instead, so it is refused. */
    CHECK(zarc_quota_acquire(&broker, 7u, 0xFFFFFFCEu) == ZARC_DENIED);
    CHECK(broker.clients[0].in_use == 50u);
    /* The largest possible request wraps to in_use - 1, i.e. inside the quota. */
    CHECK(zarc_quota_acquire(&broker, 7u, UINT32_MAX) == ZARC_DENIED);
    CHECK(broker.clients[0].in_use == 50u);
    CHECK(broker.denials == 2u);

    /* A partially-filled account is no launch pad: the wrapped request is the
     * largest one the account can address, not an exemption. */
    CHECK(zarc_quota_release(&broker, 7u, 25u) == ZARC_OK);
    CHECK(broker.clients[0].in_use == 25u);
    CHECK(zarc_quota_acquire(&broker, 7u, 0xFFFFFFE7u) == ZARC_DENIED);
    CHECK(broker.clients[0].in_use == 25u);

    /* The ordinary boundary is unchanged by the bound: the exact remaining
     * headroom is granted, one unit more is not. */
    CHECK(zarc_quota_acquire(&broker, 7u, 25u) == ZARC_OK);
    CHECK(broker.clients[0].in_use == 50u);
    CHECK(zarc_quota_acquire(&broker, 7u, 26u) == ZARC_DENIED);
    CHECK(zarc_quota_acquire(&broker, 7u, 1u) == ZARC_DENIED);
    CHECK(broker.denials == 5u);
}

static void test_delegation(void)
{
    struct zarc_delegation_table table;
    memset(&table, 0, sizeof(table));

    CHECK(zarc_delegation_grant(&table, 0u, 0x10u, 0x1u, true) == ZARC_INVALID);
    CHECK(zarc_delegation_grant(&table, 7u, 0x10u, 0x1u, false) == ZARC_DENIED);
    CHECK(table.denials == 1u);
    CHECK(zarc_delegation_grant(&table, 7u, 0x10u, 0x1u, true) == ZARC_OK);
    CHECK(zarc_delegation_grant(&table, 7u, 0x10u, 0x3u, true) == ZARC_CONFLICT);
    CHECK(zarc_delegation_grant(&table, 8u, 0x20u, 0x3u, true) == ZARC_OK);

    CHECK(zarc_delegation_check(&table, 7u, 0x10u, 0x1u) == ZARC_OK);
    /* The claim is checked against the authenticated principal only. */
    CHECK(zarc_delegation_check(&table, 8u, 0x10u, 0x1u) == ZARC_DENIED);
    CHECK(zarc_delegation_check(&table, 7u, 0x10u, 0x3u) == ZARC_DENIED);
    CHECK(zarc_delegation_check(&table, 7u, 0x30u, 0x1u) == ZARC_DENIED);
    CHECK(zarc_delegation_check(&table, 7u, 0x10u, 0u) == ZARC_INVALID);
    CHECK(zarc_delegation_check(&table, 8u, 0x20u, 0x3u) == ZARC_OK);

    CHECK(zarc_delegation_revoke(&table, 7u, 0x10u) == ZARC_OK);
    CHECK(zarc_delegation_check(&table, 7u, 0x10u, 0x1u) == ZARC_DENIED);
    CHECK(zarc_delegation_revoke(&table, 7u, 0x10u) == ZARC_CONFLICT);
    CHECK(zarc_delegation_revoke(&table, 9u, 0x10u) == ZARC_UNAVAILABLE);
}

/* MD-D1-08: the (principal, capability) conflict is the authority-integrity
 * guard, not an inconvenience. The refused re-grant must leave the stored scope
 * untouched, must consume no capacity, and a revoked pair must not be revivable
 * in the same table. Pinned so any future relaxation is a deliberate change. */
static void test_delegation_regrant_is_terminal(void)
{
    struct zarc_delegation_table table;
    memset(&table, 0, sizeof(table));

    CHECK(zarc_delegation_grant(&table, 7u, 0x10u, 0x1u, true) == ZARC_OK);
    CHECK(table.count == 1u);
    CHECK(table.entries[0].scope == 0x1u);

    /* A wider scope over the same pair is refused and cannot overwrite. */
    CHECK(zarc_delegation_grant(&table, 7u, 0x10u, 0x7u, true) == ZARC_CONFLICT);
    CHECK(table.count == 1u);
    CHECK(table.entries[0].scope == 0x1u);
    CHECK(table.entries[0].reviewed);
    CHECK(table.entries[0].active);
    /* The refused escalation grants nothing: the wider scope stays denied and
     * the originally granted scope still holds. */
    CHECK(zarc_delegation_check(&table, 7u, 0x10u, 0x7u) == ZARC_DENIED);
    CHECK(zarc_delegation_check(&table, 7u, 0x10u, 0x1u) == ZARC_OK);
    /* A refusal is not a denial; only an unreviewed grant counts as one. */
    CHECK(table.denials == 0u);

    /* Revocation is terminal for the pair in this table: the conflict match
     * ignores `active`, so the entry survives as a marker and re-granting the
     * same capability, even with a narrower scope, stays refused. */
    CHECK(zarc_delegation_revoke(&table, 7u, 0x10u) == ZARC_OK);
    CHECK(table.entries[0].active == false);
    CHECK(table.count == 1u);
    CHECK(zarc_delegation_grant(&table, 7u, 0x10u, 0x1u, true) == ZARC_CONFLICT);
    CHECK(table.count == 1u);
    CHECK(table.entries[0].active == false);
    CHECK(zarc_delegation_check(&table, 7u, 0x10u, 0x1u) == ZARC_DENIED);

    /* A different capability for the same principal is an ordinary new grant, and
     * a revoked capability may still be granted to a different principal. */
    CHECK(zarc_delegation_grant(&table, 7u, 0x11u, 0x2u, true) == ZARC_OK);
    CHECK(zarc_delegation_check(&table, 7u, 0x11u, 0x2u) == ZARC_OK);
    CHECK(zarc_delegation_grant(&table, 8u, 0x10u, 0x3u, true) == ZARC_OK);
    CHECK(zarc_delegation_check(&table, 8u, 0x10u, 0x3u) == ZARC_OK);
    CHECK(table.count == 3u);

    /* Capacity accounting: a full table refuses on capacity rather than on the
     * conflict rule, and no refusal consumes a slot. */
    while (table.count < ZARC_DELEGATIONS)
        CHECK(zarc_delegation_grant(&table, 20u + table.count, 0x40u + table.count,
                                    0x1u, true) == ZARC_OK);
    CHECK(table.count == ZARC_DELEGATIONS);
    CHECK(zarc_delegation_grant(&table, 99u, 0x80u, 0x1u, true) == ZARC_FULL);
    CHECK(table.count == ZARC_DELEGATIONS);
    CHECK(zarc_delegation_grant(&table, 7u, 0x10u, 0x1u, true) == ZARC_CONFLICT);
    CHECK(table.count == ZARC_DELEGATIONS);
    CHECK(table.denials == 0u);
    /* Unreviewed attempts are refused before the conflict and capacity rules, so
     * an unreviewed escalation cannot even consume a search of the table. */
    CHECK(zarc_delegation_grant(&table, 7u, 0x10u, 0x7u, false) == ZARC_DENIED);
    CHECK(table.denials == 1u);
    CHECK(table.count == ZARC_DELEGATIONS);
    CHECK(zarc_delegation_check(&table, 7u, 0x10u, 0x7u) == ZARC_DENIED);
}

static struct zarc_telemetry_policy telemetry_policy(void)
{
    struct zarc_telemetry_policy policy;
    memset(&policy, 0, sizeof(policy));
    policy.controller = 7u;
    strcpy(policy.controller_identity, "ecu-ctrl");
    strcpy(policy.data_policy, "ADOPT-029");
    policy.approved_mask = 0x3u;
    policy.max_buffer = 2u;
    policy.freshness_ms = 100u;
    return policy;
}

static struct zarc_telemetry_record telemetry_record(void)
{
    struct zarc_telemetry_record record;
    memset(&record, 0, sizeof(record));
    record.controller = 7u;
    record.data_class = 0x1u;
    record.sequence = 1u;
    record.generated_ms = 1000u;
    return record;
}

static void test_telemetry_export(void)
{
    struct zarc_telemetry_channel channel;
    struct zarc_telemetry_policy policy = telemetry_policy();
    struct zarc_telemetry_record record = telemetry_record();
    char installed[ZARC_TELEMETRY_NAME_MAX];
    memset(&channel, 0, sizeof(channel));

    policy.controller = 0u;
    CHECK(zarc_telemetry_configure(&channel, &policy) == ZARC_INVALID);
    policy = telemetry_policy();
    policy.controller_identity[0] = '\0';
    CHECK(zarc_telemetry_configure(&channel, &policy) == ZARC_INVALID);
    policy = telemetry_policy();
    policy.data_policy[0] = '\0';
    CHECK(zarc_telemetry_configure(&channel, &policy) == ZARC_INVALID);
    policy = telemetry_policy();
    policy.approved_mask = 0u;
    CHECK(zarc_telemetry_configure(&channel, &policy) == ZARC_INVALID);
    policy = telemetry_policy();
    policy.max_buffer = 0u;
    CHECK(zarc_telemetry_configure(&channel, &policy) == ZARC_INVALID);
    policy = telemetry_policy();
    policy.freshness_ms = 0u;
    CHECK(zarc_telemetry_configure(&channel, &policy) == ZARC_INVALID);
    CHECK(zarc_telemetry_configure(&channel, &policy) == ZARC_INVALID);
    policy = telemetry_policy();
    CHECK(zarc_telemetry_configure(&channel, &policy) == ZARC_OK);

    record.controller = 8u;
    CHECK(zarc_telemetry_offer(&channel, &record, 1000u) == ZARC_DENIED);
    record = telemetry_record();
    record.data_class = 0x4u;
    CHECK(zarc_telemetry_offer(&channel, &record, 1000u) == ZARC_DENIED);
    CHECK(channel.refusals == 2u);
    record = telemetry_record();
    record.data_class = 0x3u;
    CHECK(zarc_telemetry_offer(&channel, &record, 1000u) == ZARC_INVALID);
    record = telemetry_record();
    CHECK(zarc_telemetry_offer(&channel, &record, 1200u) == ZARC_EXPIRED);

    record = telemetry_record();
    CHECK(zarc_telemetry_offer(&channel, &record, 1050u) == ZARC_OK);
    record.sequence = 2u;
    CHECK(zarc_telemetry_offer(&channel, &record, 1050u) == ZARC_OK);
    record.sequence = 3u;
    CHECK(zarc_telemetry_offer(&channel, &record, 1050u) == ZARC_FULL);
    CHECK(channel.dropped == 1u);
    CHECK(zarc_telemetry_drain(&channel, 5u) == ZARC_CONFLICT);
    CHECK(zarc_telemetry_drain(&channel, 2u) == ZARC_OK);
    CHECK(channel.queued == 0u);

    /* No installed identity is invented when none is known. */
    record = telemetry_record();
    CHECK(zarc_telemetry_installed(&record, installed, sizeof(installed))
        == ZARC_UNAVAILABLE);
    CHECK(installed[0] == '\0');
    record.installed_known = true;
    strcpy(record.installed_identity, "sw-1.2.3");
    CHECK(zarc_telemetry_installed(&record, installed, sizeof(installed)) == ZARC_OK);
    CHECK(strcmp(installed, "sw-1.2.3") == 0);

    /* Delayed reports do not rewrite the observed sequence. */
    record = telemetry_record();
    record.sequence = 5u;
    CHECK(zarc_telemetry_reconcile(&channel, &record) == ZARC_OK);
    CHECK(zarc_telemetry_reconcile(&channel, &record) == ZARC_CONFLICT);
    record.sequence = 4u;
    CHECK(zarc_telemetry_reconcile(&channel, &record) == ZARC_CONFLICT);
    record.sequence = 9u;
    record.controller = 8u;
    CHECK(zarc_telemetry_reconcile(&channel, &record) == ZARC_DENIED);
}

static void test_rollout_progress(void)
{
    struct zarc_rollout rollout;
    struct zarc_rollout_policy policy;
    enum zarc_rollout_decision decision = ZARC_ROLLOUT_CONTINUE;
    uint32_t counts[ZARC_ROLLOUT_STATES];
    memset(&rollout, 0, sizeof(rollout));
    memset(&policy, 0, sizeof(policy));
    policy.max_unavailable = 0u;
    policy.pause_on_failure = true;

    CHECK(zarc_rollout_configure(&rollout, &policy) == ZARC_OK);
    CHECK(zarc_rollout_cohort_add(&rollout, 0u) == ZARC_INVALID);
    CHECK(zarc_rollout_cohort_add(&rollout, 1u) == ZARC_OK);
    CHECK(zarc_rollout_cohort_add(&rollout, 1u) == ZARC_CONFLICT);
    CHECK(zarc_rollout_cohort_add(&rollout, 2u) == ZARC_OK);
    CHECK(zarc_rollout_cohort_add(&rollout, 3u) == ZARC_OK);

    CHECK(zarc_rollout_decision(&rollout, &decision) == ZARC_OK);
    CHECK(decision == ZARC_ROLLOUT_CONTINUE);
    CHECK(zarc_rollout_report(&rollout, 1u, ZARC_ROLLOUT_STAGED) == ZARC_OK);
    CHECK(zarc_rollout_report(&rollout, 1u, ZARC_ROLLOUT_INSTALLED) == ZARC_OK);
    /* Installed cannot silently regress to staged. */
    CHECK(zarc_rollout_report(&rollout, 1u, ZARC_ROLLOUT_STAGED) == ZARC_CONFLICT);
    CHECK(zarc_rollout_report(&rollout, 42u, ZARC_ROLLOUT_STAGED) == ZARC_UNAVAILABLE);
    /* Planned cannot jump straight to installed. */
    CHECK(zarc_rollout_report(&rollout, 2u, ZARC_ROLLOUT_INSTALLED) == ZARC_CONFLICT);
    CHECK(zarc_rollout_report(&rollout, 2u, ZARC_ROLLOUT_STAGED) == ZARC_OK);
    CHECK(zarc_rollout_report(&rollout, 2u, ZARC_ROLLOUT_UNAVAILABLE) == ZARC_OK);

    /* The allocated stop criterion pauses further activation. */
    CHECK(zarc_rollout_decision(&rollout, &decision) == ZARC_OK);
    CHECK(decision == ZARC_ROLLOUT_PAUSE);
    CHECK(rollout.paused);
    CHECK(zarc_rollout_report(&rollout, 3u, ZARC_ROLLOUT_STAGED) == ZARC_DENIED);

    CHECK(zarc_rollout_counts(&rollout, counts) == ZARC_OK);
    CHECK(counts[ZARC_ROLLOUT_INSTALLED] == 1u);
    CHECK(counts[ZARC_ROLLOUT_UNAVAILABLE] == 1u);
    CHECK(counts[ZARC_ROLLOUT_PLANNED] == 1u);

    CHECK(zarc_rollout_resume(&rollout) == ZARC_OK);
    CHECK(zarc_rollout_resume(&rollout) == ZARC_CONFLICT);
    CHECK(zarc_rollout_report(&rollout, 3u, ZARC_ROLLOUT_STAGED) == ZARC_OK);
    /* The unavailable cohort is resolved before the next decision. */
    CHECK(zarc_rollout_report(&rollout, 2u, ZARC_ROLLOUT_INSTALLED) == ZARC_OK);

    /* A failure pauses immediately and is recoverable through the same report. */
    CHECK(zarc_rollout_report(&rollout, 1u, ZARC_ROLLOUT_FAILED) == ZARC_OK);
    CHECK(rollout.paused);
    CHECK(zarc_rollout_decision(&rollout, &decision) == ZARC_OK);
    CHECK(decision == ZARC_ROLLOUT_PAUSE);
    CHECK(zarc_rollout_resume(&rollout) == ZARC_OK);
    CHECK(zarc_rollout_decision(&rollout, &decision) == ZARC_OK);
    CHECK(decision == ZARC_ROLLOUT_RECOVER);
    CHECK(zarc_rollout_report(&rollout, 1u, ZARC_ROLLOUT_RECOVERED) == ZARC_OK);
    CHECK(zarc_rollout_decision(&rollout, &decision) == ZARC_OK);
    CHECK(decision == ZARC_ROLLOUT_CONTINUE);
}

static void test_rollout_without_pause_on_failure(void)
{
    struct zarc_rollout rollout;
    struct zarc_rollout_policy policy;
    enum zarc_rollout_decision decision = ZARC_ROLLOUT_CONTINUE;
    memset(&rollout, 0, sizeof(rollout));
    memset(&policy, 0, sizeof(policy));
    policy.max_unavailable = 2u;
    policy.pause_on_failure = false;

    CHECK(zarc_rollout_configure(&rollout, &policy) == ZARC_OK);
    CHECK(zarc_rollout_cohort_add(&rollout, 1u) == ZARC_OK);
    CHECK(zarc_rollout_report(&rollout, 1u, ZARC_ROLLOUT_FAILED) == ZARC_OK);
    CHECK(!rollout.paused);
    CHECK(zarc_rollout_decision(&rollout, &decision) == ZARC_OK);
    CHECK(decision == ZARC_ROLLOUT_RECOVER);
}

int main(void)
{
    test_quota_and_reserved_capacity();
    test_quota_acquire_overflow();
    test_delegation();
    test_delegation_regrant_is_terminal();
    test_telemetry_export();
    test_rollout_progress();
    test_rollout_without_pause_on_failure();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-HOST-SERVICES PASS\n");
    return 0;
}
