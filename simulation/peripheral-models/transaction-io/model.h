/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_TRANSACTION_IO_H
#define ZARC_TRANSACTION_IO_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
enum result { OK, LENGTH, MODE, BUSY, DISABLED, RANGE, SEQUENCE };
enum { FLASH_SIZE=8192, SECTOR=4096, PAGE=256 };
struct nor { uint8_t bytes[FLASH_SIZE], pending[PAGE]; size_t at,n; uint8_t op; bool wel,quad; };
static inline void nor_init(struct nor *f) { memset(f,0,sizeof(*f)); memset(f->bytes,255,FLASH_SIZE); }
static inline void nor_reset(struct nor *f) { f->op=0; f->wel=false; f->quad=false; }
static inline bool span(size_t at,size_t n) { return n && at<FLASH_SIZE && n<=FLASH_SIZE-at; }
/* Command/address phases use one lane. Width specifies the data phase. */
static inline enum result nor_cmd(struct nor *f,uint8_t op,size_t at,unsigned width,unsigned dummy,const uint8_t *tx,uint8_t *rx,size_t n)
{
    if (op==5) { if(width!=1||dummy||!rx||n!=1)return MODE; *rx=(f->op?1:0)|(f->wel?2:0); return OK; }
    if(f->op)return BUSY;
    switch(op) {
    case 6: case 4:
        if(width!=1||dummy||n)return MODE;
        f->wel=op==6;return OK;
    case 3: case 0x6b:
        if((op==3&&(width!=1||dummy))||(op==0x6b&&(!f->quad||width!=4||dummy!=8)))return MODE;
        if(!rx||!span(at,n))return RANGE;
        memcpy(rx,f->bytes+at,n);return OK;
    case 2: case 0x32:
        if(dummy||(op==2&&width!=1)||(op==0x32&&(!f->quad||width!=4)))return MODE;
        if(!f->wel)return DISABLED;
        if(!tx||!span(at,n)||at/PAGE!=(at+n-1)/PAGE)return RANGE;
        memcpy(f->pending,tx,n);f->at=at;f->n=n;f->op=op;return OK;
    case 0x20:
        if(width!=1||dummy||n)return MODE;
        if(!f->wel)return DISABLED;
        if(at>=FLASH_SIZE)return RANGE;
        f->at=at/SECTOR*SECTOR;f->op=op;return OK;
    default:return MODE;
    }
}
static inline enum result nor_tick(struct nor *f)
{
    if(!f->op)return SEQUENCE;
    if(f->op==0x20)memset(f->bytes+f->at,255,SECTOR);
    else for(size_t i=0;i<f->n;i++)f->bytes[f->at+i]&=f->pending[i];
    f->op=0;f->wel=false;return OK;
}
/* 16-bit stereo I2S, sample at each logical rising clock; the WS changes
 * one clock before the MSB, including the preceding channel's last bit. */
static inline enum result i2s(const uint8_t *ws,const uint8_t *sd,size_t n,uint16_t out[2])
{
    if(!ws||!sd||!out||n!=33)return LENGTH;
    uint16_t v[2]={0,0};
    for(size_t i=0;i<n;i++) {
        if(ws[i]!=(i>=16&&i<32)||sd[i]>1)return MODE;
        if(i)v[(i-1)/16]=(uint16_t)((v[(i-1)/16]<<1)|sd[i]);
    }
    memcpy(out,v,sizeof v);return OK;
}
/* Selected TDM profile: frame marker at first bit, four 16-bit MSB-first slots. */
static inline enum result tdm(const uint8_t *fs,const uint8_t *sd,size_t n,uint16_t out[4])
{
    if(!fs||!sd||!out||n!=64)return LENGTH;
    uint16_t v[4]={0};
    for(size_t i=0;i<n;i++) { if(fs[i]!=(i==0)||sd[i]>1)return MODE; v[i/16]=(uint16_t)((v[i/16]<<1)|sd[i]); }
    memcpy(out,v,sizeof v);return OK;
}
struct display { uint16_t pixels[16]; uint32_t sequence; };
/* Synthetic 4x4 RGB565 frame; atomic publish only on a complete next frame. */
static inline enum result present(struct display *d,uint32_t seq,const uint16_t *pixels,size_t w,size_t h,size_t n)
{
    if(!pixels||w!=4||h!=4||n!=16)return LENGTH;
    if(d->sequence==UINT32_MAX||seq!=d->sequence+1)return SEQUENCE;
    memcpy(d->pixels,pixels,sizeof d->pixels);d->sequence=seq;return OK;
}
#endif
