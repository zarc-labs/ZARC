/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/ztest.h>
#include "zarc/zephyr_device_ownership.h"
#include "zarc/zephyr_ranked_lock.h"

static struct zarc_resource_bank bank;
static struct zarc_zephyr_owned_device device;
static struct zarc_zephyr_shared_value shared;
static struct k_thread intruder;
K_THREAD_STACK_DEFINE(intruder_stack,2048);
static uint32_t simulated_register;
static unsigned writes;
static enum zarc_result denied_write,denied_publish,denied_shared,reader_result,shared_reader_result;
static struct zarc_zephyr_device_snapshot reader_snapshot;
static uint32_t reader_value;
static uint64_t reader_version;
static int acquire(void *context) { (void)context; return 0; }
static int release(void *context) { (void)context; return 0; }
static int write_register(void *context,uint32_t value)
{
    *(uint32_t *)context=value;
    ++writes;
    return 0;
}
static void conflicting_thread(void *a,void *b,void *c)
{
    (void)a; (void)b; (void)c;
    denied_write=zarc_zephyr_device_write(&device,7);
    denied_publish=zarc_zephyr_device_observe_publish(&device,1,7);
    denied_shared=zarc_zephyr_shared_write(&shared,7);
    reader_result=zarc_zephyr_device_read(&device,&reader_snapshot);
    shared_reader_result=zarc_zephyr_shared_read(&shared,&reader_value,&reader_version);
}
ZTEST(rt006,test_native_writer_and_snapshot)
{
    const struct zarc_resource_provider provider={
        .resource=0,.abi=ZARC_RESOURCE_PROVIDER_ABI,.provider_id=1,
        .provider_revision=1,.physical_id=1,.semantics_id=1,
        .minimum=0,.maximum=100,.context=&simulated_register,
        .acquire=acquire,.release=release,.write=write_register};
    struct zarc_zephyr_device_snapshot snapshot;
    uint64_t epoch;
    zassert_equal(zarc_resource_bank_configure(&bank,1,&provider,1),ZARC_OK);
    zassert_equal(zarc_resource_bank_start(&bank),ZARC_OK);
    zassert_equal(zarc_zephyr_device_init(&device,&bank,0,k_current_get(),k_current_get()),ZARC_OK);
    shared.writer=k_current_get();
    zassert_equal(zarc_zephyr_device_observe_begin(&device,&epoch),ZARC_OK);
    zassert_equal(zarc_zephyr_device_write(&device,42),ZARC_OK);
    zassert_equal(zarc_zephyr_device_observe_publish(&device,epoch,0),ZARC_UNAVAILABLE);
    zassert_equal(zarc_zephyr_device_read(&device,&snapshot),ZARC_UNAVAILABLE);
    zassert_equal(zarc_zephyr_device_observe_begin(&device,&epoch),ZARC_OK);
    zassert_equal(zarc_zephyr_device_observe_publish(&device,epoch,simulated_register),ZARC_OK);
    zassert_equal(zarc_zephyr_shared_write(&shared,123),ZARC_OK);
    k_thread_create(&intruder,intruder_stack,K_THREAD_STACK_SIZEOF(intruder_stack),
        conflicting_thread,NULL,NULL,NULL,K_PRIO_PREEMPT(0),0,K_NO_WAIT);
    zassert_equal(k_thread_join(&intruder,K_SECONDS(1)),0);
    zassert_equal(denied_write,ZARC_DENIED);
    zassert_equal(denied_publish,ZARC_DENIED);
    zassert_equal(denied_shared,ZARC_DENIED);
    zassert_equal(writes,1);
    zassert_equal(reader_result,ZARC_OK);
    zassert_equal(reader_snapshot.version,1);
    zassert_equal(reader_snapshot.value,42);
    zassert_equal(shared_reader_result,ZARC_OK);
    zassert_equal(reader_version,1);
    zassert_equal(reader_value,123);
    zassert_equal(zarc_zephyr_device_write(&device,43),ZARC_OK);
    zassert_equal(zarc_zephyr_device_read(&device,&snapshot),ZARC_UNAVAILABLE);
    zassert_equal(zarc_zephyr_device_observe_begin(&device,&epoch),ZARC_OK);
    /* Seed the boundary under the test's exclusive ownership. */
    device.snapshot.version=UINT64_MAX-1u;
    zassert_equal(zarc_zephyr_device_observe_publish(&device,epoch,43),ZARC_OK);
    zassert_equal(zarc_zephyr_device_read(&device,&snapshot),ZARC_OK);
    zassert_equal(snapshot.version,UINT64_MAX);
    zassert_equal(zarc_zephyr_device_observe_publish(&device,epoch,44),ZARC_UNAVAILABLE);
    zassert_equal(zarc_zephyr_device_read(&device,&snapshot),ZARC_UNAVAILABLE);
    zassert_equal(snapshot.version,UINT64_MAX);
    zassert_equal(zarc_resource_bank_stop(&bank),ZARC_OK);
}
/* Native mutex ordering and owner restrictions. Timing limits are selected
 * fixture allocations; no physical contention/WCET claim. */
static struct zarc_ranked_lock lower_lock,higher_lock;
ZTEST(rt006,test_ranked_native_mutex)
{
    struct zarc_lock_scope scope={0};
    const uint32_t wait=k_ms_to_ticks_ceil32(100),hold=k_ms_to_ticks_ceil32(100);
    zassert_equal(zarc_lock_scope_init(&scope),ZARC_OK);
    zassert_equal(zarc_ranked_lock_init(&lower_lock,1,wait,hold),ZARC_OK);
    zassert_equal(zarc_ranked_lock_init(&higher_lock,2,wait,hold),ZARC_OK);
    zassert_true(zarc_ranked_external_wait_allowed(&scope));
    zassert_equal(zarc_ranked_lock_take(&scope,&higher_lock),ZARC_OK);
    zassert_false(zarc_ranked_external_wait_allowed(&scope));
    zassert_equal(zarc_ranked_lock_take(&scope,&lower_lock),ZARC_CONFLICT);
    zassert_equal(zarc_ranked_lock_release(&scope,&higher_lock),ZARC_OK);
    zassert_equal(zarc_ranked_lock_take(&scope,&lower_lock),ZARC_OK);
    zassert_equal(zarc_ranked_lock_take(&scope,&higher_lock),ZARC_OK);
    zassert_equal(zarc_ranked_lock_release(&scope,&lower_lock),ZARC_CONFLICT);
    zassert_equal(zarc_ranked_lock_release(&scope,&higher_lock),ZARC_OK);
    zassert_equal(zarc_ranked_lock_release(&scope,&lower_lock),ZARC_OK);
    zassert_true(zarc_ranked_external_wait_allowed(&scope));
    zassert_equal(lower_lock.acquisitions,1);
    zassert_equal(higher_lock.acquisitions,2);
}
ZTEST_SUITE(rt006,NULL,NULL,NULL,NULL,NULL);
