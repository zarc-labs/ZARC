/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/native_observation.h"
#include "zarc/native_signal_conversion.h"
#include "zarc/cbor_schema.h"
#include "test_check.h"
#include <string.h>
#define ZARC_CBOR_CHECK(condition) ZARC_TEST_CHECK(condition)
#include "test_cbor_schema.h"
#undef ZARC_CBOR_CHECK
static void test_signal_conversion(void) {
    struct zarc_native_observation input={.version=1,.epoch=2,.generation=3,.tick=4,
        .value=5,.quality=ZARC_OBSERVATION_GOOD,.producer="ecu"};
    const struct zarc_signal_representation source={1,1,1000};
    struct zarc_signal_mapping mapping={.source={1,1,1000},.target={2,1,1},
        .gain=1,.offset=0,.denominator=10,.minimum=-100,.maximum=100,.saturate=false};
    struct zarc_signal_conversion out={0};
    const int32_t values[]={5,-5,4,-4,10,-10};
    const int32_t expected[]={1,-1,0,0,1,-1};
    for (size_t i=0;i<sizeof values/sizeof values[0];++i) {
        input.value=values[i];
        ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK);
        ZARC_TEST_CHECK(out.observation.value==expected[i] &&
            out.observation.quality==ZARC_OBSERVATION_GOOD);
        ZARC_TEST_CHECK(out.status==(i<4?ZARC_SIGNAL_ROUNDED:ZARC_SIGNAL_EXACT));
        ZARC_TEST_CHECK(out.observation.epoch==2 && out.observation.generation==3 &&
            out.observation.tick==4 && !strcmp(out.observation.producer,"ecu"));
        ZARC_TEST_CHECK(out.representation.unit==2 && out.representation.scale_denominator==1);
    }
    input.value=1001;
    ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.status==ZARC_SIGNAL_OUT_OF_RANGE && out.observation.quality==ZARC_OBSERVATION_INVALID);
    mapping.saturate=true;
    ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.status==ZARC_SIGNAL_SATURATED && out.observation.value==100);
    input.value=-1001;
    ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.status==ZARC_SIGNAL_SATURATED && out.observation.value==-100);
    const uint32_t unusable[]={ZARC_OBSERVATION_UNAVAILABLE,ZARC_OBSERVATION_INVALID};
    for (size_t i=0;i<sizeof unusable/sizeof unusable[0];++i) {
        const uint32_t quality=unusable[i];
        input.quality=quality;
        ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
            out.observation.value==0 && out.observation.quality==quality &&
            out.status==(quality==ZARC_OBSERVATION_INVALID
                         ?ZARC_SIGNAL_INVALID:ZARC_SIGNAL_UNAVAILABLE));
    }
    input.quality=ZARC_OBSERVATION_GOOD; input.value=INT32_MIN;
    mapping.gain=1; mapping.denominator=1;
    mapping.minimum=INT32_MIN; mapping.maximum=INT32_MAX;
    ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.observation.value==INT32_MIN && out.status==ZARC_SIGNAL_EXACT);
    input.value=INT32_MAX;
    ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.observation.value==INT32_MAX);
    mapping.offset=1; mapping.saturate=false;
    ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.status==ZARC_SIGNAL_OUT_OF_RANGE);
    mapping.gain=INT32_MIN; mapping.offset=INT32_MIN;
    input.value=INT32_MIN;
    ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.status==ZARC_SIGNAL_OUT_OF_RANGE);
    const struct zarc_signal_representation wrong={3,1,1000};
    ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&wrong,&mapping,&out)==ZARC_INCOMPATIBLE &&
        out.status==ZARC_SIGNAL_OUT_OF_RANGE);
    mapping.denominator=0;
    ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_INVALID &&
        out.status==ZARC_SIGNAL_OUT_OF_RANGE);
}
int main(void) {
    test_signal_conversion();
    test_cbor_schema();
    struct zarc_native_observation o={.version=1,.epoch=1,.generation=2,.tick=3,.value=-42,
        .quality=ZARC_OBSERVATION_INVALID,.producer="ecu"}, decoded={0};
    const uint8_t golden[]={8,1,18,3,'e','c','u',24,1,32,2,40,3,48,83,56,2};
    uint8_t wire[72]={0}; size_t n=0;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK && n==sizeof golden && !memcmp(wire,golden,n));
    ZARC_TEST_CHECK(zarc_native_observation_decode(wire,n,&decoded)==ZARC_OK && decoded.value==-42 && !strcmp(decoded.producer,"ecu"));
    for (size_t i=0;i<n;++i) ZARC_TEST_CHECK(zarc_native_observation_decode(wire,i,&decoded)!=ZARC_OK && decoded.value==-42);
    wire[1]=2; ZARC_TEST_CHECK(zarc_native_observation_decode(wire,n,&decoded)==ZARC_INCOMPATIBLE); wire[1]=1;
    wire[n]=0; ZARC_TEST_CHECK(zarc_native_observation_decode(wire,n+1,&decoded)==ZARC_INVALID);
    wire[4]=0; ZARC_TEST_CHECK(zarc_native_observation_decode(wire,n,&decoded)==ZARC_INVALID);
    uint8_t oversized[ZARC_NATIVE_OBSERVATION_MAX+1u]={0};
    memcpy(oversized,golden,sizeof golden);
    ZARC_TEST_CHECK(zarc_native_observation_decode(oversized,sizeof oversized,&decoded)==ZARC_INVALID && decoded.value==-42);
    /* The selected scalar profile has no nested/unknown fields. */
    memcpy(wire,golden,sizeof golden); wire[0]=10;
    ZARC_TEST_CHECK(zarc_native_observation_decode(wire,sizeof golden,&decoded)==ZARC_INVALID && decoded.value==-42);
    memcpy(wire,golden,sizeof golden); wire[sizeof golden]=8; wire[sizeof golden+1]=1;
    ZARC_TEST_CHECK(zarc_native_observation_decode(wire,sizeof golden+2,&decoded)==ZARC_INVALID && decoded.value==-42);
    const uint8_t overlong[]={8,129,0,18,3,'e','c','u',24,1,32,2,40,3,48,83,56,2};
    ZARC_TEST_CHECK(zarc_native_observation_decode(overlong,sizeof overlong,&decoded)==ZARC_INVALID);
    o.value=INT32_MIN; o.generation=UINT32_MAX; o.tick=UINT32_MAX; o.epoch=UINT32_MAX;
    memset(o.producer,'a',32); o.producer[32]=0;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_observation_decode(wire,n,&decoded)==ZARC_OK && decoded.value==INT32_MIN && decoded.tick==UINT32_MAX);
    o.value=INT32_MAX; ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_observation_decode(wire,n,&decoded)==ZARC_OK && decoded.value==INT32_MAX);
    n=123; wire[0]=99;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,1,&n)==ZARC_FULL && n==123 && wire[0]==99);
    o.producer[32]='x'; ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_INVALID);
    return 0;
}
