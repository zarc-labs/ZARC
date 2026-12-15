/* SPDX-License-Identifier: Apache-2.0 */
#include "protocol.h"
#include "../../tests/test_check.h"
int main(void)
{
    uint8_t p[P01_SIZE],v=9; uint32_t seq=0;
    p01_encode(p,P01_BODY,0x12345678,1);
    ZARC_TEST_CHECK(p01_decode(p,sizeof p,P01_BODY,&seq,&v)&&seq==0x12345678&&v==1);
    ZARC_TEST_CHECK(!p01_decode(p,sizeof p,P01_POWER,&seq,&v));
    ZARC_TEST_CHECK(!p01_decode(p,sizeof p-1,P01_BODY,&seq,&v));
    ZARC_TEST_CHECK(!p01_decode(p,sizeof p+1,P01_BODY,&seq,&v));
    p01_encode(p,P01_BODY,0,1); ZARC_TEST_CHECK(!p01_decode(p,sizeof p,P01_BODY,&seq,&v));
    p01_encode(p,P01_BODY,1,2); ZARC_TEST_CHECK(!p01_decode(p,sizeof p,P01_BODY,&seq,&v));
    p01_encode(p,P01_BODY,1,1); p[1]=2; ZARC_TEST_CHECK(!p01_decode(p,sizeof p,P01_BODY,&seq,&v));
    uint8_t can[P01_CAN_SIZE]; uint32_t epoch=0;
    p01_can_encode(can,P01_BODY,0x12345678,9,0);
    ZARC_TEST_CHECK(p01_can_decode(can,sizeof can,P01_BODY,&epoch,&seq,&v));
    ZARC_TEST_CHECK(epoch==0x12345678 && seq==9 && v==0);
    ZARC_TEST_CHECK(!p01_can_decode(can,P01_SIZE,P01_BODY,&epoch,&seq,&v));
    ZARC_TEST_CHECK(!p01_can_decode(can,sizeof can,P01_POWER,&epoch,&seq,&v));
    p01_can_encode(can,P01_BODY,0,9,1);
    ZARC_TEST_CHECK(!p01_can_decode(can,sizeof can,P01_BODY,&epoch,&seq,&v));
    ZARC_TEST_CHECK(epoch==0x12345678 && seq==9 && v==0);
    p01_can_encode(can,P01_BODY,1,0,1);
    ZARC_TEST_CHECK(!p01_can_decode(can,sizeof can,P01_BODY,&epoch,&seq,&v));
    return 0;
}
