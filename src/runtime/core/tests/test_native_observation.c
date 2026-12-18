/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/native_observation.h"
#include "zarc/native_signal_conversion.h"
#include "zarc/cbor_schema.h"
#include "test_check.h"
#include <stddef.h>
#include <string.h>
#define ZARC_CBOR_CHECK(condition) ZARC_TEST_CHECK(condition)
#include "test_cbor_schema.h"
#undef ZARC_CBOR_CHECK
/* F-14: the checked appender is the only way the codec grows a wire buffer, so
 * the capacity boundary is exercised directly. (a) fills a CAN FD frame exactly,
 * (b) attempts to exceed it and asserts the refusal, not the overflow. */
static void test_wire_bounds(void)
{
    uint8_t frame[ZARC_NATIVE_OBSERVATION_WIRE_MAX + 8u];
    uint8_t *const guard = frame + ZARC_NATIVE_OBSERVATION_WIRE_MAX;
    struct zarc_native_wire_writer w;
    memset(frame, 0, ZARC_NATIVE_OBSERVATION_WIRE_MAX);
    memset(guard, 0xA5, 8u);
    zarc_native_wire_reset(&w, frame, ZARC_NATIVE_OBSERVATION_WIRE_MAX);
    for (size_t i=0;i<ZARC_NATIVE_OBSERVATION_WIRE_MAX;++i)
        ZARC_TEST_CHECK(zarc_native_wire_append_byte(&w,(uint8_t)i)==ZARC_OK);
    ZARC_TEST_CHECK(w.length==ZARC_NATIVE_OBSERVATION_WIRE_MAX);
    /* (b) every over-capacity form is refused and writes nothing. */
    ZARC_TEST_CHECK(zarc_native_wire_append_byte(&w,7u)==ZARC_FULL);
    const uint8_t chunk[]={1,2,3,4};
    ZARC_TEST_CHECK(zarc_native_wire_append(&w,chunk,4u)==ZARC_FULL);
    ZARC_TEST_CHECK(zarc_native_wire_append_varint(&w,UINT32_MAX)==ZARC_FULL);
    ZARC_TEST_CHECK(zarc_native_wire_append_field(&w,64u,1u)==ZARC_FULL);
    ZARC_TEST_CHECK(w.length==ZARC_NATIVE_OBSERVATION_WIRE_MAX);
    for (size_t i=0;i<8;++i) ZARC_TEST_CHECK(guard[i]==0xA5);
    ZARC_TEST_CHECK(frame[ZARC_NATIVE_OBSERVATION_WIRE_MAX-1u]==
        (uint8_t)(ZARC_NATIVE_OBSERVATION_WIRE_MAX-1u));
    /* A straddling append is refused as a whole, never partially applied. */
    zarc_native_wire_reset(&w,frame,7u);
    ZARC_TEST_CHECK(zarc_native_wire_append(&w,chunk,4u)==ZARC_OK && w.length==4u);
    ZARC_TEST_CHECK(zarc_native_wire_append(&w,chunk,4u)==ZARC_FULL && w.length==4u);
    /* A wide varint needs the full five bytes; two remaining slots refuse. */
    zarc_native_wire_reset(&w,frame,6u);
    ZARC_TEST_CHECK(zarc_native_wire_append_varint(&w,8191u)==ZARC_OK && w.length==2u);
    ZARC_TEST_CHECK(zarc_native_wire_append_varint(&w,UINT32_MAX)==ZARC_FULL && w.length==2u);
    zarc_native_wire_reset(&w,frame,4u);
    ZARC_TEST_CHECK(zarc_native_wire_append_field(&w,56u,UINT32_MAX)==ZARC_FULL && w.length==0u);
    ZARC_TEST_CHECK(zarc_native_wire_append_field(&w,56u,UINT32_MAX-1u)==ZARC_FULL && w.length==0u);
    zarc_native_wire_reset(&w,frame,3u);
    ZARC_TEST_CHECK(zarc_native_wire_append_field(&w,56u,127u)==ZARC_OK && w.length==2u);
    zarc_native_wire_reset(&w,frame,0u);
    ZARC_TEST_CHECK(zarc_native_wire_append_byte(&w,1u)==ZARC_FULL && w.length==0u);
    zarc_native_wire_reset(&w,NULL,ZARC_NATIVE_OBSERVATION_WIRE_MAX);
    ZARC_TEST_CHECK(w.capacity==0u && zarc_native_wire_append_byte(&w,1u)==ZARC_FULL);
}
/* M-07: the origin field survives the codec, defaults to UNKNOWN and is never
 * promoted, and the widest legal record still fits one CAN FD frame. */
