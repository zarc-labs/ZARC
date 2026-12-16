/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_DIAGNOSTIC_READONLY_H
#define ZARC_DIAGNOSTIC_READONLY_H
#include "zarc/diagnostic_journal.h"

/* Local selected read-only diagnostic contract. No transport, routing,
 * session establishment, actuator authority, or production UDS claim.
 * Caller must establish read authority independently. DID assignments are
 * private bench allocations; response is big-endian, versioned data.
 */
#define ZARC_P01_DID_COUNT UINT16_C(0xf100)
#define ZARC_P01_DID_LAST UINT16_C(0xf101)
#define ZARC_P01_DIAG_RESPONSE_MAX 33u

static inline void zarc_diag_be32(uint8_t *p,uint32_t v)
{
    for (unsigned i=0;i<4;i++) p[i]=(uint8_t)(v>>(24u-i*8u));
}
static inline size_t zarc_diag_negative(uint8_t sid,uint8_t reason,uint8_t *out)
{
    out[0]=0x7f; out[1]=sid; out[2]=reason; return 3;
}
/* Zero means invalid local arguments or insufficient capacity; no output
 * is published. Capacity must cover the maximum response even when the
 * selected response is shorter. Returns the exact response length. A read
 * failure may latch journal unavailability but never modifies the medium. */
static inline size_t zarc_diag_readonly_exchange(struct zarc_diag_journal *j,
    bool authorized,const uint8_t *request,size_t size,uint8_t *out,size_t capacity)
{
    if (!request||!size||size>65||!out||capacity<ZARC_P01_DIAG_RESPONSE_MAX)
        return 0;
    uint8_t sid=request[0];
    if (!authorized) return zarc_diag_negative(sid,0x33,out);
    if (sid!=0x22) return zarc_diag_negative(sid,0x11,out);
    if (size!=3) return zarc_diag_negative(sid,0x13,out);
    uint16_t did=(uint16_t)(((uint16_t)request[1]<<8)|request[2]);
    if (did!=ZARC_P01_DID_COUNT&&did!=ZARC_P01_DID_LAST)
        return zarc_diag_negative(sid,0x31,out);
    if (!j||!j->ready||j->next>j->backend.slots)
        return zarc_diag_negative(sid,0x22,out);
    uint8_t response[ZARC_P01_DIAG_RESPONSE_MAX]={0x62,request[1],request[2],1};
    size_t length=8;
    if (did==ZARC_P01_DID_COUNT) {
        zarc_diag_be32(response+4,j->next);
    } else {
        struct zarc_record r;
        if (!j->next||zarc_diag_read(j,j->next-1,&r)!=ZARC_DIAG_OK)
            return zarc_diag_negative(sid,0x22,out);
        response[4]=(uint8_t)r.kind;
        zarc_diag_be32(response+5,r.epoch);
        zarc_diag_be32(response+9,r.tick);
        zarc_diag_be32(response+13,r.service);
        zarc_diag_be32(response+17,r.code);
        zarc_diag_be32(response+21,r.value);
        zarc_diag_be32(response+25,(uint32_t)(r.sequence>>32));
        zarc_diag_be32(response+29,(uint32_t)r.sequence);
        length=33;
    }
    memcpy(out,response,length);
    return length;
}
#endif
