/* SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <string.h>
#include <zephyr/device.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#define SECTOR 4096
#define BLOCK 256

/* Destructive only on the dedicated disposable virtual external NOR. */
static uint8_t a[BLOCK] __aligned(32);
static uint8_t b[BLOCK] __aligned(32);
static uint8_t actual[BLOCK] __aligned(32);

static int matches(const struct device *dev, off_t offset, const uint8_t *expected)
{
    return !flash_read(dev, offset, actual, sizeof actual) &&
           !memcmp(expected, actual, sizeof actual);
}

static int erased(const struct device *dev, off_t offset, size_t length)
{
    while (length) {
        const size_t count = length < sizeof actual ? length : sizeof actual;
        if (flash_read(dev, offset, actual, count)) return 0;
        for (size_t i = 0; i < count; ++i)
            if (actual[i] != 0xff) return 0;
        offset += (off_t)count;
        length -= count;
    }
    return 1;
}

int main(void)
{
    const struct device *dev = DEVICE_DT_GET(DT_ALIAS(spi_flash0));
    if (!device_is_ready(dev)) goto fail;
    size_t alignment = flash_get_write_block_size(dev);
    if (!alignment || BLOCK % alignment || SECTOR % alignment) goto fail;
    for (unsigned int i = 0; i < BLOCK; ++i) {
        a[i] = (uint8_t)(i ^ 0xa5);
        b[i] = (uint8_t)(i ^ 0x5a);
    }
    if (flash_erase(dev, 0, 2 * SECTOR) ||
        !erased(dev, 0, SECTOR) || !erased(dev, SECTOR, SECTOR) ||
        flash_write(dev, 0, a, BLOCK) ||
        flash_write(dev, SECTOR, b, BLOCK) ||
        !matches(dev, 0, a) || !matches(dev, SECTOR, b) ||
        !erased(dev, BLOCK, SECTOR - BLOCK) || !erased(dev, SECTOR + BLOCK, SECTOR - BLOCK) ||
        flash_erase(dev, 0, SECTOR) ||
        !erased(dev, 0, SECTOR) || !matches(dev, SECTOR, b) ||
        flash_erase(dev, SECTOR, SECTOR) || !erased(dev, SECTOR, SECTOR)) goto fail;
    printk("ZARC-QSPI ERASE PROGRAM READ ISOLATION PASS\n");
    return 0;
fail:
    printk("ZARC-QSPI FAIL\n");
    return 1;
}
