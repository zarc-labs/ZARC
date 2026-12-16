/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/cbor_schema.h"
#include <string.h>

struct cursor { const uint8_t *wire; size_t size, pos, depth_limit; };

static bool head(struct cursor *c,uint8_t *major,uint64_t *value)
{
    if (c->pos==c->size) return false;
    const uint8_t first=c->wire[c->pos++];
    *major=first>>5;
    const unsigned info=first&31u;
    if (info<24u) { *value=info; return true; }
    if (info>27u) return false;
    const unsigned width=1u<<(info-24u);
    if (width>c->size-c->pos) return false;
    uint64_t n=0;
    for (unsigned i=0;i<width;++i) n=(n<<8)|c->wire[c->pos++];
    const uint64_t minimum=info==24u?24u:UINT64_C(1)<<(4u*width);
    /* 2/4/8-byte argument minima are 2^8, 2^16 and 2^32. */
    if (n<minimum) return false;
    *value=n; return true;
}

static bool utf8(const uint8_t *p,size_t n)
{
    size_t i=0;
    while (i<n) {
        const unsigned a=p[i++];
        if (a<0x80u) continue;
        unsigned rest;
        uint32_t v,min;
        if (a>=0xc2u && a<=0xdfu) { rest=1; v=a&31u; min=0x80u; }
        else if (a>=0xe0u && a<=0xefu) { rest=2; v=a&15u; min=0x800u; }
        else if (a>=0xf0u && a<=0xf4u) { rest=3; v=a&7u; min=0x10000u; }
        else return false;
        if (rest>n-i) return false;
        while (rest--) {
            const unsigned b=p[i++];
            if ((b&0xc0u)!=0x80u) return false;
            v=(v<<6)|(b&63u);
        }
        if (v<min || v>0x10ffffu || (v>=0xd800u && v<=0xdfffu)) return false;
    }
    return true;
}

static bool before(const uint8_t *a,size_t na,const uint8_t *b,size_t nb)
{
    const size_t common=na<nb?na:nb;
    const int comparison=memcmp(a,b,common);
    return comparison<0 || (comparison==0 && na<nb);
}

static bool valid_map_schema(const struct zarc_cbor_schema *s)
{
    if (s->field_count>ZARC_CBOR_MAX_FIELDS || s->max_count>s->field_count ||
        (s->field_count && !s->fields) || s->element) return false;
    size_t required=0;
    for (size_t i=0;i<s->field_count;++i) {
        const struct zarc_cbor_field *f=&s->fields[i];
        if (!f->name || !f->name_size || f->name_size>128u || !f->value ||
            !utf8((const uint8_t *)f->name,f->name_size)) return false;
        required+=f->required?1u:0u;
        for (size_t j=0;j<i;++j)
            if (f->name_size==s->fields[j].name_size &&
                !memcmp(f->name,s->fields[j].name,f->name_size)) return false;
    }
    return required<=s->max_count;
}

static bool integer_less(struct zarc_cbor_integer a,struct zarc_cbor_integer b)
{
    if (a.negative!=b.negative) return a.negative;
    return a.negative?a.argument>b.argument:a.argument<b.argument;
}

static bool integer_valid(const struct zarc_cbor_schema *s,uint8_t major,uint64_t argument)
{
    if (major>1u || (s->kind==ZARC_CBOR_UINT && major!=0u)) return false;
    if (!s->integer_bounds) return true;
    const struct zarc_cbor_integer value={argument,major==1u};
    return !integer_less(value,s->integer_bounds->minimum) &&
           !integer_less(s->integer_bounds->maximum,value);
}

/* Bound traversal of immutable trusted descriptors, including shared
 * subtrees. Active ancestors detect cycles; no dynamic allocation. */
static bool schema_valid(const struct zarc_cbor_schema *s,size_t depth,size_t limit,
    const struct zarc_cbor_schema **ancestors,size_t *visits)
{
    if (!s || depth>limit || *visits>=ZARC_CBOR_MAX_SCHEMA_VISITS) return false;
    ++*visits;
    for (size_t i=0;i<depth;++i) if (ancestors[i]==s) return false;
    ancestors[depth]=s;
    if (s->integer_bounds) {
        const struct zarc_cbor_integer_bounds *b=s->integer_bounds;
        if ((s->kind!=ZARC_CBOR_UINT && s->kind!=ZARC_CBOR_INT) ||
            (s->kind==ZARC_CBOR_UINT && (b->minimum.negative || b->maximum.negative)) ||
            integer_less(b->maximum,b->minimum)) return false;
    }
    switch (s->kind) {
    case ZARC_CBOR_UINT: case ZARC_CBOR_INT:
    case ZARC_CBOR_BOOL: case ZARC_CBOR_NULL:
        return !s->element && !s->fields && !s->field_count && !s->max_count;
    case ZARC_CBOR_BYTES: case ZARC_CBOR_TEXT:
        return !s->element && !s->fields && !s->field_count;
    case ZARC_CBOR_ARRAY:
        return !s->fields && !s->field_count &&
            schema_valid(s->element,depth+1u,limit,ancestors,visits);
    case ZARC_CBOR_MAP:
        if (!valid_map_schema(s)) return false;
        for (size_t i=0;i<s->field_count;++i)
            if (!schema_valid(s->fields[i].value,depth+1u,limit,ancestors,visits))
                return false;
        return true;
    default: return false;
    }
}

