/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/network_management.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_nm_policy policy(uint32_t window, bool selective, bool shutdown)
{
    struct zarc_nm_policy value;
    memset(&value, 0, sizeof(value));
    value.wake_window_ms = window;
    value.sleep_hold_ms = 10u;
    value.allow_selective_wake = selective;
    value.allow_shutdown = shutdown;
    return value;
}

static void test_registration(void)
{
    struct zarc_nm nm;
    struct zarc_nm_policy value;
    uint16_t id;
    memset(&nm, 0, sizeof(nm));

    value = policy(0u, false, false);
    CHECK(zarc_nm_register(&nm, 1u, &value) == ZARC_INVALID);
    value = policy(50u, false, false);
    CHECK(zarc_nm_register(&nm, 0u, &value) == ZARC_INVALID);
    CHECK(zarc_nm_register(&nm, 1u, &value) == ZARC_OK);
    CHECK(zarc_nm_register(&nm, 1u, &value) == ZARC_CONFLICT);
    for (id = 2u; id <= ZARC_NM_NETWORKS; id++)
        CHECK(zarc_nm_register(&nm, id, &value) == ZARC_OK);
    CHECK(zarc_nm_register(&nm, 99u, &value) == ZARC_FULL);
    CHECK(zarc_nm_available(&nm, 1u) == false);
}

static void test_wake_and_coalescing(void)
{
    struct zarc_nm nm;
    struct zarc_nm_network *net;
    struct zarc_nm_policy value;
    enum zarc_nm_state state = ZARC_NM_SHUTDOWN;
    bool repeat = true;
    memset(&nm, 0, sizeof(nm));
    value = policy(100u, true, false);
    CHECK(zarc_nm_register(&nm, 1u, &value) == ZARC_OK);

    CHECK(zarc_nm_wake(&nm, 9u, 0u, 1000u, &repeat) == ZARC_UNAVAILABLE);
    CHECK(repeat == false);
    /* The reason code must address one of the bounded reason bits. */
    CHECK(zarc_nm_wake(&nm, 1u, ZARC_NM_REASONS, 1000u, &repeat) == ZARC_INVALID);

    CHECK(zarc_nm_wake(&nm, 1u, 0u, 1000u, &repeat) == ZARC_OK);
    CHECK(repeat == false);
    CHECK(zarc_nm_state_of(&nm, 1u, &state) == ZARC_OK);
    CHECK(state == ZARC_NM_WAKE_REQUEST);

    /* A repeated wake event is coalesced, not queued again. */
    CHECK(zarc_nm_wake(&nm, 1u, 0u, 1010u, &repeat) == ZARC_OK);
    CHECK(repeat == true);
    net = &nm.networks[0];
    CHECK(net->repeated == 1u);
    /* A simultaneous distinct reason accumulates on the pending event. */
    CHECK(zarc_nm_wake(&nm, 1u, 3u, 1020u, &repeat) == ZARC_OK);
    CHECK(net->reasons == ((1u << 0) | (1u << 3)));
    CHECK(net->wake_requested_ms == 1000u);

    CHECK(zarc_nm_awake(&nm, 1u, 1040u) == ZARC_OK);
    CHECK(net->wake_latency_ms == 40u);
    CHECK(zarc_nm_available(&nm, 1u) == true);
    /* Waking an already awake network is a repeated event, not a fault. */
    CHECK(zarc_nm_wake(&nm, 1u, 0u, 1100u, &repeat) == ZARC_OK);
    CHECK(repeat == true);
    CHECK(net->repeated == 3u);
}

