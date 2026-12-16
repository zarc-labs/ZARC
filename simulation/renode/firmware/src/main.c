/* SPDX-License-Identifier: Apache-2.0 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/printk.h>

static bool decode_fixture(const uint8_t *bytes, size_t size, uint32_t *value)
{
    if (size != sizeof(*value)) {
        return false;
    }
    *value = sys_get_le32(bytes);
    return true;
}

int main(void)
{
    const uint32_t expected = 0x12345678U;
    uint8_t bytes[sizeof(expected)];
    uint32_t actual = 0U;

    printk("ZARC-SIL BOOT\n");
    sys_put_le32(expected, bytes);
    if (bytes[0] != 0x78U || bytes[1] != 0x56U ||
        bytes[2] != 0x34U || bytes[3] != 0x12U ||
        !decode_fixture(bytes, sizeof(bytes), &actual) || actual != expected) {
        printk("ZARC-SIL CODEC FAIL\n");
        return 1;
    }
    printk("ZARC-SIL CODEC ROUNDTRIP OK\n");
    if (decode_fixture(bytes, sizeof(bytes) - 1U, &actual)) {
        printk("ZARC-SIL LENGTH FAIL\n");
        return 1;
    }
    printk("ZARC-SIL TRUNCATED REJECTED\n");
    for (unsigned int i = 1U; i <= 3U; ++i) {
        k_sleep(K_MSEC(100));
        printk("ZARC-SIL WAKE %u\n", i);
    }
    printk("ZARC-SIL SMOKE DONE\n");
    return 0;
}
