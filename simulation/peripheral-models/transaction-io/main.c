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
    static struct nor f; nor_init(&f);
    const uint8_t a[2]={0x5a,0xa5};
    uint8_t b[2]={0}, sr=0;
    CHECK(nor_cmd(&f,2,0,1,0,a,0,2)==DISABLED);
    CHECK(nor_cmd(&f,6,0,1,0,0,0,0)==OK);
    CHECK(nor_cmd(&f,0x32,0,4,0,a,0,2)==MODE); f.quad=true;
    CHECK(nor_cmd(&f,0x32,255,4,0,a,0,2)==RANGE);
    CHECK(nor_cmd(&f,0x32,0,4,0,a,0,2)==OK && f.bytes[0]==255);
    CHECK(nor_cmd(&f,5,0,1,0,0,&sr,1)==OK && sr==3);
    CHECK(nor_cmd(&f,3,0,1,0,0,b,2)==BUSY && nor_tick(&f)==OK);
    CHECK(nor_cmd(&f,5,0,1,0,0,&sr,1)==OK && sr==0);
    CHECK(nor_cmd(&f,0x6b,0,4,7,0,b,2)==MODE);
    CHECK(nor_cmd(&f,0x6b,0,4,8,0,b,2)==OK && !memcmp(a,b,2));
    CHECK(nor_cmd(&f,6,0,1,0,0,0,0)==OK && nor_cmd(&f,0x20,1,1,0,0,0,0)==OK);
    nor_reset(&f); CHECK(nor_tick(&f)==SEQUENCE && f.bytes[0]==a[0]);
    CHECK(nor_cmd(&f,6,0,1,0,0,0,0)==OK && nor_cmd(&f,0x20,1,1,0,0,0,0)==OK && nor_tick(&f)==OK);
    CHECK(f.bytes[0]==255 && f.bytes[SECTOR]==255);
    CHECK(nor_cmd(&f,3,SIZE_MAX,1,0,0,b,2)==RANGE);
    OUT("PASS serial-nor\n");
    uint8_t ws[33]={0},sd[64]={0},fs[64]={0};uint16_t values[4]={0};
    const uint16_t words[4]={0xa501,0x00ff,0xffff,0x1234};
    for(size_t i=0;i<33;i++)ws[i]=(i>=16&&i<32);
    for(size_t i=0;i<32;i++)sd[i+1]=(words[i/16]>>(15-i%16))&1;
    CHECK(i2s(ws,sd,33,values)==OK&&!memcmp(values,words,4));
    ws[16]=0;CHECK(i2s(ws,sd,33,values)==MODE&&!memcmp(values,words,4));
    fs[0]=1;for(size_t i=0;i<64;i++)sd[i]=(words[i/16]>>(15-i%16))&1;
    CHECK(tdm(fs,sd,64,values)==OK&&!memcmp(values,words,sizeof words));
    fs[1]=1;CHECK(tdm(fs,sd,64,values)==MODE&&!memcmp(values,words,sizeof words));
    CHECK(tdm(fs,sd,63,values)==LENGTH);OUT("PASS audio\n");
    struct display d={0};uint16_t pixels[16]={0};pixels[15]=0xf800;
    CHECK(present(&d,1,pixels,4,4,16)==OK&&d.pixels[15]==0xf800);
    pixels[15]=0;CHECK(present(&d,3,pixels,4,4,16)==SEQUENCE&&d.pixels[15]==0xf800);
    CHECK(present(&d,2,pixels,4,4,15)==LENGTH&&d.sequence==1);
    CHECK(present(&d,2,pixels,4,4,16)==OK&&d.pixels[15]==0);
    OUT("PASS pixels\nZARC_TRANSACTION_IO_PASS\n");return 0;
}
