/* SPDX-License-Identifier: MIT */
#ifndef ZARC_P01_JOURNAL_CODEC_H
#define ZARC_P01_JOURNAL_CODEC_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
enum { P01_JOURNAL_BYTES=32, P01_JOURNAL_SLOTS=64 };
struct p01_journal_record { uint32_t sequence,kind,code,value,tick,epoch; };
static inline void p01_journal_put32(uint8_t *p,uint32_t v)
{
    for (unsigned i=0;i<4;i++) p[i]=(uint8_t)(v>>(i*8u));
}
static inline uint32_t p01_journal_get32(const uint8_t *p)
{
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static inline uint32_t p01_journal_crc(const uint8_t *p,size_t n)
{
    uint32_t crc=UINT32_MAX;
    for (size_t i=0;i<n;i++) {
        crc^=p[i];
        for (unsigned b=0;b<8;b++) crc=(crc>>1)^((crc&1u)?UINT32_C(0xedb88320):0u);
    }
    return ~crc;
}
static inline bool p01_journal_blank(const uint8_t p[P01_JOURNAL_BYTES])
{
    for (size_t i=0;i<P01_JOURNAL_BYTES;i++) if (p[i]!=UINT8_MAX) return false;
    return true;
}
static inline bool p01_journal_encode(uint8_t p[P01_JOURNAL_BYTES],const struct p01_journal_record *r)
{
    if (!p||!r||!r->sequence||r->sequence>P01_JOURNAL_SLOTS||r->kind>3||!r->epoch) return false;
    const uint32_t fields[]={UINT32_C(0x314a5a50),r->sequence,r->kind,r->code,r->value,r->tick,r->epoch};
    for (size_t i=0;i<7;i++) p01_journal_put32(p+4*i,fields[i]);
    p01_journal_put32(p+28,p01_journal_crc(p,28));
    return true;
}
static inline bool p01_journal_decode(const uint8_t p[P01_JOURNAL_BYTES],struct p01_journal_record *r)
{
    if (!p||!r||p01_journal_get32(p)!=UINT32_C(0x314a5a50)||
        p01_journal_get32(p+28)!=p01_journal_crc(p,28)) return false;
    struct p01_journal_record v={p01_journal_get32(p+4),p01_journal_get32(p+8),
        p01_journal_get32(p+12),p01_journal_get32(p+16),p01_journal_get32(p+20),p01_journal_get32(p+24)};
    if (!v.sequence||v.sequence>P01_JOURNAL_SLOTS||v.kind>3||!v.epoch) return false;
    *r=v; return true;
}
#endif
