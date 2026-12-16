/* SPDX-License-Identifier: Apache-2.0 */
#include "grant_protocol.h"
#include <string.h>
static uint64_t get(const uint8_t *p,unsigned n) {
    uint64_t v=0; for (unsigned i=0;i<n;++i) v|=(uint64_t)p[i]<<(8*i); return v;
}
static int zero(const uint8_t *p,unsigned n) {
    for (unsigned i=0;i<n;++i) if (p[i]) return 0;
    return 1;
}
int zarc_qg_apply(struct zarc_qg_state *s,const uint8_t *in,uint8_t *out) {
    if (!s || !in || !out || in==out) return 0;
    const uint8_t *p=in+1;
    memcpy(out,in,ZARC_QG_PACKET);
    if (s->stopped) goto reject;
    switch (in[0]) {
    case 'C':
        if (s->id || !get(p,4) || !zero(p+4,36)) goto reject;
        s->id=(uint32_t)get(p,4); return 1;
    case 'G': {
        uint64_t t=get(p,8);
        if (!s->id || t<=s->time || !zero(p+8,32)) goto reject;
        s->time=t; return 1;
    }
    case 'M': {
        uint64_t epoch=get(p+4,8);
        if (!s->id || p[0]!=1 || !zero(p+1,3) || !epoch ||
            (s->epoch && epoch!=s->epoch) || !get(p+12,8) || get(p+12,8)!=s->time ||
            !get(p+20,8) || !get(p+28,4) || get(p+32,4)!=s->id) goto reject;
        s->epoch=epoch; s->seen=1; memcpy(s->retained,p,ZARC_QG_PAYLOAD); return 1;
    }
    case 'T':
        if (!s->seen || !zero(p,40)) goto reject;
        memcpy(out+1,s->retained,ZARC_QG_PAYLOAD);
        /* Selected native CAN echo transform: shift unsigned scalar by one byte. */
        out[37]=0; out[38]=s->retained[36]; out[39]=s->retained[37]; out[40]=s->retained[38];
        return 1;
    case 'O':
        if (!s->seen || !zero(p,40)) goto reject;
        memcpy(out+1,s->retained,ZARC_QG_PAYLOAD); return 1;
    case 'S':
        if (!zero(p,40)) goto reject;
        s->stopped=1; return 1;
    default: break;
    }
reject:
    memset(out,0,ZARC_QG_PACKET); out[0]='E'; return 0;
}
