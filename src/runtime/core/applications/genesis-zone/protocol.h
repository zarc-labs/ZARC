/* SPDX-License-Identifier: Apache-2.0 */
/* Virtual bench-only UDP exchange. Not an OAIF wire mapping or secure transport. */
#ifndef ZARC_GENESIS_PROTOCOL_H
#define ZARC_GENESIS_PROTOCOL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
enum { GENESIS_BYTES=12, GENESIS_ZONES=5, GENESIS_ZONE_PORT=42000,
       GENESIS_HPC_PORT=42001, GENESIS_SAMPLE=1, GENESIS_VALUE=2,
       GENESIS_LED=3, GENESIS_ACK=4 };
struct genesis_frame { uint8_t kind, zone, value; uint32_t sequence; };
static inline bool genesis_encode(uint8_t out[GENESIS_BYTES], const struct genesis_frame *f)
{
    if (!f || f->kind<GENESIS_SAMPLE || f->kind>GENESIS_ACK ||
        f->zone<1 || f->zone>GENESIS_ZONES || f->value>1 || !f->sequence)
        return false;
    out[0]='Z'; out[1]='G'; out[2]=1; out[3]=f->kind;
    out[4]=f->zone; out[5]=f->value; out[6]=0; out[7]=0;
    out[8]=(uint8_t)(f->sequence>>24); out[9]=(uint8_t)(f->sequence>>16);
    out[10]=(uint8_t)(f->sequence>>8); out[11]=(uint8_t)f->sequence;
    return true;
}
static inline bool genesis_decode(const uint8_t *in, size_t n, struct genesis_frame *f)
{
    if (!in || !f || n!=GENESIS_BYTES || in[0]!='Z' || in[1]!='G' ||
        in[2]!=1 || in[6] || in[7] || in[3]<GENESIS_SAMPLE ||
        in[3]>GENESIS_ACK || in[4]<1 || in[4]>GENESIS_ZONES || in[5]>1)
        return false;
    uint32_t seq=((uint32_t)in[8]<<24)|((uint32_t)in[9]<<16)|
                 ((uint32_t)in[10]<<8)|in[11];
    if (!seq) return false;
    *f=(struct genesis_frame){in[3],in[4],in[5],seq};
    return true;
}
#endif