static void test_origin_provenance(void)
{
    struct zarc_native_observation o={.version=1,.epoch=1,.generation=1,.tick=1,
        .value=1,.quality=ZARC_OBSERVATION_GOOD,.producer="ecu"}, out={0};
    uint8_t wire[ZARC_NATIVE_OBSERVATION_WIRE_MAX]; size_t n=0;
    /* A zero-initialised record is UNKNOWN, never a measurement claim. */
    struct zarc_native_observation blank={0};
    /* The header claims the appended field leaves earlier offsets untouched and
     * grows the record from 60 to 64 bytes. Pin that here so a layout change is
     * a test failure rather than a silent ABI drift. */
    ZARC_TEST_CHECK(offsetof(struct zarc_native_observation,quality)==20u &&
        offsetof(struct zarc_native_observation,producer)==24u &&
        offsetof(struct zarc_native_observation,origin)==60u &&
        sizeof(struct zarc_native_observation)==64u);
    ZARC_TEST_CHECK(blank.origin==ZARC_OBSERVATION_ORIGIN_UNKNOWN);
    /* Rejected outright (version 0 is incompatible) and never as a measurement. */
    ZARC_TEST_CHECK(zarc_native_observation_validate(&blank)==ZARC_INCOMPATIBLE);
    ZARC_TEST_CHECK(zarc_native_observation_encode(&blank,wire,sizeof wire,&n)==ZARC_INCOMPATIBLE);
    const enum zarc_observation_origin declared[]={ZARC_OBSERVATION_ORIGIN_UNKNOWN,
        ZARC_OBSERVATION_ORIGIN_HARDWARE,ZARC_OBSERVATION_ORIGIN_SIMULATED,
        ZARC_OBSERVATION_ORIGIN_INJECTED};
    for (size_t i=0;i<sizeof declared/sizeof declared[0];++i) {
        memset(out.producer,0,sizeof out.producer);
        o.origin=declared[i]; out=(struct zarc_native_observation){0};
        ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
        ZARC_TEST_CHECK(zarc_native_observation_decode(wire,n,&out)==ZARC_OK &&
            out.origin==declared[i] && !strcmp(out.producer,"ecu"));
        /* Dropping the trailing field 8 is a refusal, not an implicit default. */
        ZARC_TEST_CHECK(zarc_native_observation_decode(wire,n-1u,&out)==ZARC_INVALID &&
            out.origin==declared[i]);
    }
    /* An out-of-range origin is refused on both sides of the codec. */
    o.origin=ZARC_OBSERVATION_ORIGIN_MAX+1u;
    ZARC_TEST_CHECK(zarc_native_observation_validate(&o)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_INVALID);
    o.origin=UINT32_MAX;
    ZARC_TEST_CHECK(zarc_native_observation_validate(&o)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_INVALID);
    o.origin=ZARC_OBSERVATION_ORIGIN_UNKNOWN;
    const uint8_t forged[]={8,1,18,3,'e','c','u',24,1,32,1,40,1,48,2,56,1,64,4};
    out=(struct zarc_native_observation){0};
    ZARC_TEST_CHECK(zarc_native_observation_decode(forged,sizeof forged,&out)==ZARC_INVALID &&
        out.origin==ZARC_OBSERVATION_ORIGIN_UNKNOWN);
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK &&
        zarc_native_observation_decode(wire,n,&out)==ZARC_OK &&
        out.origin==ZARC_OBSERVATION_ORIGIN_UNKNOWN);
    /* A record that declares hardware keeps it; a relayed record cannot invent it. */
    o=(struct zarc_native_observation){.version=1,.epoch=1,.generation=1,.tick=1,.value=7,
        .quality=ZARC_OBSERVATION_GOOD,.producer="relay",.origin=ZARC_OBSERVATION_ORIGIN_UNKNOWN};
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_observation_decode(wire,n,&out)==ZARC_OK &&
        out.origin==ZARC_OBSERVATION_ORIGIN_UNKNOWN);
    /* The consumer gate fails closed on everything but a declared hardware
     * measurement, including a GOOD-quality simulated record. */
    ZARC_TEST_CHECK(!zarc_observation_is_declared_measurement(NULL));
    ZARC_TEST_CHECK(!zarc_observation_is_declared_measurement(&out));
    o.quality=ZARC_OBSERVATION_GOOD; o.origin=ZARC_OBSERVATION_ORIGIN_SIMULATED;
    ZARC_TEST_CHECK(!zarc_observation_is_declared_measurement(&o));
    o.origin=ZARC_OBSERVATION_ORIGIN_HARDWARE;
    ZARC_TEST_CHECK(zarc_observation_is_declared_measurement(&o));
    o.quality=ZARC_OBSERVATION_INVALID;
    ZARC_TEST_CHECK(!zarc_observation_is_declared_measurement(&o));
    o.quality=ZARC_OBSERVATION_GOOD;
}
/* F-14 through the public codec: the widest record is measured against the CAN
 * FD capacity, and an exact-fit buffer is accepted while one byte less refuses
 * without touching the caller's buffer or its written counter. */
