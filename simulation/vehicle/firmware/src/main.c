/* SPDX-License-Identifier: Apache-2.0 */
/* Isolated bench fixture: no vehicle actuation or road-going deployment. */
#include <zephyr/kernel.h>
#include <zephyr/drivers/can.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/pwm.h>
#include <zephyr/sys/printk.h>
#include <stdint.h>
#include <string.h>
#include "contract.h"

#define SENSOR_ID 0x321
#define ROUTED_ID 0x322
#define SENSOR 0
#define GATEWAY 1
#define BODY 2
#define OBSERVER 3
static const char *const roles[] = {"sensor", "gateway", "body", "observer"};
static const struct device *const bus = DEVICE_DT_GET(DT_CHOSEN(zephyr_canbus));
CAN_MSGQ_DEFINE(rx, 8);

static int fail(const char *reason)
{
    printk("ZARC-VEH FAIL %s %s\n", roles[ZARC_ROLE], reason);
    return 1;
}

static void record(unsigned int seq, unsigned int button, unsigned int duty)
{
    printk("ZARC-VEH %s %u %u %u %u\n", roles[ZARC_ROLE], seq,
           k_uptime_get_32(), button, duty);
}

static struct can_frame packet(uint8_t seq, uint8_t input)
{
    struct can_frame frame = {
        .id = SENSOR_ID, .dlc = 8, .flags = CAN_FRAME_FDF | CAN_FRAME_BRS,
        .data = {0x5a, 1, seq, input, 0x11, 0x22, 0x33, 0x44},
    };
    return frame;
}

static bool valid(const struct can_frame *frame, unsigned int seq, uint32_t id)
{
    return frame->id == id && frame->dlc == 8 &&
           (frame->flags & CAN_FRAME_FDF) &&
           zarc_fixture_payload_valid(frame->data, seq);
}

int main(void)
{
    const struct can_filter filter = {
        .id = ZARC_ROLE == GATEWAY ? SENSOR_ID : ROUTED_ID,
        .mask = CAN_STD_ID_MASK,
    };
    const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
    const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
    const struct pwm_dt_spec pwm = PWM_DT_SPEC_GET(DT_ALIAS(pwm_led0));

    if (!device_is_ready(bus) || can_set_mode(bus, CAN_MODE_FD) ||
        can_set_bitrate_data(bus, 2000000)) {
        return fail("can-init");
    }
    if (ZARC_ROLE != SENSOR && can_add_rx_filter_msgq(bus, &rx, &filter) < 0) {
        return fail("filter");
    }
    if (can_start(bus)) { return fail("can-start"); }
    if (ZARC_ROLE == SENSOR &&
        (!gpio_is_ready_dt(&button) || gpio_pin_configure_dt(&button, GPIO_INPUT))) {
        return fail("button");
    }
    if (ZARC_ROLE == BODY &&
        (!gpio_is_ready_dt(&led) || !pwm_is_ready_dt(&pwm) ||
         gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE))) {
        return fail("outputs");
    }
    printk("ZARC-VEH READY %s\n", roles[ZARC_ROLE]);
    if (ZARC_ROLE == SENSOR) {
        /* One deliberately malformed fixture message; gateway must reject it.
         * The bus is isolated in the Renode test. No physical transmission. */
        k_msleep(1000);
        struct can_frame malformed = packet(0, 0);
        malformed.data[0] = 0;
        if (can_send(bus, &malformed, K_MSEC(500), NULL, NULL)) {
            return fail("negative-send");
        }
        k_msleep(100);
        int previous = -1;
        unsigned int seq = 0;
        /* Match the receiver's finite fixture observation window. */
        uint32_t last_progress=k_uptime_get_32();
        while (seq < 3) {
            if ((uint32_t)(k_uptime_get_32()-last_progress)>=15000u)
                return fail("input-timeout");
            int input = gpio_pin_get_dt(&button);
            if (input < 0) { return fail("input"); }
            if (input != previous) {
                struct can_frame frame = packet((uint8_t)seq, (uint8_t)input);
                if (can_send(bus, &frame, K_MSEC(500), NULL, NULL)) {
                    return fail("sensor-send");
                }
                record(seq++, (unsigned int)input, 0);
                previous = input;
                last_progress=k_uptime_get_32();
            }
            k_msleep(10);
        }
    } else {
        unsigned int seq = 0;
        bool rejected = false;
        while (seq < 3) {
            struct can_frame frame;
            if (k_msgq_get(&rx, &frame, K_SECONDS(15))) { return fail("receive-timeout"); }
            if (!valid(&frame, seq, filter.id)) {
                if (ZARC_ROLE == GATEWAY && !rejected && seq == 0 &&
                    frame.id == SENSOR_ID && frame.dlc == 8 && frame.data[0] == 0) {
                    rejected = true;
                    printk("ZARC-VEH REJECT gateway malformed\n");
                    continue;
                }
                return fail("invalid-frame");
            }
            unsigned int input = frame.data[3];
            unsigned int duty = 0;
            if (ZARC_ROLE == GATEWAY) {
                if (!rejected) { return fail("missing-negative-case"); }
                frame.id = ROUTED_ID;
                if (can_send(bus, &frame, K_MSEC(500), NULL, NULL)) {
                    return fail("gateway-send");
                }
            } else if (ZARC_ROLE == BODY) {
                duty = zarc_fixture_duty(input, ZARC_DUTY);
                const int gpio_status=gpio_pin_set_dt(&led,input);
                const int pwm_status=pwm_set_dt(&pwm,PWM_MSEC(20),PWM_MSEC(20)*duty/100);
                if (gpio_status || pwm_status) {
                    /* Driver return codes are evidence of command completion,
                     * not physical output state. Attempt both bench outputs
                     * inactive without claiming atomicity or a safe state. */
                    printk("ZARC-VEH OUTPUT-FAIL gpio=%d pwm=%d\n",gpio_status,pwm_status);
                    const int gpio_cleanup=gpio_pin_set_dt(&led,0);
                    const int pwm_cleanup=pwm_set_dt(&pwm,PWM_MSEC(20),0);
                    if (gpio_cleanup || pwm_cleanup)
                        printk("ZARC-VEH CLEANUP-FAIL gpio=%d pwm=%d\n",gpio_cleanup,pwm_cleanup);
                    return fail("output");
                }
            }
            record(seq++, input, duty);
        }
    }
    printk("ZARC-VEH DONE %s\n", roles[ZARC_ROLE]);
    return 0;
}
