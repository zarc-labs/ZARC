/* SPDX-License-Identifier: MIT */
#include "zarc/native_observation.h"
#include "zarc/cbor_schema.h"
#include <assert.h>
#include <string.h>
static void test_cbor_schema(void) {
    const struct zarc_cbor_schema number={.kind=ZARC_CBOR_UINT};
    const struct zarc_cbor_schema inner={.kind=ZARC_CBOR_ARRAY,.max_count=2,.element=&number};
    const struct zarc_cbor_schema outer={.kind=ZARC_CBOR_ARRAY,.max_count=2,.element=&inner};
    const struct zarc_cbor_schema flag={.kind=ZARC_CBOR_BOOL};
    const struct zarc_cbor_field fields[]={{"a",1,&outer,true},{"b",1,&flag,false}};
    const struct zarc_cbor_schema map={.kind=ZARC_CBOR_MAP,.max_count=2,.fields=fields,.field_count=2};
    const uint8_t good[]={0xa2,0x61,'a',0x82,0x82,0x01,0x02,0x82,0x03,0x04,0x61,'b',0xf5};
    const struct zarc_cbor_limits limits={sizeof good,3};
    assert(zarc_cbor_validate(good,sizeof good,&map,limits)==ZARC_OK);
    assert(zarc_cbor_validate(good,sizeof good,&map,(struct zarc_cbor_limits){sizeof good-1,3})==ZARC_INVALID);
    assert(zarc_cbor_validate(good,sizeof good,&map,(struct zarc_cbor_limits){sizeof good,2})==ZARC_INVALID);
    for (size_t i=0;i<sizeof good;++i)
        assert(zarc_cbor_validate(good,i,&map,limits)==ZARC_INVALID);
    uint8_t bad[sizeof good];
    memcpy(bad,good,sizeof good); bad[0]=0xa3;
    assert(zarc_cbor_validate(bad,sizeof bad,&map,limits)==ZARC_INVALID);
    memcpy(bad,good,sizeof good); bad[3]=0x83;
    assert(zarc_cbor_validate(bad,sizeof bad,&map,limits)==ZARC_INVALID);
    memcpy(bad,good,sizeof good); bad[4]=0x83;
    assert(zarc_cbor_validate(bad,sizeof bad,&map,limits)==ZARC_INVALID);
    memcpy(bad,good,sizeof good); bad[11]='c';
    assert(zarc_cbor_validate(bad,sizeof bad,&map,limits)==ZARC_INVALID);
    memcpy(bad,good,sizeof good); bad[11]='a';
    assert(zarc_cbor_validate(bad,sizeof bad,&map,limits)==ZARC_INVALID);
    const uint8_t missing[]={0xa1,0x61,'b',0xf5};
    assert(zarc_cbor_validate(missing,sizeof missing,&map,limits)==ZARC_INVALID);
    const uint8_t min[]={0x19,0x01,0x00};
    const uint8_t nonminimal[]={0x19,0x00,0xff};
    assert(zarc_cbor_validate(min,sizeof min,&number,limits)==ZARC_OK);
    assert(zarc_cbor_validate(nonminimal,sizeof nonminimal,&number,limits)==ZARC_INVALID);
    const struct zarc_cbor_schema text={.kind=ZARC_CBOR_TEXT,.max_count=4};
    const uint8_t valid_text[]={0x64,0xf0,0x9f,0x98,0x80};
    const uint8_t invalid_text[]={0x63,0xed,0xa0,0x80};
    assert(zarc_cbor_validate(valid_text,sizeof valid_text,&text,limits)==ZARC_OK);
    assert(zarc_cbor_validate(invalid_text,sizeof invalid_text,&text,limits)==ZARC_INVALID);
    assert(zarc_cbor_validate(good,sizeof good,&map,limits)==ZARC_OK);
}
int main(void) {
    test_cbor_schema();
    struct zarc_native_observation o={.version=1,.epoch=1,.generation=2,.tick=3,.value=-42,.quality=2,.producer="ecu"}, decoded={0};
    const uint8_t golden[]={8,1,18,3,'e','c','u',24,1,32,2,40,3,48,83,56,2};
    uint8_t wire[72]={0}; size_t n=0;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK && n==sizeof golden && !memcmp(wire,golden,n));
    assert(zarc_native_observation_decode(wire,n,&decoded)==ZARC_OK && decoded.value==-42 && !strcmp(decoded.producer,"ecu"));
    for (size_t i=0;i<n;++i) assert(zarc_native_observation_decode(wire,i,&decoded)!=ZARC_OK && decoded.value==-42);
    wire[1]=2; assert(zarc_native_observation_decode(wire,n,&decoded)==ZARC_INCOMPATIBLE); wire[1]=1;
    wire[n]=0; assert(zarc_native_observation_decode(wire,n+1,&decoded)==ZARC_INVALID);
    wire[4]=0; assert(zarc_native_observation_decode(wire,n,&decoded)==ZARC_INVALID);
    uint8_t oversized[ZARC_NATIVE_OBSERVATION_MAX+1u]={0};
    memcpy(oversized,golden,sizeof golden);
    assert(zarc_native_observation_decode(oversized,sizeof oversized,&decoded)==ZARC_INVALID && decoded.value==-42);
    /* The selected scalar profile has no nested/unknown fields. */
    memcpy(wire,golden,sizeof golden); wire[0]=10;
    assert(zarc_native_observation_decode(wire,sizeof golden,&decoded)==ZARC_INVALID && decoded.value==-42);
    memcpy(wire,golden,sizeof golden); wire[sizeof golden]=8; wire[sizeof golden+1]=1;
    assert(zarc_native_observation_decode(wire,sizeof golden+2,&decoded)==ZARC_INVALID && decoded.value==-42);
    const uint8_t overlong[]={8,129,0,18,3,'e','c','u',24,1,32,2,40,3,48,83,56,2};
    assert(zarc_native_observation_decode(overlong,sizeof overlong,&decoded)==ZARC_INVALID);
    o.value=INT32_MIN; o.generation=UINT32_MAX; o.tick=UINT32_MAX; o.epoch=UINT32_MAX;
    memset(o.producer,'a',32); o.producer[32]=0;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_observation_decode(wire,n,&decoded)==ZARC_OK && decoded.value==INT32_MIN && decoded.tick==UINT32_MAX);
    o.value=INT32_MAX; assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_observation_decode(wire,n,&decoded)==ZARC_OK && decoded.value==INT32_MAX);
    n=123; wire[0]=99;
    assert(zarc_native_observation_encode(&o,wire,1,&n)==ZARC_FULL && n==123 && wire[0]==99);
    o.producer[32]='x'; assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_INVALID);
    return 0;
}
