/* SPDX-License-Identifier: Apache-2.0 */
#include "fabric.h"
#ifdef __ZEPHYR__
#include <zephyr/sys/printk.h>
#define OUT printk
#else
#include <stdio.h>
#define OUT printf
#endif
#define CHECK(x) do { if (!(x)) { OUT("FAIL line %d\n", __LINE__); return 1; } } while (0)
int main(void) {
    struct fabric f; init(&f);
    const uint8_t a[BLOCK]={1,2,3,4,5,6,7,8}, b[BLOCK]={8,7,6,5,4,3,2,1};
    uint8_t out[BLOCK];
    CHECK(dac_write(&f,4095)==OK && f.dac==4095);
    CHECK(dac_write(&f,4096)==RANGE && f.dac==4095);
    CHECK(set_power(&f,SLEEP)==OK && dac_write(&f,0)==OFF);
    CHECK(set_power(&f,ACTIVE)==OK && f.dac==4095);
    OUT("PASS analog-power\n");
    CHECK(nor_program(&f,0,a,BLOCK)==OK && !memcmp(f.nor,a,BLOCK));
    CHECK(nor_program(&f,0,b,BLOCK)==CONFLICT && !memcmp(f.nor,a,BLOCK));
    CHECK(nor_program(&f,15,a,BLOCK)==RANGE && nor_erase(&f,1)==RANGE);
    CHECK(nor_program(&f,SIZE_MAX,a,BLOCK)==RANGE);
    CHECK(block_write(&f,0,b,false)==OK && !memcmp(f.block,b,BLOCK));
    CHECK(block_write(&f,0,a,true)==FAULT && !memcmp(f.block,b,BLOCK));
    CHECK(block_write(&f,1,a,false)==RANGE);
    CHECK(set_power(&f,DOWN)==OK && f.dac==0 && !memcmp(f.nor,a,BLOCK));
    CHECK(!memcmp(f.block,b,BLOCK) && nor_erase(&f,0)==OFF);
    CHECK(set_power(&f,ACTIVE)==OK && nor_erase(&f,0)==OK);
    for (size_t i=0;i<PAGE;++i) CHECK(f.nor[i]==0xff);
    OUT("PASS storage-reset\n");
    memcpy(f.ram,a,BLOCK); f.mask=IRQ_DONE;
    CHECK(dma_submit(&f,0,16,BLOCK,false)==OK && f.ram[16]==0);
    CHECK(dma_submit(&f,0,16,BLOCK,false)==BUSY && set_power(&f,SLEEP)==BUSY);
    f.ram[0]=99;
    CHECK(dma_tick(&f)==OK && !memcmp(f.ram+16,a,BLOCK));
    CHECK(irq_pending(&f)==IRQ_DONE); irq_ack(&f,IRQ_DONE); CHECK(irq_pending(&f)==0);
    CHECK(dma_submit(&f,0,16,BLOCK,true)==OK && dma_tick(&f)==FAULT);
    CHECK(!memcmp(f.ram+16,a,BLOCK) && irq_pending(&f)==0);
    f.mask=IRQ_ERROR; CHECK(irq_pending(&f)==IRQ_ERROR); irq_ack(&f,IRQ_ERROR);
    CHECK(dma_submit(&f,0,SIZE_MAX,BLOCK,false)==RANGE && dma_tick(&f)==EMPTY);
    CHECK(dma_submit(&f,0,16,BLOCK,false)==OK); reset(&f);
    CHECK(dma_tick(&f)==EMPTY && f.ram[16]==0 && f.irq==0);
    CHECK(f.reset_aborted_dma==1);
    OUT("PASS dma-interrupt\n");
    uint16_t value=0xffff; f.sensor[0]=321;
    CHECK(assign(&f,0,0x21)==OK && assign(&f,1,0x21)==CONFLICT);
    CHECK(assign(&f,1,0x22)==OK && sensor_read(&f,0x21,&value)==OK && value==321);
    CHECK(sensor_read(&f,0x23,&value)==EMPTY && value==321);
    CHECK(assign(&f,0,0)==RANGE && assign(&f,2,0x23)==RANGE);
    OUT("PASS addressed-sensor\n");
    CHECK(frame_pop(&f,out)==EMPTY && frame_push(&f,a)==OK && frame_push(&f,b)==OK);
    CHECK(frame_push(&f,a)==FULL && f.lost==1);
    CHECK(frame_pop(&f,out)==OK && !memcmp(out,a,BLOCK));
    f.drop=true; CHECK(frame_push(&f,a)==FAULT && f.lost==2); f.drop=false;
    CHECK(frame_pop(&f,out)==OK && !memcmp(out,b,BLOCK));
    CHECK(frame_push(&f,a)==OK && frame_pop(&f,out)==OK && !memcmp(out,a,BLOCK));
    CHECK(frame_pop(&f,out)==EMPTY && frame_push(&f,b)==OK);
    reset(&f); CHECK(f.lost==0 && f.count==0);
    CHECK(f.prior_lost==2 && f.reset_discarded_frames==1 && f.reset_aborted_dma==1);
    CHECK(!f.accounting_saturated);
    OUT("PASS framed-stream\nZARC_IO_FABRIC_PASS\n"); return 0;
}
