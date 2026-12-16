/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_DIAGNOSTIC_HISTORY_CODEC_H
#define ZARC_DIAGNOSTIC_HISTORY_CODEC_H
#include "zarc/diagnostic_event.h"

/* Candidate canonical 40-byte record for storage providers, little endian.
 * Format and identity checks do not provide authentication, freshness,
 * rollback protection or atomicity; the storage provider owns those duties.
 * v1 is retained for reading/archival round trips; v2 adds the incomplete bit.
 * New captures use v2. An older reader must refuse v2 rather than reinterpret it. */
#define ZARC_DIAG_HISTORY_BYTES 40u
static inline void zarc_diag_put16(uint8_t *p,uint16_t n)
{
    p[0]=(uint8_t)n; p[1]=(uint8_t)(n>>8);
}
static inline void zarc_diag_put32(uint8_t *p,uint32_t n)
{
    for (unsigned i=0;i<4;++i) p[i]=(uint8_t)(n>>(8u*i));
}
static inline uint16_t zarc_diag_get16(const uint8_t *p)
{
    return (uint16_t)((uint16_t)p[0]|((uint16_t)p[1]<<8));
}
static inline uint32_t zarc_diag_get32(const uint8_t *p)
{
    uint32_t n=0;
    for (unsigned i=0;i<4;++i) n|=(uint32_t)p[i]<<(8u*i);
    return n;
}
static inline enum zarc_result zarc_diag_history_encode(
    const struct zarc_diag_history *h,const struct zarc_diag_policy *policy,
    uint32_t service,uint8_t *out,size_t len)
{
    /* The caller supplies the reviewed policy. Validating a history against the
     * policy embedded in that same history would check nothing, so encoding a
     * history that disagrees with the supplied policy is refused, as decode does. */
    if (!h || !policy || !service || !out || len!=ZARC_DIAG_HISTORY_BYTES ||
        !zarc_diag_history_valid(h,policy)) return ZARC_INVALID;
    out[0]='Z'; out[1]='D'; out[2]='H'; out[3]='R';
    zarc_diag_put32(out+4,service);
    zarc_diag_put32(out+8,h->version);
    zarc_diag_put32(out+12,h->frame_epoch);
    zarc_diag_put32(out+16,h->frame_ms);
    zarc_diag_put32(out+20,h->policy.stale_ms);
    zarc_diag_put16(out+24,h->policy.code);
    zarc_diag_put16(out+26,h->policy.fail_samples);
    zarc_diag_put16(out+28,h->policy.pass_samples);
    zarc_diag_put16(out+30,h->policy.aging_samples);
    zarc_diag_put16(out+32,h->occurrences);
    out[34]=(uint8_t)((h->stored?1u:0u)|(h->saturated?2u:0u)|
                      (h->policy.count_without_storage?4u:0u)|(h->incomplete?8u:0u));
    out[35]=0;
    zarc_diag_put32(out+36,(uint32_t)h->frame);
    return ZARC_OK;
}
static inline enum zarc_result zarc_diag_history_decode(
    const uint8_t *in,size_t len,uint32_t service,const struct zarc_diag_policy *policy,
    struct zarc_diag_history *out)
{
    if (!in || !out || !service || !zarc_diag_policy_valid(policy) ||
        len!=ZARC_DIAG_HISTORY_BYTES) return ZARC_INVALID;
    if (in[0]!='Z' || in[1]!='D' || in[2]!='H' || in[3]!='R' ||
        zarc_diag_get32(in+4)!=service || (in[34]&0xf0u) || in[35])
        return ZARC_INCOMPATIBLE;
    struct zarc_diag_history h={0};
    h.version=zarc_diag_get32(in+8); h.frame_epoch=zarc_diag_get32(in+12);
    h.frame_ms=zarc_diag_get32(in+16); h.policy.stale_ms=zarc_diag_get32(in+20);
    h.policy.code=zarc_diag_get16(in+24); h.policy.fail_samples=zarc_diag_get16(in+26);
    h.policy.pass_samples=zarc_diag_get16(in+28); h.policy.aging_samples=zarc_diag_get16(in+30);
    h.occurrences=zarc_diag_get16(in+32); h.stored=(in[34]&1u)!=0;
    h.saturated=(in[34]&2u)!=0; h.policy.count_without_storage=(in[34]&4u)!=0;
    h.incomplete=(in[34]&8u)!=0;
    const uint32_t bits=zarc_diag_get32(in+36);
    /* Convert two's complement without out-of-range unsigned-to-signed casts. */
    h.frame=bits<=INT32_MAX?(int32_t)bits:-1-(int32_t)(UINT32_MAX-bits);
    if (!zarc_diag_history_valid(&h,policy)) return ZARC_INCOMPATIBLE;
    *out=h;
    return ZARC_OK;
}
#endif
