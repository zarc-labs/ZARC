/* SPDX-License-Identifier: Apache-2.0 */
#include <errno.h>
#include <zephyr/kernel.h>
#include <zephyr/drivers/dac.h>
#include <zephyr/sys/printk.h>

static const struct device *const dac = DEVICE_DT_GET(DT_NODELABEL(dac1));

int main(void)
{
    static const uint32_t values[] = {0, 2048, 4095};
    const struct dac_channel_cfg config = {
        .channel_id = 1, .resolution = 12, .buffered = true,
    };
    if (!device_is_ready(dac) || dac_channel_setup(dac, &config)) {
        printk("ZARC-DAC FAIL init\n");
        return 1;
    }
    printk("ZARC-DAC READY\n");
    for (unsigned int i = 0; i < ARRAY_SIZE(values); ++i) {
        k_msleep(200);
        if (dac_write_value(dac, 1, values[i])) {
            printk("ZARC-DAC FAIL write\n");
            return 1;
        }
        printk("ZARC-DAC %u %u\n", i, (unsigned int)values[i]);
    }
    k_msleep(200);
    if (dac_write_value(dac, 1, 4096) != -EINVAL) {
        printk("ZARC-DAC FAIL range\n");
        return 1;
    }
    printk("ZARC-DAC RANGE REJECTED\n");
    for (;;) {
        k_msleep(100);
    }
}
