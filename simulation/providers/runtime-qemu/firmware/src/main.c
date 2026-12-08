/* SPDX-License-Identifier: MIT */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include "grant_protocol.h"
int main(void) {
    const struct device *uart=DEVICE_DT_GET(DT_CHOSEN(zephyr_console));
    struct zarc_qg_state s={0}; uint8_t in[ZARC_QG_PACKET],out[ZARC_QG_PACKET];
    if (!device_is_ready(uart)) return 1;
    for (unsigned i=0;i<4;++i) uart_poll_out(uart,ZARC_QG_READY[i]);
    while (!s.stopped) {
        for (unsigned i=0;i<sizeof in;++i) {
            while (uart_poll_in(uart,&in[i])!=0) k_yield();
        }
        zarc_qg_apply(&s,in,out);
        for (unsigned i=0;i<sizeof out;++i) uart_poll_out(uart,out[i]);
    }
    return 0;
}
