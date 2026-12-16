/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/hal_mapping.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

#define POWER_ON 1u
#define POWER_SLEEP 2u
#define POWER_OFF 4u

static void pin(struct zarc_hal_binding *binding)
{
    struct zarc_hal_pin fixture;
    memset(binding, 0, sizeof(*binding));
    memset(&fixture, 0, sizeof(fixture));
    fixture.release = 0x5A5Au;
    fixture.backend = 2u;
    fixture.interface = 3u;
    fixture.service = 0x1234u;
    fixture.instance = 7u;
    fixture.method = 11u;
    fixture.event = 12u;
    fixture.major = 1u;
    fixture.minor = 4u;
    fixture.power_mask = POWER_ON | POWER_SLEEP;
    CHECK(zarc_hal_pin(binding, &fixture) == ZARC_OK);
}

static void test_pin(void)
{
    struct zarc_hal_binding binding;
    struct zarc_hal_pin fixture;
    memset(&binding, 0, sizeof(binding));
    memset(&fixture, 0, sizeof(fixture));
    CHECK(zarc_hal_pin(NULL, &fixture) == ZARC_INVALID);
    CHECK(zarc_hal_pin(&binding, NULL) == ZARC_INVALID);
    /* Every identifier is part of the pinned fixture. */
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);
    fixture.release = 1u;
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);
    fixture.backend = 1u;
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);
    fixture.interface = 1u;
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);
    fixture.service = 1u;
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);
    fixture.instance = 1u;
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);
    fixture.method = 1u;
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);
    fixture.event = 1u;
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);
    /* The version and the permitted power states are required. */
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);
    fixture.major = 1u;
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);
    /* Cancel and postpone are operations, not requestable states. */
    fixture.power_mask = POWER_ON | (1u << ZARC_HAL_POWER_CANCEL);
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_INVALID);

    pin(&binding);
    CHECK(binding.pinned == true);
    CHECK(binding.pin.major == 1u);
    CHECK(binding.pin.minor == 4u);
    CHECK(binding.pin.power_mask == (POWER_ON | POWER_SLEEP));
    /* A pinned binding is pinned once, even for an identical pin. */
    fixture.power_mask = POWER_ON | POWER_SLEEP;
    CHECK(zarc_hal_pin(&binding, &fixture) == ZARC_CONFLICT);
    CHECK(binding.conflicts == 1u);
}

static void test_property(void)
{
    struct zarc_hal_binding binding;
    memset(&binding, 0, sizeof(binding));
    /* Nothing is declared before the binding is pinned. */
    CHECK(zarc_hal_property(&binding, 1u, ZARC_HAL_READ, ZARC_HAL_REPORT) ==
        ZARC_UNAVAILABLE);
    CHECK(binding.refusals == 1u);

    pin(&binding);
    CHECK(zarc_hal_property(NULL, 1u, ZARC_HAL_READ, ZARC_HAL_REPORT) ==
        ZARC_INVALID);
    CHECK(zarc_hal_property(&binding, 0u, ZARC_HAL_READ, ZARC_HAL_REPORT) ==
        ZARC_INVALID);
    CHECK(zarc_hal_property(&binding, 1u, 0u, ZARC_HAL_REPORT) == ZARC_INVALID);
    CHECK(zarc_hal_property(&binding, 1u, 0x4u, ZARC_HAL_REPORT) == ZARC_INVALID);
    CHECK(zarc_hal_property(&binding, 1u, ZARC_HAL_READ, ZARC_HAL_NONE) ==
        ZARC_INVALID);
    /* The direction has to be possible for the access mode. */
    CHECK(zarc_hal_property(&binding, 1u, ZARC_HAL_WRITE, ZARC_HAL_REPORT) ==
        ZARC_INVALID);
    CHECK(zarc_hal_property(&binding, 1u, ZARC_HAL_READ, ZARC_HAL_REQUEST) ==
        ZARC_INVALID);

    CHECK(zarc_hal_property(&binding, 1u, ZARC_HAL_READ, ZARC_HAL_REPORT) ==
        ZARC_OK);
    CHECK(zarc_hal_property(&binding, 2u, ZARC_HAL_WRITE, ZARC_HAL_REQUEST) ==
        ZARC_OK);
    CHECK(zarc_hal_property(&binding, 3u, ZARC_HAL_READ | ZARC_HAL_WRITE,
        ZARC_HAL_REQUEST) == ZARC_OK);
    CHECK(zarc_hal_property(&binding, 4u, ZARC_HAL_READ | ZARC_HAL_WRITE,
        ZARC_HAL_REPORT) == ZARC_OK);
    CHECK(zarc_hal_property(&binding, 5u, ZARC_HAL_READ, ZARC_HAL_REPORT) ==
        ZARC_FULL);
    /* One identifier, one declared property. */
    CHECK(zarc_hal_property(&binding, 1u, ZARC_HAL_READ, ZARC_HAL_REPORT) ==
        ZARC_CONFLICT);
    CHECK(binding.conflicts == 1u);
}

