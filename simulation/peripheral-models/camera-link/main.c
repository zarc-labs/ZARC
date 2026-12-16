/* SPDX-License-Identifier: Apache-2.0 */
#include "model.h"
#ifdef __ZEPHYR__
#include <zephyr/sys/printk.h>
#define OUT printk
#else
#include <stdio.h>
#define OUT printf
#endif
#define CHECK(x) do { if(!(x)){OUT("FAIL %d\n",__LINE__);return 1;} } while(0)
int main(void)
{
    struct camera c={.vc=1};struct packet p={.vc=1,.type=0,.field=42};
    CHECK(camera_rx(&c,&p)==OK&&!c.valid);
    p.type=0x2a;p.field=WIDTH;p.length=WIDTH;
    for(unsigned r=0;r<HEIGHT;r++){for(unsigned i=0;i<WIDTH;i++)p.data[i]=(uint8_t)(r*WIDTH+i);CHECK(camera_rx(&c,&p)==OK);}
    p.type=1;p.field=42;p.length=0;CHECK(camera_rx(&c,&p)==OK&&c.valid&&c.image[31]==31);
    p.type=0;p.field=43;CHECK(camera_rx(&c,&p)==OK&&!c.valid);
    p.type=1;CHECK(camera_rx(&c,&p)==BAD&&!c.valid&&c.image[31]==31);
    p.type=0;CHECK(camera_rx(&c,&p)==OK);p.type=0x2a;p.length=WIDTH-1;p.field=WIDTH;CHECK(camera_rx(&c,&p)==BAD&&!c.open);
    p.vc=2;CHECK(camera_rx(&c,&p)==BAD);OUT("PASS camera\n");
    struct display d={0};p=(struct packet){.type=0x3e,.length=ROW_BYTES,.field=ROW_BYTES};
    CHECK(display_rx(&d,&p)==ORDER);p.type=1;p.length=0;CHECK(display_rx(&d,&p)==OK);
    p.type=0x3e;p.length=ROW_BYTES;p.field=ROW_BYTES;
    for(unsigned r=0;r<HEIGHT;r++){memset(p.data,(int)r,ROW_BYTES);CHECK(display_rx(&d,&p)==OK);}
    p.type=0x11;p.length=0;CHECK(display_rx(&d,&p)==OK&&d.valid&&d.image[95]==3);
    CHECK(display_rx(&d,&p)==ORDER&&!d.valid&&d.image[95]==3);
    p.type=1;CHECK(display_rx(&d,&p)==OK&&d.open);
    CHECK(display_rx(&d,&p)==ORDER&&!d.open&&!d.valid&&d.image[95]==3);
    CHECK(display_rx(&d,&p)==OK&&d.open);OUT("PASS display\n");
    struct link l={0};struct packet received={0};CHECK(link_send(&l,&p,true)==UNLOCKED);
    link_lock(&l);CHECK(link_read(&l,&received)==EMPTY);p.field=1;CHECK(link_send(&l,&p,true)==OK);p.field=2;CHECK(link_send(&l,&p,true)==OK);
    CHECK(link_read(&l,&received)==OK&&received.field==1);CHECK(link_read(&l,&received)==OK&&received.field==2);
    CHECK(link_send(&l,&p,false)==BAD&&!l.locked&&l.lost==1);link_lock(&l);
    CHECK(link_send(&l,&p,true)==OK&&link_advance(&l,11)==TIMEOUT&&!l.locked);
    CHECK(link_read(&l,&received)==UNLOCKED&&link_advance(&l,10)==ORDER);link_lock(&l);
    CHECK(link_send(&l,&p,true)==OK&&link_send(&l,&p,true)==OK&&link_send(&l,&p,true)==FULL&&!l.locked&&l.lost==3);
    CHECK(l.discarded==3&&!l.discarded_saturated);
    link_lock(&l);CHECK(link_send(&l,&p,true)==OK);
    link_lock(&l);CHECK(l.discarded==4&&link_read(&l,&received)==EMPTY);
    CHECK(link_send(&l,&p,true)==OK&&link_read(&l,&received)==OK&&received.field==2);
    OUT("PASS link\nZARC_CAMERA_LINK_PASS\n");return 0;
}
