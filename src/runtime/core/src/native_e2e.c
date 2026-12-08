/* SPDX-License-Identifier: MIT */
#include "zarc/native_e2e.h"
#include <string.h>

#define HEADER 14u
#define TRAILER 4u
static uint32_t read32(const uint8_t *p)
{
    return ((uint32_t)p[0]<<24)|((uint32_t)p[1]<<16)|((uint32_t)p[2]<<8)|p[3];
}
static void write32(uint8_t *p,uint32_t value)
{
    for(unsigned i=0;i<4;i++) p[i]=(uint8_t)(value>>(24u-i*8u));
}
static uint32_t checksum(const uint8_t *p,size_t n)
{
    uint32_t value=UINT32_MAX;
    for(size_t i=0;i<n;i++){
        value^=p[i];
        for(unsigned bit=0;bit<8;bit++)
            value=(value>>1)^((value&1u)?UINT32_C(0xedb88320):0u);
    }
    return value^UINT32_MAX;
}
enum zarc_result zarc_e2e_init(struct zarc_e2e_receiver *receiver,uint32_t data_id,uint32_t epoch)
{
    if(!receiver||!epoch) return ZARC_INVALID;
    *receiver=(struct zarc_e2e_receiver){data_id,epoch,0};
    return ZARC_OK;
}
enum zarc_result zarc_e2e_restart(struct zarc_e2e_receiver *receiver,uint32_t epoch)
{
    if(!receiver||!receiver->epoch||epoch<=receiver->epoch) return ZARC_INVALID;
    receiver->epoch=epoch;
    receiver->sequence=0;
    return ZARC_OK;
}
enum zarc_result zarc_e2e_encode(uint32_t data_id,uint32_t epoch,uint32_t sequence,
    const uint8_t *payload,size_t length,uint8_t *wire,size_t capacity,size_t *written)
{
    if(!epoch||!sequence||!payload||!wire||!written||!length||length>ZARC_E2E_MAX_PAYLOAD)
        return ZARC_INVALID;
    const size_t total=HEADER+length+TRAILER;
    if(capacity<total) return ZARC_FULL;
    memmove(wire+HEADER,payload,length);
    write32(wire,data_id);write32(wire+4,epoch);write32(wire+8,sequence);
    wire[12]=(uint8_t)(length>>8);wire[13]=(uint8_t)length;
    write32(wire+HEADER+length,checksum(wire,HEADER+length));
    *written=total;
    return ZARC_OK;
}
enum zarc_result zarc_e2e_receive(struct zarc_e2e_receiver *receiver,
    const uint8_t *wire,size_t total,uint8_t *payload,size_t capacity,size_t *written)
{
    if(!receiver||!receiver->epoch||!wire||!payload||!written||
       total<HEADER+1u+TRAILER||total>ZARC_E2E_MAX_FRAME) return ZARC_INVALID;
    const size_t length=((size_t)wire[12]<<8)|wire[13];
    if(length!=total-HEADER-TRAILER||checksum(wire,total-TRAILER)!=read32(wire+total-TRAILER))
        return ZARC_INVALID;
    if(read32(wire)!=receiver->data_id||read32(wire+4)!=receiver->epoch)
        return ZARC_UNAVAILABLE;
    const uint32_t sequence=read32(wire+8);
    if(receiver->sequence==UINT32_MAX||sequence!=receiver->sequence+1u)
        return ZARC_CONFLICT;
    if(capacity<length) return ZARC_FULL;
    memmove(payload,wire+HEADER,length);
    receiver->sequence=sequence;
    *written=length;
    return ZARC_OK;
}
