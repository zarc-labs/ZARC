/* SPDX-License-Identifier: MIT */
#include "grant.h"
#include <assert.h>
int main(void)
{
    uint8_t p[16]={0x47,1,1,1,0,0,0,1,0,0,0,2,0,0,0,3};
    assert(p01_grant_valid(p,16,0,2,3,1,0));
    assert(!p01_grant_valid(p,16,1,2,3,1,0));
    assert(!p01_grant_valid(p,16,0,1,3,1,0));
    assert(!p01_grant_valid(p,16,0,2,3,0,0));
    assert(!p01_grant_valid(p,15,0,2,3,1,0));
    p[3]=4; assert(!p01_grant_valid(p,16,0,2,3,1,0));
    return 0;
}
