/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/can.h>
#include <zephyr/sys/printk.h>
#include <string.h>
CAN_MSGQ_DEFINE(rx,4);
int main(void)
{
    const struct device *dev=DEVICE_DT_GET(DT_CHOSEN(zephyr_canbus));
    const struct can_filter filter={.id=0x322,.mask=CAN_STD_ID_MASK};
    struct can_frame tx={.id=0x321,.dlc=4,.data={0x12,0x34,0x56,0x78}}, got;
    const uint8_t expected[]={0x34,0x56,0x78,0};
    if (!device_is_ready(dev) || can_set_mode(dev,CAN_MODE_NORMAL) ||
        can_add_rx_filter_msgq(dev,&rx,&filter)<0 || can_start(dev)) {
        printk("ZARC-SILKIT FAIL init\n"); return 1;
    }
    for (int i=0;i<20;i++) {
        int err=can_send(dev,&tx,K_MSEC(200),NULL,NULL);
        if (!err && !k_msgq_get(&rx,&got,K_MSEC(500))) {
            if (got.id==0x322 && got.dlc==4 && !memcmp(got.data,expected,4)) {
                printk("ZARC-SILKIT ECHO MATCHED\n"); return 0;
            }
            printk("ZARC-SILKIT FAIL payload\n"); return 1;
        }
        k_msleep(200);
    }
    printk("ZARC-SILKIT FAIL timeout\n");
    return 1;
}
