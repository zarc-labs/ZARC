/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/pwm.h>
#include <zephyr/sys/printk.h>
int main(void)
{
    const struct pwm_dt_spec output = PWM_DT_SPEC_GET(DT_ALIAS(pwm_led0));
    if (!pwm_is_ready_dt(&output) || pwm_set_dt(&output,PWM_MSEC(20),PWM_MSEC(10))) {
        printk("ZARC-PWM FAIL\n"); return 1;
    }
    printk("ZARC-PWM READY 20ms 50pct\n");
    for (;;) { k_msleep(100); }
}
