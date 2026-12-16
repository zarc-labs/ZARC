/* SPDX-License-Identifier: Apache-2.0 */
/* Standalone consumer oracle: literal byte vector independent of encoder.
 * Selected request codec only; no independent implementation or acceptance. */
#include <zarc/core.h>
#include <stdio.h>
#include <string.h>

#define CHECK(expr) do { if (!(expr)) { fprintf(stderr,"SDK fixture failed at %d\n",__LINE__); return 1; } } while (0)
int main(void)
{
    const uint8_t expected[ZARC_WIRE_SIZE]={
        1,1,50,0, 4,3,2,1, 8,7,6,5, 12,11,10,9, 16,15,14,13
    };
    struct zarc_request input={1,1,50,0,UINT32_C(0x01020304),UINT32_C(0x05060708),
        UINT32_C(0x090a0b0c),UINT32_C(0x0d0e0f10)};
    uint8_t encoded[ZARC_WIRE_SIZE];
    CHECK(zarc_encode(&input,encoded,sizeof encoded)==ZARC_OK);
    CHECK(!memcmp(expected,encoded,sizeof expected));
    struct zarc_request output={0};
    CHECK(zarc_decode(expected,sizeof expected,&output)==ZARC_OK);
    CHECK(output.major==1 && output.method==1 && output.value==50 &&
        output.session==input.session && output.id==input.id &&
        output.valid_until_ms==input.valid_until_ms && output.principal==input.principal);
    CHECK(zarc_decode(expected,sizeof expected-1,&output)==ZARC_INVALID);
    encoded[0]=2;
    CHECK(zarc_decode(encoded,sizeof encoded,&output)==ZARC_INCOMPATIBLE);
    CHECK(output.session==input.session);
    encoded[0]=1; encoded[3]=1;
    CHECK(zarc_decode(encoded,sizeof encoded,&output)==ZARC_INVALID);
    puts("ZARC SDK selected request codec: PASS");
    return 0;
}
