/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include "contract.h"
int main(void)
{
    const unsigned int inputs[]={0,1,0}, duties[]={50,25};
    for (unsigned int variant=0;variant<2;variant++) {
        uint8_t bad[]={0,1,0,0,0x11,0x22,0x33,0x44};
        if (zarc_fixture_payload_valid(bad,0)) {
            printk("ZARC-QEMU FAIL malformed\n"); return 1;
        }
        for (unsigned int i=0;i<3;i++) {
            uint8_t frame[]={0x5a,1,i,inputs[i],0x11,0x22,0x33,0x44};
            if (!zarc_fixture_payload_valid(frame,i)) {
                printk("ZARC-QEMU FAIL valid\n"); return 1;
            }
            printk("ZARC-QEMU %u %u %u %u\n",variant,i,inputs[i],
                   zarc_fixture_duty(inputs[i],duties[variant]));
        }
    }
    size_t unused=0;
    int err=k_thread_stack_space_get(k_current_get(),&unused);
    if (err) { printk("ZARC-QEMU STACK UNAVAILABLE %d\n",err); }
    else { printk("ZARC-QEMU STACK UNUSED %u\n",(unsigned int)unused); }
    printk("ZARC-QEMU DONE\n");
    return 0;
}
