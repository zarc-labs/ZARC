/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/safety_monitor.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_safety_config base_config(void)
{
    struct zarc_safety_config config;
    memset(&config, 0, sizeof(config));
    config.silicon_allocated = (1u << ZARC_SILICON_ECC) | (1u << ZARC_SILICON_FAULT_COLLECTION);
    config.monitors_allocated = (1u << ZARC_MONITOR_PMIC) | (1u << ZARC_MONITOR_THERMAL);
    config.axes_allocated = (1u << ZARC_AXIS_TIMING) | (1u << ZARC_AXIS_MEMORY) |
        (1u << ZARC_AXIS_DMA) | (1u << ZARC_AXIS_POWER_RESET);
    config.escalations = (1u << ZARC_SAFETY_DEGRADE) | (1u << ZARC_SAFETY_RESET);
    config.reaction_budget_us = 2000u;
    config.reset_allowance_us = 500u;
    strcpy(config.approval_ref, "AN-FI-0042");
    return config;
}

static void test_init_requires_approved_basis(void)
{
    struct zarc_safety safety;
    struct zarc_safety_config config = base_config();
    config.approval_ref[0] = '\0';
    CHECK(zarc_safety_init(&safety, &config) == ZARC_INVALID);

    config = base_config();
    config.reaction_budget_us = 0u;
    CHECK(zarc_safety_init(&safety, &config) == ZARC_INVALID);

    config = base_config();
    config.silicon_allocated = 0u;
    config.monitors_allocated = 0u;
    config.axes_allocated = 0u;
    CHECK(zarc_safety_init(&safety, &config) == ZARC_INVALID);

    config = base_config();
    config.silicon_allocated |= 0x80u;
    CHECK(zarc_safety_init(&safety, &config) == ZARC_INVALID);

    config = base_config();
    CHECK(zarc_safety_init(&safety, &config) == ZARC_OK);
    CHECK(!zarc_silicon_ready(&safety));
    CHECK(zarc_safety_allocated(&safety, ZARC_SILICON_ECC));
    CHECK(!zarc_safety_allocated(&safety, ZARC_SILICON_SELF_TEST));

    /* Invalid reinitialization must preserve the admitted record. */
    CHECK(zarc_silicon_report(&safety, ZARC_SILICON_ECC, ZARC_MECHANISM_READY,
        "vendor-mcu", true, true) == ZARC_OK);
    unsigned char before[sizeof(safety)];
    memcpy(before, &safety, sizeof(safety));
    config.silicon_allocated |= 0x80u;
    CHECK(zarc_safety_init(&safety, &config) == ZARC_INVALID);
    CHECK(memcmp(before, &safety, sizeof(safety)) == 0);
    config = base_config();
    config.monitors_allocated |= 0x80u;
    CHECK(zarc_safety_init(&safety, &config) == ZARC_INVALID);
    CHECK(memcmp(before, &safety, sizeof(safety)) == 0);
    config = base_config();
    config.axes_allocated |= 0x80u;
    CHECK(zarc_safety_init(&safety, &config) == ZARC_INVALID);
    CHECK(memcmp(before, &safety, sizeof(safety)) == 0);
    CHECK(zarc_safety_init(&safety, &safety.config) == ZARC_OK);
    CHECK(zarc_safety_allocated(&safety, ZARC_SILICON_ECC));
    CHECK(safety.config.reaction_budget_us == 2000u);
}

