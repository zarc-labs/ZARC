/* SPDX-License-Identifier: MIT */
#include "test_check.h"

int main(int argc,char **argv)
{
    (void)argv;
    unsigned calls=0;
    ZARC_TEST_CHECK(++calls==1u);
    ZARC_TEST_CHECK(calls==1u);
    if (argc>1) ZARC_TEST_CHECK(0);
    return 0;
}
