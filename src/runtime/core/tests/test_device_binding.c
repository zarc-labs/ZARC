/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/device_binding.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void prepare(struct zarc_device_set *set)
{
    memset(set, 0, sizeof(*set));
    CHECK(zarc_device_capabilities(set,
        ZARC_DEVICE_INTERFACE_BIT(ZARC_IF_GPIO) |
        ZARC_DEVICE_INTERFACE_BIT(ZARC_IF_ADC) |
        ZARC_DEVICE_INTERFACE_BIT(ZARC_IF_SPI)) == ZARC_OK);
    CHECK(zarc_device_wake_sources(set,
        ZARC_WAKE_SOURCE_BIT(ZARC_WAKE_SOURCE_CAN) |
        ZARC_WAKE_SOURCE_BIT(ZARC_WAKE_SOURCE_GPIO)) == ZARC_OK);
}

static void test_capabilities_and_declaration(void)
{
    struct zarc_device_set set;
    memset(&set, 0, sizeof(set));

    CHECK(zarc_device_capabilities(NULL, 1u) == ZARC_INVALID);
    CHECK(zarc_device_capabilities(&set, 0u) == ZARC_INVALID);
    CHECK(zarc_device_capabilities(&set, 1u << ZARC_DEVICE_INTERFACES) ==
        ZARC_INVALID);
    /* Without an advertised interface there is nothing to declare. */
    CHECK(zarc_device_declare(&set, 1u, ZARC_IF_GPIO, ZARC_DEVICE_CONTROLLER) ==
        ZARC_UNAVAILABLE);

    prepare(&set);
    CHECK(zarc_device_capabilities(&set, 0x1u) == ZARC_CONFLICT);
    CHECK(zarc_device_declare(&set, 0u, ZARC_IF_GPIO, ZARC_DEVICE_CONTROLLER) ==
        ZARC_INVALID);
    CHECK(zarc_device_declare(&set, 1u, (enum zarc_device_interface)9,
        ZARC_DEVICE_CONTROLLER) == ZARC_INVALID);
    CHECK(zarc_device_declare(&set, 1u, ZARC_IF_GPIO, (enum zarc_device_role)5) ==
        ZARC_INVALID);
    /* SENT is not advertised on this platform. */
    CHECK(zarc_device_declare(&set, 1u, ZARC_IF_SENT, ZARC_DEVICE_OBSERVER) ==
        ZARC_INCOMPATIBLE);
    CHECK(set.refusals == 1u);

    CHECK(zarc_device_declare(&set, 1u, ZARC_IF_GPIO, ZARC_DEVICE_CONTROLLER) ==
        ZARC_OK);
    CHECK(zarc_device_declare(&set, 1u, ZARC_IF_ADC, ZARC_DEVICE_OBSERVER) ==
        ZARC_CONFLICT);
    CHECK(set.conflicts == 1u);
    CHECK(zarc_device_declare(&set, 2u, ZARC_IF_ADC, ZARC_DEVICE_OBSERVER) ==
        ZARC_OK);
    CHECK(zarc_device_declare(&set, 3u, ZARC_IF_SPI, ZARC_DEVICE_OBSERVER) ==
        ZARC_OK);
    CHECK(zarc_device_declare(&set, 4u, ZARC_IF_GPIO, ZARC_DEVICE_OBSERVER) ==
        ZARC_OK);
    CHECK(zarc_device_declare(&set, 5u, ZARC_IF_GPIO, ZARC_DEVICE_OBSERVER) ==
        ZARC_OK);
    CHECK(zarc_device_declare(&set, 6u, ZARC_IF_GPIO, ZARC_DEVICE_OBSERVER) ==
        ZARC_OK);
    CHECK(zarc_device_declare(&set, 7u, ZARC_IF_GPIO, ZARC_DEVICE_OBSERVER) ==
        ZARC_FULL);
}

