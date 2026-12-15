/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/drivers/dac.h>
#include <zephyr/drivers/pwm.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>

static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static const struct pwm_dt_spec pwm = PWM_DT_SPEC_GET(DT_ALIAS(pwm_led0));
static const struct device *const adc = DEVICE_DT_GET(DT_NODELABEL(adc1));
static const struct device *const dac = DEVICE_DT_GET(DT_NODELABEL(dac1));
static const struct device *const uart = DEVICE_DT_GET(DT_CHOSEN(zephyr_console));

/* Exactly four bounded decimal fields; no dynamic allocation or shell. */
static bool read_command(unsigned int out[4])
{
    unsigned int field = 0, value = 0, length = 0;
    bool digit = false;
    bool valid = true;

    for (;;) {
        unsigned char c;
        if (uart_poll_in(uart, &c)) {
            k_msleep(1);
            continue;
        }
        if (c == '\r') {
            continue;
        }
        if (c == '\n') {
            if (!valid || !digit || field != 3U) {
                return false;
            }
            out[field] = value;
            return true;
        }
        if (++length > 32U) {
            valid = false;
            continue;
        }
        if (!valid) {
            continue;
        }
        if (c >= '0' && c <= '9') {
            unsigned int next = value * 10U + (unsigned int)(c - '0');
            if (next > 10000U) {
                valid = false;
            } else {
                value = next;
                digit = true;
            }
        } else if (c == ' ' && digit && field < 3U) {
            out[field++] = value;
            value = 0;
            digit = false;
        } else {
            valid = false;
        }
    }
}

int main(void)
{
    const struct adc_channel_cfg adc_cfg = {
        .gain = ADC_GAIN_1, .reference = ADC_REF_INTERNAL,
        .acquisition_time = ADC_ACQ_TIME_DEFAULT, .channel_id = 15,
    };
    const struct dac_channel_cfg dac_cfg = {
        .channel_id = 1, .resolution = 12, .buffered = true,
    };
    uint16_t adc_value = 0;
    struct adc_sequence sample = {
        .channels = BIT(15), .buffer = &adc_value,
        .buffer_size = sizeof adc_value, .resolution = 16,
    };
    if (!device_is_ready(uart) || !gpio_is_ready_dt(&led) || !gpio_is_ready_dt(&button) ||
        !pwm_is_ready_dt(&pwm) || !device_is_ready(adc) || !device_is_ready(dac) ||
        gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE) ||
        gpio_pin_configure_dt(&button, GPIO_INPUT) || adc_channel_setup(adc, &adc_cfg) ||
        dac_channel_setup(dac, &dac_cfg)) {
        printk("ZARC-IO FAIL init\n");
        return 1;
    }
    printk("ZARC-IO READY\n");

    for (unsigned int sequence = 0; sequence < 16U; ++sequence) {
        unsigned int command[4];
        if (!read_command(command) || command[0] != sequence || command[1] > 4095U ||
            (command[2] != 0U && command[2] != 2500U &&
             command[2] != 5000U && command[2] != 7500U) ||
            command[3] < 10U || command[3] > 500U) {
            printk("ZARC-IO FAIL command\n");
            return 1;
        }
        int input = gpio_pin_get_dt(&button);
        if (input < 0 || adc_read(adc, &sample) || gpio_pin_set_dt(&led, input) ||
            dac_write_value(dac, 1, command[1]) ||
            pwm_set_dt(&pwm, PWM_MSEC(20), PWM_MSEC(20) / 10000U * command[2])) {
            printk("ZARC-IO FAIL driver\n");
            return 1;
        }
        uint32_t start = k_uptime_get_32();
        k_msleep(command[3]);
        uint32_t elapsed = k_uptime_get_32() - start;
        size_t unused = 0;
        int err = k_thread_stack_space_get(k_current_get(), &unused);
        if (err) {
            printk("ZARC-IO RESULT %u %d %u %u %u %u UNAVAILABLE %d\n",
                   sequence, input, (unsigned int)adc_value, command[1],
                   command[2], (unsigned int)elapsed, err);
        } else {
            printk("ZARC-IO RESULT %u %d %u %u %u %u UNUSED %u\n",
                   sequence, input, (unsigned int)adc_value, command[1],
                   command[2], (unsigned int)elapsed, (unsigned int)unused);
        }
    }
    for (;;) {
        k_msleep(100);
    }
}