static void test_resolve(void)
{
    struct zarc_hal_binding binding;
    enum zarc_hal_state state = ZARC_HAL_AVAILABLE;
    pin(&binding);
    CHECK(zarc_hal_property(&binding, 1u, ZARC_HAL_READ, ZARC_HAL_REPORT) ==
        ZARC_OK);
    CHECK(zarc_hal_property(&binding, 2u, ZARC_HAL_WRITE, ZARC_HAL_REQUEST) ==
        ZARC_OK);

    CHECK(zarc_hal_resolve(NULL, 1u, ZARC_HAL_READ, &state) == ZARC_INVALID);
    CHECK(zarc_hal_resolve(&binding, 1u, ZARC_HAL_READ, NULL) == ZARC_INVALID);
    CHECK(zarc_hal_resolve(&binding, 1u, 0x4u, &state) == ZARC_INVALID);

    CHECK(zarc_hal_resolve(&binding, 1u, ZARC_HAL_READ, &state) == ZARC_OK);
    CHECK(state == ZARC_HAL_AVAILABLE);
    /* A read-only property cannot be written. */
    CHECK(zarc_hal_resolve(&binding, 1u, ZARC_HAL_WRITE, &state) == ZARC_DENIED);
    CHECK(binding.denials == 1u);

    /* An undeclared property is rejected explicitly. */
    CHECK(zarc_hal_resolve(&binding, 9u, ZARC_HAL_READ, &state) == ZARC_UNKNOWN);
    CHECK(state == ZARC_HAL_UNSUPPORTED);
    CHECK(binding.refusals == 1u);

    /* A withdrawn property reports the declared unavailable state. */
    CHECK(zarc_hal_withdraw(&binding, 9u) == ZARC_UNKNOWN);
    CHECK(zarc_hal_withdraw(&binding, 0u) == ZARC_INVALID);
    CHECK(zarc_hal_withdraw(&binding, 1u) == ZARC_OK);
    CHECK(zarc_hal_resolve(&binding, 1u, ZARC_HAL_READ, &state) ==
        ZARC_UNAVAILABLE);
    CHECK(state == ZARC_HAL_UNAVAILABLE);

    memset(&binding, 0, sizeof(binding));
    CHECK(zarc_hal_resolve(&binding, 1u, ZARC_HAL_READ, &state) ==
        ZARC_UNAVAILABLE);
}

static void test_power(void)
{
    struct zarc_hal_binding binding;
    pin(&binding);
    CHECK(zarc_hal_power(NULL, ZARC_HAL_POWER_ON, ZARC_HAL_REQUEST) ==
        ZARC_INVALID);
    CHECK(zarc_hal_power(&binding, (enum zarc_hal_power)9, ZARC_HAL_REQUEST) ==
        ZARC_INVALID);
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_ON, ZARC_HAL_NONE) ==
        ZARC_INVALID);

    /* A report cannot answer a request that was never made. */
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_ON, ZARC_HAL_REPORT) ==
        ZARC_DENIED);
    /* Cancelling or postponing needs an outstanding request. */
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_CANCEL, ZARC_HAL_REQUEST) ==
        ZARC_DENIED);
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_POSTPONE, ZARC_HAL_REQUEST) ==
        ZARC_DENIED);
    /* The requested state has to be permitted by the pinned property set. */
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_OFF, ZARC_HAL_REQUEST) ==
        ZARC_DENIED);
    CHECK(binding.denials == 4u);

    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_SLEEP, ZARC_HAL_REQUEST) ==
        ZARC_OK);
    CHECK(binding.pending_request == true);
    CHECK(binding.pending == ZARC_HAL_POWER_SLEEP);
    CHECK(binding.requests == 1u);
    /* Postponement keeps the request alive. */
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_POSTPONE, ZARC_HAL_REQUEST) ==
        ZARC_OK);
    CHECK(binding.postpones == 1u);
    CHECK(binding.pending_request == true);
    /* A report for a different state is not an answer. */
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_ON, ZARC_HAL_REPORT) ==
        ZARC_DENIED);
    /* The matching report settles it. */
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_SLEEP, ZARC_HAL_REPORT) ==
        ZARC_OK);
    CHECK(binding.pending_request == false);
    CHECK(binding.reports == 1u);

    /* Cancel ends an outstanding request. */
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_ON, ZARC_HAL_REQUEST) == ZARC_OK);
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_CANCEL, ZARC_HAL_REQUEST) ==
        ZARC_OK);
    CHECK(binding.cancels == 1u);
    CHECK(binding.pending_request == false);
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_ON, ZARC_HAL_REPORT) ==
        ZARC_DENIED);
    /* Cancel and postpone are never reported. */
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_CANCEL, ZARC_HAL_REPORT) ==
        ZARC_DENIED);
    CHECK(zarc_hal_power(&binding, ZARC_HAL_POWER_POSTPONE, ZARC_HAL_REPORT) ==
        ZARC_DENIED);
}

static void test_readiness(void)
{
    struct zarc_hal_binding binding;
    pin(&binding);
    CHECK(zarc_hal_ready(NULL, true, true) == ZARC_INVALID);
    CHECK(zarc_hal_ready_state(NULL) == ZARC_INVALID);
    /* Nothing is ready before readiness is recorded. */
    CHECK(zarc_hal_ready_state(&binding) == ZARC_UNAVAILABLE);
    /* Reachable without a physical backend is not ready. */
    CHECK(zarc_hal_ready(&binding, true, false) == ZARC_OK);
    CHECK(zarc_hal_ready_state(&binding) == ZARC_UNAVAILABLE);
    CHECK(zarc_hal_ready(&binding, true, true) == ZARC_OK);
    CHECK(zarc_hal_ready_state(&binding) == ZARC_OK);
    /* A service that went away is unavailable even if the backend is up. */
    CHECK(zarc_hal_ready(&binding, false, true) == ZARC_OK);
    CHECK(zarc_hal_ready_state(&binding) == ZARC_UNAVAILABLE);

    memset(&binding, 0, sizeof(binding));
    CHECK(zarc_hal_ready(&binding, true, true) == ZARC_UNAVAILABLE);
}

int main(void)
{
    test_pin();
    test_property();
    test_resolve();
    test_power();
    test_readiness();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-HAL-MAPPING PASS\n");
    return 0;
}
