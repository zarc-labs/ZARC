/* SPDX-License-Identifier: Apache-2.0 */
#include "feedback.h"
#include "../../tests/test_check.h"
int main(void)
{
    ZARC_TEST_CHECK(p01_feedback_inhibit(1,false,0));
    ZARC_TEST_CHECK(p01_feedback_inhibit(1,true,43689));
    ZARC_TEST_CHECK(!p01_feedback_inhibit(1,true,43690));
    ZARC_TEST_CHECK(!p01_feedback_inhibit(2,false,52427));
    ZARC_TEST_CHECK(p01_feedback_inhibit(2,false,52428));
    ZARC_TEST_CHECK(p01_feedback_inhibit(2,true,13108));
    ZARC_TEST_CHECK(!p01_feedback_inhibit(2,true,13107));
    ZARC_TEST_CHECK(p01_feedback_inhibit(3,false,0));
    return 0;
}
