/* SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/ztest.h>

K_SEM_DEFINE(expired, 0, 3);
static atomic_t count;
static atomic_t wrong_context;
static atomic_t limit;

static void expiry(struct k_timer *timer)
{
    if (!k_is_in_isr()) {
        atomic_set(&wrong_context, 1);
    }
    atomic_val_t n = atomic_inc(&count) + 1;
    if (n >= atomic_get(&limit)) {
        k_timer_stop(timer);
    }
    k_sem_give(&expired);
}

K_TIMER_DEFINE(probe, expiry, NULL);

static void prepare(atomic_val_t maximum)
{
    k_timer_stop(&probe);
    k_sem_reset(&expired);
    atomic_set(&count, 0);
    atomic_set(&wrong_context, 0);
    atomic_set(&limit, maximum);
}

ZTEST(processor_profiles, test_one_shot_irq)
{
    prepare(1);
    k_timer_start(&probe, K_MSEC(20), K_NO_WAIT);
    int rc = k_sem_take(&expired, K_SECONDS(2));
    k_timer_stop(&probe);
    zassert_equal(rc, 0, "one-shot expiry missing");
    zassert_equal(atomic_get(&count), 1, "wrong expiry count");
    zassert_equal(atomic_get(&wrong_context), 0, "not ISR context");
}

ZTEST(processor_profiles, test_periodic_irq)
{
    prepare(3);
    k_timer_start(&probe, K_MSEC(20), K_MSEC(20));
    int rc = 0;
    for (int i = 0; i < 3; ++i) {
        rc = k_sem_take(&expired, K_SECONDS(2));
        if (rc != 0) {
            break;
        }
    }
    k_timer_stop(&probe);
    zassert_equal(rc, 0, "periodic expiry missing");
    zassert_equal(atomic_get(&count), 3, "wrong expiry count");
    zassert_equal(atomic_get(&wrong_context), 0, "not ISR context");
    zassert_not_equal(k_sem_take(&expired, K_MSEC(100)), 0,
                      "timer continued after stop");
}

ZTEST(processor_profiles, test_cancel_and_timeout)
{
    prepare(1);
    k_timer_start(&probe, K_MSEC(200), K_NO_WAIT);
    k_timer_stop(&probe);
    zassert_not_equal(k_sem_take(&expired, K_MSEC(500)), 0,
                      "canceled timer signaled");
    zassert_equal(atomic_get(&count), 0, "canceled timer fired");
}

ZTEST(processor_profiles, test_memory_copy)
{
    uint8_t input[32];
    uint8_t guarded[34];
    for (size_t i = 0; i < sizeof(input); ++i) {
        input[i] = (uint8_t)(i ^ 0xa5U);
    }
    memset(guarded, 0x7e, sizeof(guarded));
    memcpy(&guarded[1], input, sizeof(input));
    zassert_mem_equal(&guarded[1], input, sizeof(input),
                      "copied bytes differ");
    zassert_equal(guarded[0], 0x7e, "leading guard changed");
    zassert_equal(guarded[33], 0x7e, "trailing guard changed");
}

ZTEST_SUITE(processor_profiles, NULL, NULL, NULL, NULL, NULL);
