/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/ztest.h>
#include "zarc/zephyr_measured_ingress.h"
#include "zarc/zephyr_bounded_isr.h"

ZARC_CRITICAL_INGRESS_DEFINE(nominal,6,5);
ZARC_CRITICAL_INGRESS_DEFINE(saturation,3,2);
ZARC_CRITICAL_INGRESS_DEFINE(bypass,3,2);
static struct zarc_measured_ingress nominal_measurement,saturation_measurement,bypass_measurement;

ZTEST(rt013,test_nominal_peak_persists)
{
    struct zarc_ingress_occupancy metrics;
    struct zarc_ingress_message message;
    uint8_t payload=7;
    zassert_equal(zarc_measured_ingress_init(&nominal_measurement,&nominal,1),ZARC_OK);
    for (uint32_t n=1;n<=3;++n)
        zassert_equal(zarc_measured_ingress_submit(&nominal_measurement,n,&payload,1),ZARC_OK);
    for (uint32_t n=1;n<=3;++n) {
        zassert_equal(zarc_measured_ingress_take(&nominal_measurement,&message),ZARC_OK);
        zassert_equal(message.sequence,n);
    }
    zassert_equal(zarc_measured_ingress_read(&nominal_measurement,&metrics),ZARC_OK);
    zassert_true(metrics.valid);
    zassert_equal(metrics.epoch,1);
    zassert_equal(metrics.capacity,5);
    zassert_equal(metrics.current,0);
    zassert_equal(metrics.peak,3);
    zassert_equal(metrics.accepted,3);
    zassert_equal(metrics.consumed,3);
    zassert_equal(metrics.refused,0);
}
ZTEST(rt013,test_saturation_is_separate)
{
    struct zarc_ingress_occupancy metrics;
    struct zarc_ingress_message message;
    uint8_t payload=1;
    zassert_equal(zarc_measured_ingress_init(&saturation_measurement,&saturation,2),ZARC_OK);
    zassert_equal(zarc_measured_ingress_submit(&saturation_measurement,1,&payload,1),ZARC_OK);
    zassert_equal(zarc_measured_ingress_submit(&saturation_measurement,2,&payload,1),ZARC_OK);
    zassert_equal(zarc_measured_ingress_submit(&saturation_measurement,3,&payload,1),ZARC_FULL);
    for (unsigned n=0;n<2;++n)
        zassert_equal(zarc_measured_ingress_take(&saturation_measurement,&message),ZARC_OK);
    zassert_equal(zarc_measured_ingress_read(&saturation_measurement,&metrics),ZARC_OK);
    zassert_equal(metrics.capacity,2);
    zassert_equal(metrics.peak,2);
    zassert_equal(metrics.refused,1);
    zassert_equal(metrics.current,0);
}
ZTEST(rt013,test_detectable_bypass_latches)
{
    struct zarc_ingress_occupancy metrics;
    struct zarc_ingress_message message;
    uint8_t payload=1;
    zassert_equal(zarc_measured_ingress_init(&bypass_measurement,&bypass,3),ZARC_OK);
    zassert_equal(zarc_zephyr_ingress_submit(&bypass,1,&payload,1),ZARC_OK);
    zassert_equal(zarc_measured_ingress_read(&bypass_measurement,&metrics),ZARC_UNAVAILABLE);
    zassert_false(metrics.valid);
    zassert_equal(zarc_zephyr_ingress_take(&bypass,&message),ZARC_OK);
    zassert_equal(zarc_measured_ingress_read(&bypass_measurement,&metrics),ZARC_UNAVAILABLE);
    zassert_false(metrics.valid);
}
static struct zarc_isr_ingress irq_ingress;
K_MSGQ_DEFINE(irq_items,sizeof(struct zarc_isr_item),2,8);
K_SEM_DEFINE(irq_done,0,1);
static enum zarc_result irq_begin,irq_first,irq_second,irq_third,irq_end;
static void irq_fixture_handler(struct k_timer *timer)
{
    ARG_UNUSED(timer);
    irq_begin=zarc_isr_begin(&irq_ingress);
    irq_first=zarc_isr_offer(&irq_ingress,11);
    irq_second=zarc_isr_offer(&irq_ingress,12);
    irq_third=zarc_isr_offer(&irq_ingress,13);
    irq_end=zarc_isr_end(&irq_ingress);
    k_sem_give(&irq_done);
}
K_TIMER_DEFINE(irq_fixture_timer,irq_fixture_handler,NULL);
ZTEST(rt013,test_native_isr_ingress)
{
    struct zarc_isr_item item;
    struct zarc_isr_report report={0};
    zassert_equal(zarc_isr_bind(&irq_ingress,&irq_items,k_current_get(),
        2,k_ms_to_ticks_ceil32(100)),ZARC_OK);
    zassert_equal(zarc_isr_begin(&irq_ingress),ZARC_DENIED);
    k_timer_start(&irq_fixture_timer,K_MSEC(10),K_NO_WAIT);
    zassert_equal(k_sem_take(&irq_done,K_SECONDS(1)),0);
    k_timer_stop(&irq_fixture_timer);
    zassert_equal(irq_begin,ZARC_OK);
    zassert_equal(irq_first,ZARC_OK);
    zassert_equal(irq_second,ZARC_OK);
    zassert_equal(irq_third,ZARC_EXPIRED);
    zassert_equal(irq_end,ZARC_UNAVAILABLE);
    zassert_equal(zarc_isr_take(&irq_ingress,&item),ZARC_OK);
    zassert_equal(item.value,11);
    zassert_equal(zarc_isr_take(&irq_ingress,&item),ZARC_OK);
    zassert_equal(item.value,12);
    zassert_equal(zarc_isr_take(&irq_ingress,&item),ZARC_UNAVAILABLE);
    zassert_equal(zarc_isr_snapshot(&irq_ingress,&report),ZARC_OK);
    zassert_true(report.fault);
    zassert_equal(report.offered,3);
    zassert_equal(report.accepted,2);
    zassert_equal(report.refused,1);
}
ZTEST_SUITE(rt013,NULL,NULL,NULL,NULL,NULL);