static void test_bounded_window(void)
{
    struct zarc_nm nm;
    struct zarc_nm_policy value;
    enum zarc_nm_state state = ZARC_NM_AWAKE;
    bool repeat = false;
    memset(&nm, 0, sizeof(nm));
    value = policy(50u, false, false);
    CHECK(zarc_nm_register(&nm, 1u, &value) == ZARC_OK);

    CHECK(zarc_nm_wake(&nm, 1u, 1u, 1000u, &repeat) == ZARC_OK);
    CHECK(zarc_nm_supervise(&nm, 1u, 1049u) == ZARC_OK);
    CHECK(zarc_nm_supervise(&nm, 1u, 1050u) == ZARC_EXPIRED);
    CHECK(zarc_nm_state_of(&nm, 1u, &state) == ZARC_OK);
    CHECK(state == ZARC_NM_SLEEP);
    CHECK(nm.expiries == 1u);
    CHECK(zarc_nm_available(&nm, 1u) == false);

    /* A wake that only arrives after the window is reported, not hidden. */
    CHECK(zarc_nm_wake(&nm, 1u, 1u, 2000u, &repeat) == ZARC_OK);
    CHECK(zarc_nm_awake(&nm, 1u, 2060u) == ZARC_EXPIRED);
    CHECK(nm.expiries == 2u);
    CHECK(nm.networks[0].wake_latency_ms == 60u);
    CHECK(zarc_nm_state_of(&nm, 1u, &state) == ZARC_OK);
    CHECK(state == ZARC_NM_AWAKE);
}

static void test_selective_wake(void)
{
    struct zarc_nm nm;
    struct zarc_nm_policy open_policy;
    struct zarc_nm_policy closed_policy;
    const uint16_t pair[2] = { 1u, 2u };
    const uint16_t denied[2] = { 1u, 3u };
    const uint16_t unknown[2] = { 1u, 42u };
    size_t woken = 99u;
    memset(&nm, 0, sizeof(nm));
    open_policy = policy(100u, true, false);
    closed_policy = policy(100u, false, false);
    CHECK(zarc_nm_register(&nm, 1u, &open_policy) == ZARC_OK);
    CHECK(zarc_nm_register(&nm, 2u, &open_policy) == ZARC_OK);
    CHECK(zarc_nm_register(&nm, 3u, &closed_policy) == ZARC_OK);

    /* A set containing one non-permitting network refuses as a whole. */
    CHECK(zarc_nm_wake_selective(&nm, denied, 2u, 0u, 1000u, &woken) == ZARC_DENIED);
    CHECK(woken == 0u);
    CHECK(zarc_nm_available(&nm, 1u) == false);
    CHECK(zarc_nm_wake_selective(&nm, unknown, 2u, 0u, 1000u, &woken) == ZARC_UNAVAILABLE);
    CHECK(zarc_nm_wake_selective(&nm, pair, 2u, 0u, 1000u, &woken) == ZARC_OK);
    CHECK(woken == 2u);
    CHECK(zarc_nm_available(&nm, 3u) == false);
    CHECK(zarc_nm_state_of(&nm, 3u, &nm.networks[2].state) == ZARC_OK);
    CHECK(nm.networks[2].state == ZARC_NM_SLEEP);
}

