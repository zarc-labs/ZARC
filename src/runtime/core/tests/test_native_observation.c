/* SPDX-License-Identifier: MIT */
#include "zarc/native_observation.h"
#include "zarc/native_signal_conversion.h"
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
static void test_signal_conversion(void) {
    struct zarc_native_observation input={.version=1,.epoch=2,.generation=3,.tick=4,
        .value=5,.quality=1,.producer="ecu"};
    const struct zarc_signal_representation source={1,1,1000};
    struct zarc_signal_mapping mapping={.source={1,1,1000},.target={2,1,1},
        .gain=1,.offset=0,.denominator=10,.minimum=-100,.maximum=100,.saturate=false};
    struct zarc_signal_conversion out={0};
    const int32_t values[]={5,-5,4,-4,10,-10};
    const int32_t expected[]={1,-1,0,0,1,-1};
    for (size_t i=0;i<sizeof values/sizeof values[0];++i) {
        input.value=values[i];
        assert(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK);
        assert(out.observation.value==expected[i] && out.observation.quality==1);
        assert(out.status==(i<4?ZARC_SIGNAL_ROUNDED:ZARC_SIGNAL_EXACT));
        assert(out.observation.epoch==2 && out.observation.generation==3 &&
            out.observation.tick==4 && !strcmp(out.observation.producer,"ecu"));
        assert(out.representation.unit==2 && out.representation.scale_denominator==1);
    }
    input.value=1001;
    assert(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.status==ZARC_SIGNAL_OUT_OF_RANGE && out.observation.quality==2);
    mapping.saturate=true;
    assert(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.status==ZARC_SIGNAL_SATURATED && out.observation.value==100);
    input.value=-1001;
    assert(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.status==ZARC_SIGNAL_SATURATED && out.observation.value==-100);
    for (uint32_t quality=0;quality<=2;quality+=2) {
        input.quality=quality;
        assert(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
            out.observation.value==0 && out.observation.quality==quality &&
            out.status==(quality?ZARC_SIGNAL_INVALID:ZARC_SIGNAL_UNAVAILABLE));
    }
    input.quality=1; input.value=INT32_MIN;
    mapping.gain=1; mapping.denominator=1;
    mapping.minimum=INT32_MIN; mapping.maximum=INT32_MAX;
    assert(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.observation.value==INT32_MIN && out.status==ZARC_SIGNAL_EXACT);
    input.value=INT32_MAX;
    assert(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.observation.value==INT32_MAX);
    mapping.offset=1; mapping.saturate=false;
    assert(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.status==ZARC_SIGNAL_OUT_OF_RANGE);
    mapping.gain=INT32_MIN; mapping.offset=INT32_MIN;
    input.value=INT32_MIN;
    assert(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.status==ZARC_SIGNAL_OUT_OF_RANGE);
    const struct zarc_signal_representation wrong={3,1,1000};
    assert(zarc_native_signal_convert(&input,&wrong,&mapping,&out)==ZARC_INCOMPATIBLE &&
        out.status==ZARC_SIGNAL_OUT_OF_RANGE);
    mapping.denominator=0;
    assert(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_INVALID &&
        out.status==ZARC_SIGNAL_OUT_OF_RANGE);
}
int main(void) {
    test_signal_conversion();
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
