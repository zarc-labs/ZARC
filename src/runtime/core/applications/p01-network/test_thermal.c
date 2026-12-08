/* SPDX-License-Identifier: MIT */
#include "thermal.h"
#include <assert.h>
int main(void)
{
    assert(!p01_thermal_inhibit(false,0));
    assert(!p01_thermal_inhibit(false,P01_HOT_COUNTS-1));
    assert(p01_thermal_inhibit(false,P01_HOT_COUNTS));
    assert(p01_thermal_inhibit(true,P01_COOL_COUNTS+1));
    assert(!p01_thermal_inhibit(true,P01_COOL_COUNTS));
    assert(p01_thermal_inhibit(false,UINT16_MAX));
    return 0;
}
