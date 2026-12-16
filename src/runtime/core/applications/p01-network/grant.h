/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_P01_GRANT_H
#define ZARC_P01_GRANT_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
/* Application-time barrier only, separate from CPU clocks.
 * 16-byte request / response: magic, version, kind, output bits,
 * step, front minimum sequence, rear minimum sequence (big endian). */
enum { P01_GRANT_SIZE=16, P01_GRANT_REQUEST=1, P01_GRANT_ACK=2, P01_GRANT_MS=1000 };
static inline uint32_t p01_u32(const uint8_t *p)
{ return ((uint32_t)p[0]<<24)|((uint32_t)p[1]<<16)|((uint32_t)p[2]<<8)|p[3]; }
static inline bool p01_grant_valid(const uint8_t *p,size_t n,uint32_t previous,
    uint32_t front,uint32_t rear,int fv,int rv)
{
    return p&&n==P01_GRANT_SIZE&&p[0]==0x47&&p[1]==1&&p[2]==P01_GRANT_REQUEST&&
        p[3]<4&&previous<UINT32_MAX/P01_GRANT_MS&&p01_u32(p+4)==previous+1&&
        p01_u32(p+8)>0&&p01_u32(p+12)>0&&front>=p01_u32(p+8)&&rear>=p01_u32(p+12)&&
        fv==(p[3]&1)&&rv==((p[3]>>1)&1);
}
#endif