static void test_exclusive_ownership(void)
{
    struct zarc_device_set set;
    prepare(&set);
    CHECK(zarc_device_declare(&set, 1u, ZARC_IF_GPIO, ZARC_DEVICE_CONTROLLER) ==
        ZARC_OK);

    CHECK(zarc_device_bind(&set, 1u, 0u) == ZARC_INVALID);
    CHECK(zarc_device_bind(&set, 9u, 100u) == ZARC_UNAVAILABLE);
    CHECK(zarc_device_bind(&set, 1u, 100u) == ZARC_OK);
    CHECK(set.devices[0].owner == 100u);
    /* A second principal does not get a shared handle. */
    CHECK(zarc_device_bind(&set, 1u, 200u) == ZARC_CONFLICT);
    CHECK(set.devices[0].owner == 100u);

    CHECK(zarc_device_release(&set, 1u, 0u) == ZARC_INVALID);
    CHECK(zarc_device_release(&set, 1u, 200u) == ZARC_DENIED);
    CHECK(set.devices[0].bound == true);
    CHECK(zarc_device_release(&set, 9u, 100u) == ZARC_UNAVAILABLE);
    CHECK(zarc_device_release(&set, 1u, 100u) == ZARC_OK);
    CHECK(set.devices[0].bound == false);
    CHECK(zarc_device_release(&set, 1u, 100u) == ZARC_CONFLICT);
    CHECK(set.refusals == 3u);
}

static void test_status_reporting(void)
{
    struct zarc_device_set set;
    struct zarc_device_status status;
    struct zarc_device_status observed;
    memset(&status, 0, sizeof(status));
    memset(&observed, 0, sizeof(observed));
    prepare(&set);
    CHECK(zarc_device_declare(&set, 1u, ZARC_IF_GPIO, ZARC_DEVICE_CONTROLLER) ==
        ZARC_OK);

    status.voltage_mv = 12000u;
    status.current_ma = 450u;
    status.temperature_mc = 25000;
    status.fault_quality = 0u;
    status.available = true;
    status.protection_owned_by_hardware = true;

    /* Nothing is reported before the device is owned. */
    CHECK(zarc_device_report(&set, 1u, &status) == ZARC_UNAVAILABLE);
    CHECK(zarc_device_observe(&set, 1u, &observed) == ZARC_UNAVAILABLE);
    CHECK(zarc_device_bind(&set, 1u, 100u) == ZARC_OK);
    /* A report may never claim the hardware protection for software. */
    status.protection_owned_by_hardware = false;
    CHECK(zarc_device_report(&set, 1u, &status) == ZARC_INCOMPATIBLE);
    status.protection_owned_by_hardware = true;
    CHECK(zarc_device_report(&set, 1u, NULL) == ZARC_INVALID);
    CHECK(zarc_device_report(&set, 9u, &status) == ZARC_UNAVAILABLE);
    CHECK(zarc_device_report(&set, 1u, &status) == ZARC_OK);

    CHECK(zarc_device_observe(&set, 1u, &observed) == ZARC_OK);
    CHECK(observed.voltage_mv == 12000u);
    CHECK(observed.current_ma == 450u);
    CHECK(observed.temperature_mc == 25000);
    CHECK(observed.fault_quality == 0u);
    CHECK(observed.available == true);

    /* An unavailable device is still a reported state, not a zero reading. */
    status.available = false;
    status.fault_quality = 3u;
    CHECK(zarc_device_report(&set, 1u, &status) == ZARC_OK);
    CHECK(zarc_device_observe(&set, 1u, &observed) == ZARC_OK);
    CHECK(observed.available == false);
    CHECK(observed.fault_quality == 3u);
    CHECK(observed.voltage_mv == 12000u);

    /* Releasing the device withdraws the measurement. */
    CHECK(zarc_device_release(&set, 1u, 100u) == ZARC_OK);
    CHECK(zarc_device_observe(&set, 1u, &observed) == ZARC_UNAVAILABLE);
    CHECK(zarc_device_observe(NULL, 1u, &observed) == ZARC_INVALID);
    CHECK(zarc_device_observe(&set, 1u, NULL) == ZARC_INVALID);
    CHECK(set.refusals == 3u);
}

