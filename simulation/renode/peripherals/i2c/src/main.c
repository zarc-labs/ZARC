/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/sys/printk.h>
#include <stdint.h>
int main(void)
{
    const struct device *dev = DEVICE_DT_GET(DT_NODELABEL(i2c1));
    uint8_t bytes[2] = {0};
    if (!device_is_ready(dev)) { printk("ZARC-I2C FAIL init\n"); return 1; }
    printk("ZARC-I2C READY\n");
    k_msleep(100);
    if (i2c_read(dev, bytes, sizeof bytes, 0x42) ||
        bytes[0] != 0x2a || bytes[1] != 0x95) {
        printk("ZARC-I2C FAIL data\n"); return 1;
    }
    printk("ZARC-I2C RESPONSE MATCHED\n");
    return 0;
}
