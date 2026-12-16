/* SPDX-License-Identifier: Apache-2.0 */
/* Isolated virtual console fixture only: never drives actual actuators. */
#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include "session_protocol.h"
#include <string.h>
#include <errno.h>

#define VHL_SESSION_TIMEOUT_MS 5000u

int vhl_console_session(void)
{
    const struct device *uart = DEVICE_DT_GET(DT_CHOSEN(zephyr_console));
    struct vhl_service service;
    char line[VHL_SESSION_LINE_MAX];
    size_t count = 0;
    bool discarded = false, trailing_cr = false;
#if defined(ZARC_VHL_UART_MEASURE) && ZARC_VHL_UART_MEASURE
    /* Internal software observation only. The receiver start bit and
     * final wire response bit must be independently captured. Do not
     * count these parser-buffer metrics as hardware FIFO high water.
     * The selected measurement build emits records on the console and
     * therefore is not interchangeable with the noninstrumented image. */
    uint64_t ordinal=0,first_read_tick=0;
    size_t line_peak=0;
    bool frame_started=false;
#endif
    uint32_t last_sample_ms = k_uptime_get_32();
    if (!device_is_ready(uart) || !vhl_init(&service, VHL_ROLE_ID)) return 1;
    printk("ZARC-VHL SESSION READY role=%s\n", VHL_ROLE_NAME);
    for (;;) {
        const uint32_t now = k_uptime_get_32();
        if (service.armed && now - last_sample_ms >= VHL_SESSION_TIMEOUT_MS) {
            service.armed = false;
            printk("ZARC-VHL TIMEOUT role=%s seq=%u\n", VHL_ROLE_NAME,
                   (unsigned int)service.sequence);
        }
        unsigned char byte;
        const int poll_result=uart_poll_in(uart,&byte);
        if (poll_result==-1 || poll_result==-EBUSY) {
            k_sleep(K_MSEC(2));
            continue;
        }
        if (poll_result!=0) {
            service.armed=false;
            printk("ZARC-VHL UART FAIL role=%s status=%d\n",VHL_ROLE_NAME,poll_result);
            return 1;
        }
#if defined(ZARC_VHL_UART_MEASURE) && ZARC_VHL_UART_MEASURE
        if (!frame_started) {
            if (ordinal==UINT64_MAX) return 1;
            ++ordinal;
            first_read_tick=(uint64_t)k_uptime_ticks();
            line_peak=0;
            frame_started=true;
        }
#endif
        /* Accept LF or CRLF framing, not embedded carriage returns. */
        if (byte == '\r') {
            if (trailing_cr) discarded = true;
            trailing_cr = true;
            continue;
        }
        if (byte != '\n') {
            if (trailing_cr || byte < 32u || byte > 126u || count >= sizeof line - 1u)
                discarded = true;
            else if (!discarded) line[count++] = (char)byte;
#if defined(ZARC_VHL_UART_MEASURE) && ZARC_VHL_UART_MEASURE
            if (count>line_peak) line_peak=count;
#endif
            continue;
        }
        line[count] = '\0';
        if (!discarded && strcmp(line, "VHL STOP") == 0) {
            printk("ZARC-VHL SESSION STOP role=%s\n", VHL_ROLE_NAME);
            return 0;
        }
        struct vhl_sample sample;
        struct vhl_status status;
#if defined(ZARC_VHL_UART_MEASURE) && ZARC_VHL_UART_MEASURE
        const char *classification="REFUSED";
        uint64_t decision_tick=0;
#endif
        if (discarded || !vhl_parse_sample(line, &sample)) {
            service.armed = false;
#if defined(ZARC_VHL_UART_MEASURE) && ZARC_VHL_UART_MEASURE
            decision_tick=(uint64_t)k_uptime_ticks();
#endif
            printk("ZARC-VHL SAMPLE REJECT role=%s\n", VHL_ROLE_NAME);
        } else {
            const uint32_t started = k_cycle_get_32();
#if defined(ZARC_VHL_UART_MEASURE) && ZARC_VHL_UART_MEASURE
            const uint32_t previous_sequence=service.sequence;
#endif
            const bool accepted = vhl_step(&service, &sample, &status);
#if defined(ZARC_VHL_UART_MEASURE) && ZARC_VHL_UART_MEASURE
            decision_tick=(uint64_t)k_uptime_ticks();
            classification=accepted?"ADMITTED":sample.sequence && sample.sequence==previous_sequence?
                "DUPLICATE":sample.sequence && sample.sequence<previous_sequence?"REORDERED":"REFUSED";
#endif
            const uint32_t elapsed = k_cycle_get_32() - started;
            if (accepted) last_sample_ms = k_uptime_get_32();
            size_t stack_free = 0;
            if (k_thread_stack_space_get(k_current_get(), &stack_free) != 0) {
                printk("ZARC-VHL METRIC FAIL role=%s\n", VHL_ROLE_NAME);
                return 1;
            }
            printk("ZARC-VHL STATUS role=%s seq=%u mode=%u request=%u eligible=%u accepted=%u\n",
                   VHL_ROLE_NAME, (unsigned int)status.sequence, (unsigned int)status.mode,
                   (unsigned int)status.requested, (unsigned int)status.eligible,
                   (unsigned int)accepted);
            printk("ZARC-VHL METRIC role=%s seq=%u uptime_ms=%u elapsed_cycles=%u stack_free=%u\n",
                   VHL_ROLE_NAME, (unsigned int)status.sequence,
                   (unsigned int)k_uptime_get_32(), (unsigned int)elapsed,
                   (unsigned int)stack_free);
        }
#if defined(ZARC_VHL_UART_MEASURE) && ZARC_VHL_UART_MEASURE
        printk("ZARC-VHL UART-INTERNAL ordinal=%llu first_read_tick=%llu decision_tick=%llu outcome=%s parser_peak=%u\n",
            (unsigned long long)ordinal,(unsigned long long)first_read_tick,
            (unsigned long long)decision_tick,classification,(unsigned)line_peak);
        frame_started=false;
#endif
        count = 0;
        discarded = false;
        trailing_cr = false;
    }
}
