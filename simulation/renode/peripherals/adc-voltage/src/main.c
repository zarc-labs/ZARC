/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/sys/printk.h>
static const struct device *adc = DEVICE_DT_GET(DT_NODELABEL(adc1));
int main(void)
{
    struct adc_channel_cfg cfg = {
        .gain=ADC_GAIN_1,.reference=ADC_REF_INTERNAL,
        .acquisition_time=ADC_ACQ_TIME_DEFAULT,.channel_id=15,
    };
    uint16_t value = 0;
    struct adc_sequence seq = {.channels=BIT(15),.buffer=&value,
        .buffer_size=sizeof value,.resolution=16};
    if (!device_is_ready(adc) || adc_channel_setup(adc,&cfg)) {
        printk("ZARC-ADC FAIL init\n"); return 1;
    }
    printk("ZARC-ADC READY\n");
    for (unsigned int i=0;i<3;i++) {
        k_msleep(200);
        int err = adc_read(adc,&seq);
        if (err) { printk("ZARC-ADC FAIL read %d\n",err); return 1; }
        printk("ZARC-ADC %u %u\n",i,value);
    }
    return 0;
}
