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
        && o->quality<=ZARC_OBSERVATION_INVALID
        && o->origin<=ZARC_OBSERVATION_ORIGIN_MAX ? ZARC_OK:ZARC_INVALID;
}
/* Every append is capacity-checked before it writes, and a refused append leaves
 * the buffer and the length untouched. This is the single place the codec grows a
 * wire buffer; there is no unchecked append path left in this translation unit. */
void zarc_native_wire_reset(struct zarc_native_wire_writer *w,uint8_t *data,size_t capacity)
{
    if (!w) return;
    w->data=data; w->capacity=data?capacity:0u; w->length=0u;
}
static bool room(const struct zarc_native_wire_writer *w,size_t n)
{
    return w && w->data && n<=w->capacity-w->length;
}
enum zarc_result zarc_native_wire_append(struct zarc_native_wire_writer *w,const uint8_t *bytes,size_t n)
{
    if (!w) return ZARC_INVALID;
    if (!bytes && n) return ZARC_INVALID;
    if (!room(w,n)) return ZARC_FULL;
    for (size_t i=0;i<n;++i) w->data[w->length+i]=bytes[i];
    w->length+=n; return ZARC_OK;
}
enum zarc_result zarc_native_wire_append_byte(struct zarc_native_wire_writer *w,uint8_t byte)
{
    return zarc_native_wire_append(w,&byte,1u);
}
static size_t varint_length(uint32_t value)
{
    size_t n=1u;
    while (value>=0x80u) { value>>=7; ++n; }
    return n;
}
enum zarc_result zarc_native_wire_append_varint(struct zarc_native_wire_writer *w,uint32_t value)
{
    /* The exact encoded width is measured before anything is written, so a
     * refusal can never leave a partial varint in the buffer and an append that
     * fits is never refused merely because the worst case would not. */
    if (!w) return ZARC_INVALID;
    const size_t need=varint_length(value);
    if (!room(w,need)) return ZARC_FULL;
    do {
        uint8_t b=(uint8_t)(value&127u);
        value>>=7;
        if (value) b=(uint8_t)(b|128u);
        if (zarc_native_wire_append_byte(w,b)!=ZARC_OK) return ZARC_FULL;
    } while (value);
    return ZARC_OK;
}
enum zarc_result zarc_native_wire_append_field(struct zarc_native_wire_writer *w,uint8_t tag,uint32_t value)
{
    /* The tag and its varint are one indivisible append: a field that would
     * straddle the capacity is refused whole, never left as a lone tag byte. */
    if (!w) return ZARC_INVALID;
    if (!room(w,1u+varint_length(value))) return ZARC_FULL;
    if (zarc_native_wire_append_byte(w,tag)!=ZARC_OK) return ZARC_FULL;
    return zarc_native_wire_append_varint(w,value);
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
    uint8_t wire[ZARC_NATIVE_OBSERVATION_WIRE_MAX];
    struct zarc_native_wire_writer w;
    zarc_native_wire_reset(&w,wire,sizeof wire);
    const size_t len=name_length(o->producer);
    const uint32_t zigzag=(uint32_t)(o->value<0?-(int64_t)o->value*2-1:(int64_t)o->value*2);
    /* proto2 fields 1..8 in ascending tag order, matching the deterministic
     * serialisation the pinned upstream peer produces. */
    if (zarc_native_wire_append_field(&w,8u,o->version)!=ZARC_OK ||
        zarc_native_wire_append_byte(&w,18u)!=ZARC_OK ||
        zarc_native_wire_append_varint(&w,(uint32_t)len)!=ZARC_OK ||
        zarc_native_wire_append(&w,(const uint8_t *)o->producer,len)!=ZARC_OK ||
        zarc_native_wire_append_field(&w,24u,o->epoch)||
        zarc_native_wire_append_field(&w,32u,o->generation)||
        zarc_native_wire_append_field(&w,40u,o->tick)||
        zarc_native_wire_append_field(&w,48u,zigzag)||
        zarc_native_wire_append_field(&w,56u,o->quality)||
        zarc_native_wire_append_field(&w,64u,o->origin)) {
        /* Unreachable for a validated record; if the profile ever outgrows one
         * CAN FD frame this refuses instead of overflowing. */
        return ZARC_FULL;
    }
    if (w.length>cap) return ZARC_FULL;
    memcpy(p,wire,w.length); *written=w.length; return ZARC_OK;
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
        !expect(p,n,&i,48,&v)||!expect(p,n,&i,56,&o.quality)||!expect(p,n,&i,64,&o.origin)||
        i!=n) return ZARC_INVALID;
    o.value=(int32_t)((v&1u)?-((int64_t)(v>>1))-1:(int64_t)(v>>1));
    /* A record without a declared origin decodes as UNKNOWN: the field is
     * mandatory in this profile, so silence is never read as a measurement. */
    enum zarc_result valid=zarc_native_observation_validate(&o);
    if (valid==ZARC_OK) *out=o;
    return valid;
}
