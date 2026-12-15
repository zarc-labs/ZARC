/* SPDX-License-Identifier: Apache-2.0 */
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
        /* Idle between requests is allowed. Once a packet begins, use one
         * finite fixture assembly window; never apply incomplete input. */
        int64_t deadline=0;
        for (unsigned i=0;i<sizeof in;++i) {
            for (;;) {
                if (i && k_uptime_get()>=deadline) return 1;
                int status=uart_poll_in(uart,&in[i]);
                if (status==0) break;
                if (status!=-1) return 1;
                k_yield();
            }
            if (!i) deadline=k_uptime_get()+30000;
        }
        zarc_qg_apply(&s,in,out);
        for (unsigned i=0;i<sizeof out;++i) uart_poll_out(uart,out[i]);
    }
    return 0;
}
