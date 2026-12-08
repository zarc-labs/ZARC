/* SPDX-License-Identifier: MIT */
#ifndef ZARC_TEST_CBOR_SCHEMA_H
#define ZARC_TEST_CBOR_SCHEMA_H
#include "zarc/cbor_schema.h"
#include <string.h>

/* Shared representation-validation vectors for host and Zephyr native_sim.
 * These tests do not establish operation authorization or physical timing. */
#ifndef ZARC_CBOR_CHECK
#error "Define ZARC_CBOR_CHECK before including this fixture"
#endif
static void test_cbor_schema(void) {
    const struct zarc_cbor_schema number={.kind=ZARC_CBOR_UINT};
    const struct zarc_cbor_schema inner={.kind=ZARC_CBOR_ARRAY,.max_count=2,.element=&number};
    const struct zarc_cbor_schema outer={.kind=ZARC_CBOR_ARRAY,.max_count=2,.element=&inner};
    const struct zarc_cbor_schema flag={.kind=ZARC_CBOR_BOOL};
    const struct zarc_cbor_field fields[]={{"a",1,&outer,true},{"b",1,&flag,false}};
    const struct zarc_cbor_schema map={.kind=ZARC_CBOR_MAP,.max_count=2,.fields=fields,.field_count=2};
    const uint8_t good[]={0xa2,0x61,'a',0x82,0x82,0x01,0x02,0x82,0x03,0x04,0x61,'b',0xf5};
    const struct zarc_cbor_limits limits={sizeof good,3};
    ZARC_CBOR_CHECK(zarc_cbor_validate(good,sizeof good,&map,limits)==ZARC_OK);
    ZARC_CBOR_CHECK(zarc_cbor_validate(good,sizeof good,&map,(struct zarc_cbor_limits){sizeof good-1,3})==ZARC_INVALID);
    ZARC_CBOR_CHECK(zarc_cbor_validate(good,sizeof good,&map,(struct zarc_cbor_limits){sizeof good,2})==ZARC_INVALID);
    for (size_t i=0;i<sizeof good;++i)
        ZARC_CBOR_CHECK(zarc_cbor_validate(good,i,&map,limits)==ZARC_INVALID);
    uint8_t bad[sizeof good];
    memcpy(bad,good,sizeof good); bad[0]=0xa3;
    ZARC_CBOR_CHECK(zarc_cbor_validate(bad,sizeof bad,&map,limits)==ZARC_INVALID);
    memcpy(bad,good,sizeof good); bad[3]=0x83;
    ZARC_CBOR_CHECK(zarc_cbor_validate(bad,sizeof bad,&map,limits)==ZARC_INVALID);
    memcpy(bad,good,sizeof good); bad[4]=0x83;
    ZARC_CBOR_CHECK(zarc_cbor_validate(bad,sizeof bad,&map,limits)==ZARC_INVALID);
    memcpy(bad,good,sizeof good); bad[11]='c';
    ZARC_CBOR_CHECK(zarc_cbor_validate(bad,sizeof bad,&map,limits)==ZARC_INVALID);
    memcpy(bad,good,sizeof good); bad[11]='a';
    ZARC_CBOR_CHECK(zarc_cbor_validate(bad,sizeof bad,&map,limits)==ZARC_INVALID);
    const uint8_t missing[]={0xa1,0x61,'b',0xf5};
    ZARC_CBOR_CHECK(zarc_cbor_validate(missing,sizeof missing,&map,limits)==ZARC_INVALID);
    const uint8_t min[]={0x19,0x01,0x00};
    const uint8_t nonminimal[]={0x19,0x00,0xff};
    ZARC_CBOR_CHECK(zarc_cbor_validate(min,sizeof min,&number,limits)==ZARC_OK);
    ZARC_CBOR_CHECK(zarc_cbor_validate(nonminimal,sizeof nonminimal,&number,limits)==ZARC_INVALID);
    const struct zarc_cbor_schema text={.kind=ZARC_CBOR_TEXT,.max_count=4};
    const uint8_t valid_text[]={0x64,0xf0,0x9f,0x98,0x80};
    const uint8_t invalid_text[]={0x63,0xed,0xa0,0x80};
    ZARC_CBOR_CHECK(zarc_cbor_validate(valid_text,sizeof valid_text,&text,limits)==ZARC_OK);
    ZARC_CBOR_CHECK(zarc_cbor_validate(invalid_text,sizeof invalid_text,&text,limits)==ZARC_INVALID);
    ZARC_CBOR_CHECK(zarc_cbor_validate(good,sizeof good,&map,limits)==ZARC_OK);
}
#endif
