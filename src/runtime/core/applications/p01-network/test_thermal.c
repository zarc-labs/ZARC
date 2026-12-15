/* SPDX-License-Identifier: Apache-2.0 */
#include "thermal.h"
#include "../../tests/test_check.h"
int main(void)
{
    ZARC_TEST_CHECK(!p01_thermal_inhibit(false,0));
    ZARC_TEST_CHECK(!p01_thermal_inhibit(false,P01_HOT_COUNTS-1));
    ZARC_TEST_CHECK(p01_thermal_inhibit(false,P01_HOT_COUNTS));
    ZARC_TEST_CHECK(p01_thermal_inhibit(true,P01_COOL_COUNTS+1));
    ZARC_TEST_CHECK(!p01_thermal_inhibit(true,P01_COOL_COUNTS));
    ZARC_TEST_CHECK(p01_thermal_inhibit(false,UINT16_MAX));
    return 0;
}