static void test_network_loss_autonomy(void)
{
    struct zarc_nm nm;
    struct zarc_nm_policy value;
    enum zarc_nm_state state = ZARC_NM_SLEEP;
    bool repeat = false;
    memset(&nm, 0, sizeof(nm));
    value = policy(100u, true, false);
    CHECK(zarc_nm_register(&nm, 1u, &value) == ZARC_OK);
    CHECK(zarc_nm_register(&nm, 2u, &value) == ZARC_OK);
    CHECK(zarc_nm_wake(&nm, 1u, 0u, 1000u, &repeat) == ZARC_OK);
    CHECK(zarc_nm_awake(&nm, 1u, 1010u) == ZARC_OK);
    CHECK(zarc_nm_wake(&nm, 2u, 0u, 1000u, &repeat) == ZARC_OK);
    CHECK(zarc_nm_awake(&nm, 2u, 1010u) == ZARC_OK);

    /* Losing one network leaves the other awake and available. */
    CHECK(zarc_nm_lost(&nm, 1u) == ZARC_OK);
    CHECK(zarc_nm_available(&nm, 1u) == false);
    CHECK(zarc_nm_available(&nm, 2u) == true);
    CHECK(zarc_nm_state_of(&nm, 2u, &state) == ZARC_OK);
    CHECK(state == ZARC_NM_AWAKE);
    CHECK(zarc_nm_wake(&nm, 1u, 0u, 1200u, &repeat) == ZARC_UNAVAILABLE);
    CHECK(zarc_nm_wake_selective(&nm, (const uint16_t[]){ 1u }, 1u, 0u, 1200u,
        NULL) == ZARC_UNAVAILABLE);

    /* Restore returns the network to sleep without touching the survivor. */
    CHECK(zarc_nm_restore(&nm, 1u) == ZARC_OK);
    CHECK(zarc_nm_state_of(&nm, 1u, &state) == ZARC_OK);
    CHECK(state == ZARC_NM_SLEEP);
    CHECK(zarc_nm_available(&nm, 2u) == true);
    CHECK(zarc_nm_restore(&nm, 1u) == ZARC_CONFLICT);
}

static void test_shutdown(void)
{
    struct zarc_nm nm;
    struct zarc_nm_policy value;
    bool repeat = false;
    enum zarc_nm_state state = ZARC_NM_AWAKE;
    memset(&nm, 0, sizeof(nm));
    value = policy(100u, false, false);
    CHECK(zarc_nm_register(&nm, 1u, &value) == ZARC_OK);
    /* Shutdown is only available where the policy allocates it. */
    CHECK(zarc_nm_shutdown(&nm, 1u) == ZARC_DENIED);
    value = policy(100u, false, true);
    memset(&nm, 0, sizeof(nm));
    CHECK(zarc_nm_register(&nm, 1u, &value) == ZARC_OK);
    CHECK(zarc_nm_shutdown(&nm, 1u) == ZARC_OK);
    CHECK(zarc_nm_state_of(&nm, 1u, &state) == ZARC_OK);
    CHECK(state == ZARC_NM_SHUTDOWN);
    CHECK(zarc_nm_wake(&nm, 1u, 0u, 1000u, &repeat) == ZARC_DENIED);
    CHECK(zarc_nm_restore(&nm, 1u) == ZARC_OK);
    CHECK(zarc_nm_wake(&nm, 1u, 0u, 1100u, &repeat) == ZARC_OK);
}

static void test_sleep_requires_awake(void)
{
    struct zarc_nm nm;
    struct zarc_nm_policy value;
    bool repeat = false;
    memset(&nm, 0, sizeof(nm));
    value = policy(100u, false, false);
    CHECK(zarc_nm_register(&nm, 1u, &value) == ZARC_OK);
    CHECK(zarc_nm_sleep(&nm, 1u, 1000u) == ZARC_CONFLICT);
    CHECK(zarc_nm_wake(&nm, 1u, 0u, 1000u, &repeat) == ZARC_OK);
    CHECK(zarc_nm_sleep(&nm, 1u, 1005u) == ZARC_CONFLICT);
    CHECK(zarc_nm_awake(&nm, 1u, 1005u) == ZARC_OK);
    CHECK(zarc_nm_sleep(&nm, 1u, 1006u) == ZARC_OK);
    CHECK(nm.networks[0].reasons == 0u);
    /* A second awake report without a wake request is a conflict. */
    CHECK(zarc_nm_awake(&nm, 1u, 1007u) == ZARC_CONFLICT);
    CHECK(zarc_nm_state_of(&nm, 7u, &nm.networks[0].state) == ZARC_UNAVAILABLE);
}

int main(void)
{
    test_registration();
    test_wake_and_coalescing();
    test_bounded_window();
    test_selective_wake();
    test_network_loss_autonomy();
    test_shutdown();
    test_sleep_requires_awake();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-NETWORK-MANAGEMENT PASS\n");
    return 0;
}
