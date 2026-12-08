/* SPDX-License-Identifier: MIT */
#ifndef ZARC_P01_PROTOCOL_H
#define ZARC_P01_PROTOCOL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
enum { P01_FRONT=1, P01_REAR=2, P01_BODY=3, P01_POWER=4 };
enum { P01_SIZE=8, P01_PORT=42001 };
/* Private benign bench contract, not a normative automotive protocol.
 * No authentication, global time, or restart authority is inferred. */
static inline void p01_encode(uint8_t p[P01_SIZE], uint8_t role, uint32_t seq, uint8_t value)
{
    p[0]=0x5a; p[1]=1; p[2]=role; p[3]=value;
    p[4]=(uint8_t)(seq>>24); p[5]=(uint8_t)(seq>>16);
    p[6]=(uint8_t)(seq>>8); p[7]=(uint8_t)seq;
}
static inline bool p01_decode(const uint8_t *p, size_t n, uint8_t role,
                              uint32_t *seq, uint8_t *value)
{
    if (!p || !seq || !value || n!=P01_SIZE || role<P01_FRONT || role>P01_POWER ||
        p[0]!=0x5a || p[1]!=1 || p[2]!=role || p[3]>1) return false;
    uint32_t s=((uint32_t)p[4]<<24)|((uint32_t)p[5]<<16)|((uint32_t)p[6]<<8)|p[7];
    if (!s) return false;
    *seq=s; *value=p[3]; return true;
}
#endif
