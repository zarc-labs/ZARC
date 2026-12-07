/* SPDX-License-Identifier: MIT */
#include "zarc/native_observation.h"
#include <assert.h>
#include <string.h>
int main(void) {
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
