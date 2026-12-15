/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/sys/printk.h>
#include <string.h>
int main(void)
{
    const struct device *dev = DEVICE_DT_GET(DT_NODELABEL(spi1));
    struct spi_config cfg = {
        .frequency = 4000000, /* PLL1_Q=480 MHz; within native prescaler range. */ .operation = SPI_OP_MODE_MASTER | SPI_WORD_SET(8),
        .slave = 0,
        .cs = {.gpio = GPIO_DT_SPEC_GET_BY_IDX(DT_NODELABEL(spi1), cs_gpios, 0)},
    };
    uint8_t tx[] = {0x12, 0x34, 0x56}, rx[3] = {0};
    const uint8_t expected[] = {0xa1, 0xb2, 0xc3};
    struct spi_buf tb = {.buf=tx,.len=sizeof tx}, rb = {.buf=rx,.len=sizeof rx};
    struct spi_buf_set ts = {.buffers=&tb,.count=1}, rs = {.buffers=&rb,.count=1};
    if (!device_is_ready(dev)) { printk("ZARC-SPI FAIL device\n"); return 1; }
    int err = spi_transceive(dev,&cfg,&ts,&rs);
    if (err || memcmp(rx,expected,sizeof rx)) {
        printk("ZARC-SPI FAIL %d %02x %02x %02x\n",err,rx[0],rx[1],rx[2]);
        return 1;
    }
    printk("ZARC-SPI RESPONSE MATCHED\n");
    return 0;
}
