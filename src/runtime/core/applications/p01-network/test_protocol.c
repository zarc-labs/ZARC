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
    return 0;
}
