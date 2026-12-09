/* SPDX-License-Identifier: MIT */
#include "protocol.h"
#include <assert.h>
int main(void)
{
    uint8_t p[P01_SIZE],v=9; uint32_t seq=0;
    p01_encode(p,P01_BODY,0x12345678,1);
    assert(p01_decode(p,sizeof p,P01_BODY,&seq,&v)&&seq==0x12345678&&v==1);
    assert(!p01_decode(p,sizeof p,P01_POWER,&seq,&v));
    assert(!p01_decode(p,sizeof p-1,P01_BODY,&seq,&v));
    assert(!p01_decode(p,sizeof p+1,P01_BODY,&seq,&v));
    p01_encode(p,P01_BODY,0,1); assert(!p01_decode(p,sizeof p,P01_BODY,&seq,&v));
    p01_encode(p,P01_BODY,1,2); assert(!p01_decode(p,sizeof p,P01_BODY,&seq,&v));
    p01_encode(p,P01_BODY,1,1); p[1]=2; assert(!p01_decode(p,sizeof p,P01_BODY,&seq,&v));
    uint8_t can[P01_CAN_SIZE]; uint32_t epoch=0;
    p01_can_encode(can,P01_BODY,0x12345678,9,0);
    assert(p01_can_decode(can,sizeof can,P01_BODY,&epoch,&seq,&v));
    assert(epoch==0x12345678 && seq==9 && v==0);
    assert(!p01_can_decode(can,P01_SIZE,P01_BODY,&epoch,&seq,&v));
    assert(!p01_can_decode(can,sizeof can,P01_POWER,&epoch,&seq,&v));
    p01_can_encode(can,P01_BODY,0,9,1);
    assert(!p01_can_decode(can,sizeof can,P01_BODY,&epoch,&seq,&v));
    assert(epoch==0x12345678 && seq==9 && v==0);
    p01_can_encode(can,P01_BODY,1,0,1);
    assert(!p01_can_decode(can,sizeof can,P01_BODY,&epoch,&seq,&v));
    return 0;
}
