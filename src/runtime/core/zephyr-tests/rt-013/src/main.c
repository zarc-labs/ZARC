/* SPDX-License-Identifier: MIT */
#include <zephyr/ztest.h>
#include "zarc/zephyr_measured_ingress.h"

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
ZTEST_SUITE(rt013,NULL,NULL,NULL,NULL,NULL);