static void test_silicon_reports(void)
{
    struct zarc_safety safety;
    struct zarc_safety_config config = base_config();
    enum zarc_safety_action action = ZARC_SAFETY_NONE;
    CHECK(zarc_safety_init(&safety, &config) == ZARC_OK);

    /* Unallocated mechanism, unapproved provider, absent validity. */
    CHECK(zarc_silicon_report(&safety, ZARC_SILICON_SELF_TEST, ZARC_MECHANISM_READY,
        "vendor-mcu", true, true) == ZARC_DENIED);
    CHECK(zarc_silicon_report(&safety, ZARC_SILICON_ECC, ZARC_MECHANISM_READY,
        "vendor-mcu", true, false) == ZARC_DENIED);
    CHECK(zarc_silicon_report(&safety, ZARC_SILICON_ECC, ZARC_MECHANISM_READY,
        "vendor-mcu", false, true) == ZARC_UNAVAILABLE);
    CHECK(zarc_silicon_report(&safety, ZARC_SILICON_ECC, ZARC_MECHANISM_READY,
        "", true, true) == ZARC_INVALID);
    CHECK(zarc_silicon_report(&safety, ZARC_SILICON_ECC, ZARC_MECHANISM_UNALLOCATED,
        "vendor-mcu", true, true) == ZARC_INVALID);
    CHECK(!zarc_silicon_ready(&safety));

    CHECK(zarc_silicon_report(&safety, ZARC_SILICON_ECC, ZARC_MECHANISM_READY,
        "vendor-mcu", true, true) == ZARC_OK);
    CHECK(zarc_silicon_report(&safety, ZARC_SILICON_FAULT_COLLECTION,
        ZARC_MECHANISM_INIT_PENDING, "vendor-fccu", true, true) == ZARC_OK);
    CHECK(!zarc_silicon_ready(&safety));
    CHECK(zarc_silicon_report(&safety, ZARC_SILICON_FAULT_COLLECTION,
        ZARC_MECHANISM_READY, "vendor-fccu", true, true) == ZARC_OK);
    CHECK(zarc_silicon_ready(&safety));

    /* Escalation follows the allocated mapping only. */
    CHECK(zarc_safety_escalate(&safety, ZARC_SILICON_ECC, 0u, &action) == ZARC_OK);
    CHECK(action == ZARC_SAFETY_NONE);
    CHECK(zarc_safety_escalate(&safety, ZARC_SILICON_ECC, 1u, &action) == ZARC_OK);
    CHECK(action == ZARC_SAFETY_DEGRADE);
    CHECK(zarc_safety_escalate(&safety, ZARC_SILICON_ECC, 2u, &action) == ZARC_OK);
    CHECK(action == ZARC_SAFETY_RESET);
    CHECK(zarc_safety_escalate(&safety, ZARC_SILICON_SELF_TEST, 1u, &action) == ZARC_DENIED);

    config.escalations = (1u << ZARC_SAFETY_DEGRADE);
    CHECK(zarc_safety_init(&safety, &config) == ZARC_OK);
    CHECK(zarc_safety_escalate(&safety, ZARC_SILICON_ECC, 2u, &action) == ZARC_DENIED);

    /* A failed mechanism escalates to reset even at low severity, if allocated. */
    config.escalations = (1u << ZARC_SAFETY_DEGRADE) | (1u << ZARC_SAFETY_RESET);
    CHECK(zarc_safety_init(&safety, &config) == ZARC_OK);
    CHECK(zarc_silicon_report(&safety, ZARC_SILICON_ECC, ZARC_MECHANISM_FAILED,
        "vendor-mcu", true, true) == ZARC_OK);
    CHECK(zarc_safety_escalate(&safety, ZARC_SILICON_ECC, 1u, &action) == ZARC_OK);
    CHECK(action == ZARC_SAFETY_RESET);
}

static void test_external_monitors(void)
{
    struct zarc_safety safety;
    struct zarc_safety_config config = base_config();
    CHECK(zarc_safety_init(&safety, &config) == ZARC_OK);

    CHECK(zarc_monitor_report(&safety, ZARC_MONITOR_CLOCK, true, "external-pmic",
        true) == ZARC_DENIED);
    CHECK(zarc_monitor_report(&safety, ZARC_MONITOR_PMIC, true, "", true) == ZARC_INVALID);
    /* Software cannot take over the protection responsibility. */
    CHECK(zarc_monitor_report(&safety, ZARC_MONITOR_PMIC, true, "zarc-runtime",
        false) == ZARC_DENIED);
    CHECK(!zarc_monitor_valid(&safety, ZARC_MONITOR_PMIC));

    CHECK(zarc_monitor_report(&safety, ZARC_MONITOR_PMIC, true, "external-pmic",
        true) == ZARC_OK);
    CHECK(zarc_monitor_valid(&safety, ZARC_MONITOR_PMIC));
    CHECK(zarc_monitor_report(&safety, ZARC_MONITOR_THERMAL, false, "external-tsense",
        true) == ZARC_OK);
    CHECK(!zarc_monitor_valid(&safety, ZARC_MONITOR_THERMAL));
    CHECK(!zarc_monitor_valid(&safety, ZARC_MONITOR_CLOCK));
}

