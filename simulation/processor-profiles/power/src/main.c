/* SPDX-License-Identifier: Apache-2.0 */
/* Native Zephyr runtime PM on an explicit virtual test device. This fixture
 * never powers off a physical ECU or claims system low-power current. */
#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/kernel.h>
#include <zephyr/pm/device.h>
#include <zephyr/pm/device_runtime.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/ztest.h>

static atomic_t resumes;
static atomic_t suspends;
static atomic_t fail_resume;
static atomic_t wake_reason;
K_SEM_DEFINE(wake_event,0,1);

static int pm_action(const struct device *dev,enum pm_device_action action)
{
    ARG_UNUSED(dev);
    if (action==PM_DEVICE_ACTION_RESUME) {
        if (atomic_get(&fail_resume)) return -EIO;
        atomic_inc(&resumes);
        return 0;
    }
    if (action==PM_DEVICE_ACTION_SUSPEND) {
        atomic_inc(&suspends);
        return 0;
    }
    return -ENOTSUP;
}

static int init_device(const struct device *dev)
{
    pm_device_init_suspended(dev);
    return 0;
}

PM_DEVICE_DEFINE(zarc_pm_fixture,pm_action);
DEVICE_DEFINE(zarc_pm_fixture,"ZARC_PM_FIXTURE",init_device,
              PM_DEVICE_GET(zarc_pm_fixture),NULL,NULL,
              POST_KERNEL,CONFIG_KERNEL_INIT_PRIORITY_DEVICE,NULL);

static void timer_expired(struct k_timer *timer)
{
    ARG_UNUSED(timer);
    atomic_set(&wake_reason,1);
    k_sem_give(&wake_event);
}
K_TIMER_DEFINE(wake_timer,timer_expired,NULL);

ZTEST(native_power,test_runtime_sleep_wake)
{
    const struct device *dev=DEVICE_GET(zarc_pm_fixture);
    enum pm_device_state state;
    zassert_true(device_is_ready(dev));
    zassert_equal(pm_device_runtime_enable(dev),0);
    zassert_true(pm_device_runtime_is_enabled(dev));
    zassert_equal(pm_device_state_get(dev,&state),0);
    zassert_equal(state,PM_DEVICE_STATE_SUSPENDED);

    zassert_equal(pm_device_runtime_get(dev),0);
    zassert_equal(pm_device_runtime_get(dev),0);
    zassert_equal(atomic_get(&resumes),1);
    zassert_equal(pm_device_runtime_put(dev),0);
    zassert_equal(pm_device_state_get(dev,&state),0);
    zassert_equal(state,PM_DEVICE_STATE_ACTIVE);
    zassert_equal(pm_device_runtime_put(dev),0);
    zassert_equal(atomic_get(&suspends),1);
    zassert_equal(pm_device_state_get(dev,&state),0);
    zassert_equal(state,PM_DEVICE_STATE_SUSPENDED);

    /* A real kernel timer wakes the blocked test thread. No system
     * suspend or wake-capable physical peripheral claim is inferred. */
    atomic_clear(&wake_reason);
    const int64_t before=k_uptime_get();
    k_timer_start(&wake_timer,K_MSEC(30),K_NO_WAIT);
    const int wait=k_sem_take(&wake_event,K_SECONDS(2));
    k_timer_stop(&wake_timer);
    zassert_equal(wait,0);
    zassert_equal(atomic_get(&wake_reason),1);
    zassert_true(k_uptime_get()-before>=20);
    atomic_set(&fail_resume,1);
    zassert_equal(pm_device_runtime_get(dev),-EIO);
    zassert_equal(pm_device_state_get(dev,&state),0);
    zassert_equal(state,PM_DEVICE_STATE_SUSPENDED);
    atomic_clear(&fail_resume);
    zassert_equal(pm_device_runtime_get(dev),0);
    zassert_equal(pm_device_runtime_put(dev),0);
    zassert_equal(atomic_get(&resumes),2);
    zassert_equal(atomic_get(&suspends),2);
    zassert_equal(pm_device_state_get(dev,&state),0);
    zassert_equal(state,PM_DEVICE_STATE_SUSPENDED);
}
ZTEST_SUITE(native_power,NULL,NULL,NULL,NULL,NULL);