static void test_sleep_and_wake(void)
{
    struct zarc_device_set set;
    prepare(&set);
    CHECK(zarc_device_declare(&set, 1u, ZARC_IF_ADC, ZARC_DEVICE_OBSERVER) == ZARC_OK);

    CHECK(zarc_device_wake_sources(&set, 0x1u) == ZARC_CONFLICT);
    CHECK(zarc_device_sleep(&set, ZARC_SLEEP_RUN, 0x1u) == ZARC_INVALID);
    CHECK(zarc_device_sleep(&set, (enum zarc_sleep_mode)9, 0x1u) == ZARC_INVALID);
    /* A sleep that could never be left is not a sleep. */
    CHECK(zarc_device_sleep(&set, ZARC_SLEEP_IDLE, 0u) == ZARC_INVALID);
    /* An unsupported wake source cannot be armed. */
    CHECK(zarc_device_sleep(&set, ZARC_SLEEP_IDLE,
        ZARC_WAKE_SOURCE_BIT(ZARC_WAKE_SOURCE_TIMER)) == ZARC_INCOMPATIBLE);

    /* Device ownership is not dropped behind the owner's back. */
    CHECK(zarc_device_bind(&set, 1u, 100u) == ZARC_OK);
    CHECK(zarc_device_sleep(&set, ZARC_SLEEP_IDLE,
        ZARC_WAKE_SOURCE_BIT(ZARC_WAKE_SOURCE_CAN)) == ZARC_DENIED);
    CHECK(set.asleep == false);
    CHECK(zarc_device_release(&set, 1u, 100u) == ZARC_OK);

    CHECK(zarc_device_sleep(&set, ZARC_SLEEP_STANDBY,
        ZARC_WAKE_SOURCE_BIT(ZARC_WAKE_SOURCE_CAN)) == ZARC_OK);
    CHECK(set.asleep == true);
    CHECK(set.mode == ZARC_SLEEP_STANDBY);
    CHECK(set.sleeps == 1u);
    CHECK(zarc_device_sleep(&set, ZARC_SLEEP_IDLE,
        ZARC_WAKE_SOURCE_BIT(ZARC_WAKE_SOURCE_CAN)) == ZARC_CONFLICT);

    CHECK(zarc_device_wake(&set, ZARC_WAKE_SOURCE_NONE) == ZARC_INVALID);
    CHECK(zarc_device_wake(&set, (enum zarc_wake_source)9) == ZARC_INVALID);
    /* The GPIO source was not armed for this sleep, so the reason is not
     * attributed to it. */
    CHECK(zarc_device_wake(&set, ZARC_WAKE_SOURCE_GPIO) == ZARC_DENIED);
    CHECK(set.asleep == true);
    CHECK(set.wake_reasons == 0u);

    CHECK(zarc_device_wake(&set, ZARC_WAKE_SOURCE_CAN) == ZARC_OK);
    CHECK(set.asleep == false);
    CHECK(set.mode == ZARC_SLEEP_RUN);
    CHECK(set.wakes == 1u);
    CHECK((set.wake_reasons & ZARC_WAKE_SOURCE_BIT(ZARC_WAKE_SOURCE_CAN)) != 0u);
    /* A wake is a transition, not a repeating event. */
    CHECK(zarc_device_wake(&set, ZARC_WAKE_SOURCE_CAN) == ZARC_CONFLICT);

    /* The next sleep arms its own sources and latches its own reason. */
    CHECK(zarc_device_sleep(&set, ZARC_SLEEP_OFF,
        ZARC_WAKE_SOURCE_BIT(ZARC_WAKE_SOURCE_GPIO)) == ZARC_OK);
    CHECK(zarc_device_wake(&set, ZARC_WAKE_SOURCE_CAN) == ZARC_DENIED);
    CHECK(zarc_device_wake(&set, ZARC_WAKE_SOURCE_GPIO) == ZARC_OK);
    CHECK((set.wake_reasons & ZARC_WAKE_SOURCE_BIT(ZARC_WAKE_SOURCE_GPIO)) != 0u);
    CHECK(set.wakes == 2u);
    CHECK(set.sleeps == 2u);
    CHECK(set.refusals == 4u);
    CHECK(set.conflicts == 3u);
}

int main(void)
{
    test_capabilities_and_declaration();
    test_exclusive_ownership();
    test_status_reporting();
    test_sleep_and_wake();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-DEVICE-BINDING PASS\n");
    return 0;
}
