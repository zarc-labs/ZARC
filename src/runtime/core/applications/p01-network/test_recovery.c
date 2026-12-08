/* SPDX-License-Identifier: MIT */
#include "recovery.h"
#include <assert.h>
int main(void)
{
    assert(p01_hold_reason(true,false,0,0)==P01_HOLD_MAINTENANCE);
    assert(p01_hold_reason(false,false,2000,0)==P01_HOLD_NONE);
    assert(p01_hold_reason(false,true,999,0)==P01_HOLD_NONE);
    assert(p01_hold_reason(false,true,1000,0)==P01_HOLD_RX_LOSS);
    assert(p01_hold_reason(false,true,500,UINT32_MAX-499)==P01_HOLD_RX_LOSS);
    assert(!p01_may_rearm(true,0,2,1));
    assert(!p01_may_rearm(false,1,2,1));
    assert(!p01_may_rearm(false,0,1,1));
    assert(p01_may_rearm(false,0,2,1));
    return 0;
}