static bool visit(struct cursor *c,const struct zarc_cbor_schema *s,size_t depth)
{
    if (!s || depth>c->depth_limit) return false;
    /* Reject floating-point, tags, indefinite lengths and extended simple values. */
    if (c->pos==c->size) return false;
    const uint8_t first=c->wire[c->pos];
    if (s->kind==ZARC_CBOR_BOOL || s->kind==ZARC_CBOR_NULL) {
        const bool ok=s->kind==ZARC_CBOR_BOOL?(first==0xf4u || first==0xf5u):first==0xf6u;
        if (ok) ++c->pos;
        return ok;
    }
    uint8_t major=0;
    uint64_t count=0;
    if (!head(c,&major,&count)) return false;
    switch(s->kind) {
    case ZARC_CBOR_UINT:
    case ZARC_CBOR_INT: return integer_valid(s,major,count);
    case ZARC_CBOR_BYTES:
    case ZARC_CBOR_TEXT:
        if (major!=(s->kind==ZARC_CBOR_BYTES?2u:3u) ||
            count>s->max_count || count>c->size-c->pos) return false;
        if (major==3u && !utf8(c->wire+c->pos,(size_t)count)) return false;
        c->pos+=(size_t)count;
        return true;
    case ZARC_CBOR_ARRAY:
        if (major!=4u || !s->element || count>s->max_count ||
            count>c->size-c->pos || (count && depth==c->depth_limit)) return false;
        for (uint64_t i=0;i<count;++i)
            if (!visit(c,s->element,depth+1u)) return false;
        return true;
    case ZARC_CBOR_MAP: {
        if (major!=5u || count>s->max_count ||
            count>(c->size-c->pos)/2u || (count && depth==c->depth_limit)) return false;
        uint32_t seen=0;
        size_t prev=0,prev_len=0;
        for (uint64_t i=0;i<count;++i) {
            const size_t start=c->pos;
            uint8_t key_major=0;
            uint64_t len=0;
            if (!head(c,&key_major,&len) || key_major!=3u || !len ||
                len>128u || len>c->size-c->pos) return false;
            const uint8_t *key=c->wire+c->pos;
            c->pos+=(size_t)len;
            const size_t raw_len=c->pos-start;
            if (i && !before(c->wire+prev,prev_len,c->wire+start,raw_len)) return false;
            prev=start; prev_len=raw_len;
            size_t field=0;
            while (field<s->field_count) {
                const struct zarc_cbor_field *f=&s->fields[field];
                if (f->name_size==len && !memcmp(f->name,key,(size_t)len)) break;
                ++field;
            }
            if (field==s->field_count) return false; /* closed mandatory-field contract */
            const uint32_t bit=UINT32_C(1)<<field;
            if (seen&bit) return false;
            seen|=bit;
            if (!visit(c,s->fields[field].value,depth+1u)) return false;
        }
        for (size_t i=0;i<s->field_count;++i)
            if (s->fields[i].required && !(seen&(UINT32_C(1)<<i))) return false;
        return true;
    }
    default: return false;
    }
}

enum zarc_cbor_validation zarc_cbor_validate_detailed(const uint8_t *wire,size_t size,
    const struct zarc_cbor_schema *schema,struct zarc_cbor_limits limits)
{
    if (!wire || !size || !limits.max_encoded_bytes ||
        limits.max_encoded_bytes>ZARC_CBOR_MAX_BYTES ||
        size>limits.max_encoded_bytes || limits.max_depth>ZARC_CBOR_MAX_DEPTH)
        return ZARC_CBOR_INPUT_INVALID;
    const struct zarc_cbor_schema *ancestors[ZARC_CBOR_MAX_DEPTH+1u]={0};
    size_t visits=0;
    if (!schema_valid(schema,0,limits.max_depth,ancestors,&visits))
        return ZARC_CBOR_SCHEMA_INVALID;
    struct cursor c={wire,size,0,limits.max_depth};
    return visit(&c,schema,0) && c.pos==size?ZARC_CBOR_VALID:ZARC_CBOR_REPRESENTATION_INVALID;
}

enum zarc_result zarc_cbor_validate(const uint8_t *wire,size_t size,
    const struct zarc_cbor_schema *schema,struct zarc_cbor_limits limits)
{
    return zarc_cbor_validate_detailed(wire,size,schema,limits)==ZARC_CBOR_VALID?
        ZARC_OK:ZARC_INVALID;
}
