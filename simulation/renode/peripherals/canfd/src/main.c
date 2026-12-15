/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/can.h>
#include <zephyr/sys/printk.h>
#include <string.h>
CAN_MSGQ_DEFINE(rx, 4);
int main(void)
{
    const struct device *dev = DEVICE_DT_GET(DT_CHOSEN(zephyr_canbus));
    const struct can_filter filter = {.id=0x321,.mask=CAN_STD_ID_MASK};
    struct can_frame tx = {.id=0x321,.dlc=15,.flags=CAN_FRAME_FDF | CAN_FRAME_BRS};
    struct can_frame got;
    if (!device_is_ready(dev) || can_set_mode(dev,CAN_MODE_LOOPBACK | CAN_MODE_FD) ||
        can_set_bitrate_data(dev,2000000) || can_add_rx_filter_msgq(dev,&rx,&filter)<0 ||
        can_start(dev)) { printk("ZARC-CANFD FAIL init\n"); return 1; }
    for (unsigned int i=0;i<64;i++) { tx.data[i]=(uint8_t)(i ^ 0x5a); }
    if (can_send(dev,&tx,K_SECONDS(1),NULL,NULL) ||
        k_msgq_get(&rx,&got,K_SECONDS(1)) || got.id!=tx.id || got.dlc!=15 ||
        !(got.flags & CAN_FRAME_FDF) || memcmp(got.data,tx.data,64)) {
        printk("ZARC-CANFD FAIL payload\n"); return 1;
    }
    printk("ZARC-CANFD 64 BYTE ROUNDTRIP OK\n");
    return 0;
}
