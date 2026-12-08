/* SPDX-License-Identifier: MIT */
#include "feedback.h"
#include <assert.h>
int main(void)
{
    assert(p01_feedback_inhibit(1,false,0));
    assert(p01_feedback_inhibit(1,true,43689));
    assert(!p01_feedback_inhibit(1,true,43690));
    assert(!p01_feedback_inhibit(2,false,52427));
    assert(p01_feedback_inhibit(2,false,52428));
    assert(p01_feedback_inhibit(2,true,13108));
    assert(!p01_feedback_inhibit(2,true,13107));
    assert(p01_feedback_inhibit(3,false,0));
    return 0;
}