static void test_encode_capacity(void)
{
    struct zarc_native_observation o={.version=1,.epoch=UINT32_MAX,.generation=UINT32_MAX,
        .tick=UINT32_MAX,.value=INT32_MIN,.quality=ZARC_OBSERVATION_INVALID,.producer="ecu",
        .origin=ZARC_OBSERVATION_ORIGIN_HARDWARE};
    memset(o.producer,'a',32); o.producer[32]=0;
    uint8_t probe[ZARC_NATIVE_OBSERVATION_WIRE_MAX]; size_t n=0;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,probe,sizeof probe,&n)==ZARC_OK);
    ZARC_TEST_CHECK(n==64u && n<=ZARC_NATIVE_OBSERVATION_WIRE_MAX);
    struct zarc_native_observation back={0};
    ZARC_TEST_CHECK(zarc_native_observation_decode(probe,n,&back)==ZARC_OK &&
        back.value==INT32_MIN && back.origin==ZARC_OBSERVATION_ORIGIN_HARDWARE);
    /* (a) exactly to capacity. */
    uint8_t exact[64]; size_t written=0;
    memset(exact,0u,sizeof exact);
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,exact,n,&written)==ZARC_OK &&
        written==n && !memcmp(exact,probe,n));
    /* (b) one byte short: refusal, no write, no length change. */
    memset(exact,0x5Au,sizeof exact); written=999u;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,exact,n-1u,&written)==ZARC_FULL);
    ZARC_TEST_CHECK(written==999u);
    for (size_t i=0;i<n-1u;++i) ZARC_TEST_CHECK(exact[i]==0x5Au);
    /* A caller that hands over the frame constant always fits. */
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,probe,
        ZARC_NATIVE_OBSERVATION_WIRE_MAX,&written)==ZARC_OK && written==n);
}
static void test_signal_conversion(void) {
    struct zarc_native_observation input={.version=1,.epoch=2,.generation=3,.tick=4,
        .value=5,.quality=ZARC_OBSERVATION_GOOD,.producer="ecu",
        .origin=ZARC_OBSERVATION_ORIGIN_SIMULATED};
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
        /* A unit conversion re-projects the value; it must not launder the
         * declared origin into anything else (M-07). */
        ZARC_TEST_CHECK(out.observation.origin==ZARC_OBSERVATION_ORIGIN_SIMULATED);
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
        ZARC_TEST_CHECK(out.observation.origin==ZARC_OBSERVATION_ORIGIN_SIMULATED);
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
    /* An undeclared origin is carried through unchanged, never defaulted.
     * Restore the arithmetic mapping the previous refusal cases deliberately
     * broke; no earlier assertion is relaxed. */
    mapping.gain=1; mapping.offset=0; mapping.denominator=1;
    input.value=5; input.quality=ZARC_OBSERVATION_GOOD;
    input.origin=ZARC_OBSERVATION_ORIGIN_UNKNOWN;
    ZARC_TEST_CHECK(zarc_native_signal_convert(&input,&source,&mapping,&out)==ZARC_OK &&
        out.observation.origin==ZARC_OBSERVATION_ORIGIN_UNKNOWN);
}
int main(void) {
    test_signal_conversion();
    test_cbor_schema();
    test_wire_bounds();
    test_origin_provenance();
    test_encode_capacity();
    struct zarc_native_observation o={.version=1,.epoch=1,.generation=2,.tick=3,.value=-42,
        .quality=ZARC_OBSERVATION_INVALID,.producer="ecu",
        .origin=ZARC_OBSERVATION_ORIGIN_SIMULATED}, decoded={0};
    /* proto2 fields 1..8: the appended origin is tag 64 with value 2. */
    const uint8_t golden[]={8,1,18,3,'e','c','u',24,1,32,2,40,3,48,83,56,2,64,2};
    uint8_t wire[ZARC_NATIVE_OBSERVATION_WIRE_MAX]={0}; size_t n=0;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK && n==sizeof golden && !memcmp(wire,golden,n));
    ZARC_TEST_CHECK(zarc_native_observation_decode(wire,n,&decoded)==ZARC_OK && decoded.value==-42 && !strcmp(decoded.producer,"ecu") &&
        decoded.origin==ZARC_OBSERVATION_ORIGIN_SIMULATED);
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
    const uint8_t overlong[]={8,129,0,18,3,'e','c','u',24,1,32,2,40,3,48,83,56,2,64,2};
    ZARC_TEST_CHECK(zarc_native_observation_decode(overlong,sizeof overlong,&decoded)==ZARC_INVALID);
    /* A missing origin field is refused; it is not defaulted on read. */
    ZARC_TEST_CHECK(zarc_native_observation_decode(golden,sizeof golden-1u,&decoded)==ZARC_INVALID &&
        decoded.origin==ZARC_OBSERVATION_ORIGIN_SIMULATED);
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