static void test_interference_and_comm_model(void)
{
    struct zarc_safety safety;
    struct zarc_safety_config config = base_config();
    uint32_t missing = 0xFFFFFFFFu;
    CHECK(zarc_safety_init(&safety, &config) == ZARC_OK);

    CHECK(zarc_interference_accept(&safety, &missing) == ZARC_DENIED);
    CHECK((missing & (1u << ZARC_AXIS_MEMORY)) != 0u);

    CHECK(zarc_interference_declare(&safety, ZARC_AXIS_TIMING, "AN-T-11") == ZARC_OK);
    CHECK(zarc_interference_declare(&safety, ZARC_AXIS_MEMORY, "AN-M-12") == ZARC_OK);
    CHECK(zarc_interference_declare(&safety, ZARC_AXIS_DMA, "AN-D-13") == ZARC_OK);
    CHECK(zarc_interference_declare(&safety, ZARC_AXIS_ACCELERATOR, "AN-A-14") == ZARC_DENIED);
    CHECK(zarc_interference_declare(&safety, ZARC_AXIS_POWER_RESET, "AN-P-15") == ZARC_OK);
    CHECK(zarc_interference_accept(&safety, &missing) == ZARC_OK);
    CHECK(missing == 0u);

    CHECK(zarc_safety_comm_model(&safety, 0u, 10u, "AN-C-21") == ZARC_INVALID);
    CHECK(zarc_safety_comm_model(&safety, 0x3u, 10u, "") == ZARC_INVALID);
    CHECK(!safety.comm_model_recorded);
    CHECK(zarc_safety_comm_model(&safety, 0x3u, 10u, "AN-C-21") == ZARC_OK);
    CHECK(safety.comm_model_recorded);
    CHECK(safety.comm_residual_ppm == 10u);
    CHECK(safety.comm_fault_model_mask == 0x3u);
    CHECK(zarc_safety_comm_model(&safety, 0u, 20u, "AN-C-22") == ZARC_INVALID);
    CHECK(safety.comm_fault_model_mask == 0x3u);
    CHECK(safety.comm_residual_ppm == 10u);
    CHECK(strcmp(safety.comm_assumption, "AN-C-21") == 0);
    CHECK(zarc_safety_comm_model(&safety, 0x5u, 20u, "AN-C-22") == ZARC_OK);
    CHECK(safety.comm_fault_model_mask == 0x5u);
    CHECK(safety.comm_residual_ppm == 20u);
}

static void test_fault_reaction_budget(void)
{
    struct zarc_safety safety;
    struct zarc_safety_config config = base_config();
    uint32_t elapsed = 0u;
    bool within = true;
    CHECK(zarc_safety_init(&safety, &config) == ZARC_OK);

    CHECK(zarc_fault_reaction(&safety, ZARC_FAULT_NORMAL, 400u, 1100u,
        &elapsed, &within) == ZARC_OK);
    CHECK(elapsed == 1500u && within);

    /* Exactly on budget is inside; one microsecond over is not. */
    CHECK(zarc_fault_reaction(&safety, ZARC_FAULT_NORMAL, 1000u, 1000u,
        &elapsed, &within) == ZARC_OK);
    CHECK(elapsed == 2000u && within);
    CHECK(zarc_fault_reaction(&safety, ZARC_FAULT_DEGRADED, 1000u, 1001u,
        &elapsed, &within) == ZARC_EXPIRED);
    CHECK(!within);
    CHECK(safety.budget_misses == 1u);

    /* Reset mode may consume the allocated reset allowance, and only that. */
    CHECK(zarc_fault_reaction(&safety, ZARC_FAULT_RESET, 1000u, 1400u,
        &elapsed, &within) == ZARC_OK);
    CHECK(zarc_fault_reaction(&safety, ZARC_FAULT_RESET, 1000u, 1600u,
        &elapsed, &within) == ZARC_EXPIRED);

    /* Saturated sums do not wrap into an accepted interval. */
    CHECK(zarc_fault_reaction(&safety, ZARC_FAULT_NORMAL, 0xFFFFFFFFu, 2u,
        &elapsed, &within) == ZARC_EXPIRED);
    CHECK(elapsed == 0xFFFFFFFFu);

    /* A wide reset allowance and a saturated report must not mask a miss. */
    config.reaction_budget_us = UINT32_MAX;
    config.reset_allowance_us = 5u;
    CHECK(zarc_safety_init(&safety, &config) == ZARC_OK);
    CHECK(zarc_fault_reaction(&safety, ZARC_FAULT_NORMAL, UINT32_MAX, 0u,
        &elapsed, &within) == ZARC_OK);
    CHECK(elapsed == UINT32_MAX && within);
    CHECK(zarc_fault_reaction(&safety, ZARC_FAULT_NORMAL, UINT32_MAX, 1u,
        &elapsed, &within) == ZARC_EXPIRED);
    CHECK(elapsed == UINT32_MAX && !within);
    CHECK(zarc_fault_reaction(&safety, ZARC_FAULT_RESET, UINT32_MAX, 5u,
        &elapsed, &within) == ZARC_OK);
    CHECK(elapsed == UINT32_MAX && within);
    CHECK(zarc_fault_reaction(&safety, ZARC_FAULT_RESET, UINT32_MAX, 6u,
        &elapsed, &within) == ZARC_EXPIRED);
    CHECK(elapsed == UINT32_MAX && !within);
    CHECK(safety.budget_misses == 2u);
    CHECK(zarc_fault_reaction(&safety, (enum zarc_fault_mode)7, 1u, 1u,
        NULL, NULL) == ZARC_INVALID);
}

int main(void)
{
    test_init_requires_approved_basis();
    test_silicon_reports();
    test_external_monitors();
    test_interference_and_comm_model();
    test_fault_reaction_budget();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-SAFETY-MONITOR PASS\n");
    return 0;
}
