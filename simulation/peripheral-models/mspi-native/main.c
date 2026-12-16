/* SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <string.h>
#include <zephyr/device.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/ztest.h>

enum { SECTOR = 4096, OFFSET = 250, COUNT = 40 };
static const struct device *const quad = DEVICE_DT_GET(DT_NODELABEL(flash_dummy0));
static const struct device *const octal = DEVICE_DT_GET(DT_NODELABEL(flash_dummy1));

static void read_exact(const struct device *dev, off_t at, const uint8_t expected[COUNT])
{
    uint8_t got[COUNT];
    zassert_equal(flash_read(dev, at, got, sizeof got), 0);
    zassert_mem_equal(got, expected, sizeof got);
}

ZTEST(mspi_native, test_quad_octal_isolation)
{
    uint8_t a[COUNT], b[COUNT], erased[COUNT];
    zassert_true(device_is_ready(quad));
    zassert_true(device_is_ready(octal));
    zassert_true(quad != octal);
    for (size_t i = 0; i < COUNT; i++) {
        a[i] = (uint8_t)(i ^ 0xa5U);
        b[i] = (uint8_t)(i ^ 0x5aU);
    }
    memset(erased, 0xff, sizeof erased);
    zassert_equal(flash_erase(quad, 0, 2 * SECTOR), 0);
    zassert_equal(flash_erase(octal, 0, 2 * SECTOR), 0);
    read_exact(quad, OFFSET, erased);
    read_exact(octal, OFFSET, erased);
    zassert_equal(flash_write(quad, OFFSET, a, COUNT), 0);
    zassert_equal(flash_write(octal, OFFSET, b, COUNT), 0);
    zassert_equal(flash_write(octal, SECTOR + OFFSET, a, COUNT), 0);
    read_exact(quad, OFFSET, a);
    read_exact(octal, OFFSET, b);
    read_exact(octal, SECTOR + OFFSET, a);
    zassert_not_equal(flash_erase(octal, 1, SECTOR), 0);
    read_exact(octal, OFFSET, b);
    zassert_equal(flash_erase(octal, 0, SECTOR), 0);
    read_exact(octal, OFFSET, erased);
    read_exact(octal, SECTOR + OFFSET, a);
    read_exact(quad, OFFSET, a);
    zassert_equal(flash_erase(quad, 0, SECTOR), 0);
    read_exact(quad, OFFSET, erased);
    read_exact(octal, SECTOR + OFFSET, a);
}

ZTEST_SUITE(mspi_native, NULL, NULL, NULL, NULL, NULL);
