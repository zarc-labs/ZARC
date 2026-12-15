/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/drivers/pwm.h>
#include <zephyr/sys/printk.h>

static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static const struct pwm_dt_spec output = PWM_DT_SPEC_GET(DT_ALIAS(pwm_led0));

int main(void)
{
    const struct device *adc = DEVICE_DT_GET(DT_NODELABEL(adc1));
    struct adc_channel_cfg cfg = {.gain=ADC_GAIN_1,.reference=ADC_REF_INTERNAL,
        .acquisition_time=ADC_ACQ_TIME_DEFAULT,.channel_id=15};
    uint16_t value = 0;
    struct adc_sequence sample = {.channels=BIT(15),.buffer=&value,
        .buffer_size=sizeof value,.resolution=16};
    if (!gpio_is_ready_dt(&led) || !gpio_is_ready_dt(&button) ||
        !pwm_is_ready_dt(&output) || !device_is_ready(adc) ||
        gpio_pin_configure_dt(&led,GPIO_OUTPUT_INACTIVE) ||
        gpio_pin_configure_dt(&button,GPIO_INPUT) ||
        adc_channel_setup(adc,&cfg)) {
        printk("ZARC-TWIN FAIL init\n"); return 1;
    }
    printk("ZARC-TWIN READY\n");
    int previous=-1;
    unsigned int seq=0;
    uint16_t previous_adc=0;
    k_msleep(200);
    for (;;) {
        int input=gpio_pin_get_dt(&button);
        if (input<0) { printk("ZARC-TWIN FAIL gpio\n"); return 1; }
        if (adc_read(adc,&sample)) { printk("ZARC-TWIN FAIL adc\n"); return 1; }
        const unsigned int tick=k_uptime_get_32();
        if (input!=previous) {
            unsigned int duty=input?50:0;
            if (gpio_pin_set_dt(&led,input) ||
                pwm_set_dt(&output,PWM_MSEC(20),input?PWM_MSEC(10):0)) {
                printk("ZARC-TWIN FAIL io\n"); return 1;
            }
            printk("ZARC-TWIN %u %u %d %d %u %u\n",
                   seq++,tick,input,input,value,duty);
            previous=input;
        } else if (value!=previous_adc) {
            /* Independent analog observation; do not imply a new output
             * command or alter the existing digital-transition sequence. */
            printk("ZARC-TWIN-ADC %u %u\n",tick,(unsigned)value);
        }
        previous_adc=value;
        k_msleep(10);
    }
}
