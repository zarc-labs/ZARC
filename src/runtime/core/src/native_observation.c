/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/native_observation.h"
#include <string.h>
static size_t name_length(const char *p)
{
    size_t i=0;
    for (;i<33 && p[i];++i) {
        char c=p[i];
        if (!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-')) return 0;
    }
    return i<=32?i:0;
}
enum zarc_result zarc_native_observation_validate(const struct zarc_native_observation *o)
{
    if (!o) return ZARC_INVALID;
    if (o->version!=1) return ZARC_INCOMPATIBLE;
    return name_length(o->producer) && o->epoch
        && o->quality<=ZARC_OBSERVATION_INVALID ? ZARC_OK:ZARC_INVALID;
}
static void put(uint8_t *p,size_t *n,uint32_t value)
{
    do { uint8_t b=(uint8_t)(value&127u); value>>=7; p[(*n)++]=(uint8_t)(b|(value?128u:0u)); } while(value);
}
static void field(uint8_t *p,size_t *n,uint8_t tag,uint32_t value)
{
    p[(*n)++]=tag; put(p,n,value);
}
static bool take(const uint8_t *p,size_t n,size_t *i,uint32_t *value)
{
    uint32_t v=0;
    for (unsigned j=0;j<5;++j) {
        if (*i==n) return false;
        uint8_t b=p[(*i)++];
        if (j==4 && b>15) return false;
        v|=(uint32_t)(b&127u)<<(7*j);
        if (!(b&128u)) { if (j && !b) return false; *value=v; return true; }
    }
    return false;
}
static bool expect(const uint8_t *p,size_t n,size_t *i,uint8_t tag,uint32_t *value)
{
    return *i<n && p[(*i)++]==tag && take(p,n,i,value);
}
enum zarc_result zarc_native_observation_encode(const struct zarc_native_observation *o,uint8_t *p,size_t cap,size_t *written)
{
    if (!p || !written) return ZARC_INVALID;
    enum zarc_result valid=zarc_native_observation_validate(o);
    if (valid!=ZARC_OK) return valid;
    uint8_t wire[72]; size_t n=0, len=name_length(o->producer);
    field(wire,&n,8,o->version);
    wire[n++]=18; wire[n++]=(uint8_t)len; memcpy(wire+n,o->producer,len); n+=len;
    field(wire,&n,24,o->epoch); field(wire,&n,32,o->generation); field(wire,&n,40,o->tick);
    uint32_t zigzag=(uint32_t)(o->value<0?-(int64_t)o->value*2-1:(int64_t)o->value*2);
    field(wire,&n,48,zigzag); field(wire,&n,56,o->quality);
    if (cap<n) return ZARC_FULL;
    memcpy(p,wire,n); *written=n; return ZARC_OK;
}
enum zarc_result zarc_native_observation_decode(const uint8_t *p,size_t n,struct zarc_native_observation *out)
{
    if (!p || !out || !n || n>ZARC_NATIVE_OBSERVATION_MAX) return ZARC_INVALID;
    struct zarc_native_observation o={0}; size_t i=0; uint32_t len=0,v=0;
    if (!expect(p,n,&i,8,&o.version)) return ZARC_INVALID;
    if (o.version!=1) return ZARC_INCOMPATIBLE;
    if (!expect(p,n,&i,18,&len) || !len || len>32 || len>n-i || memchr(p+i,0,len)) return ZARC_INVALID;
    memcpy(o.producer,p+i,len); i+=len;
    if (!expect(p,n,&i,24,&o.epoch)||!expect(p,n,&i,32,&o.generation)||!expect(p,n,&i,40,&o.tick)||
        !expect(p,n,&i,48,&v)||!expect(p,n,&i,56,&o.quality)||i!=n) return ZARC_INVALID;
    o.value=(int32_t)((v&1u)?-((int64_t)(v>>1))-1:(int64_t)(v>>1));
    enum zarc_result valid=zarc_native_observation_validate(&o);
    if (valid==ZARC_OK) *out=o;
    return valid;
}
