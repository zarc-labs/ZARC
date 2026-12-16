/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_TRIGGER_OBSERVATION_TEST_H
#define ZARC_TRIGGER_OBSERVATION_TEST_H
#include "zarc/trigger_observation.h"
static int trigger_observation_test(void)
{
    struct zarc_trigger_queue q = {0};
    struct zarc_trigger_sample s = {1, 7, 1, 100, 103, 2};
    struct zarc_trigger_reading out = {0};
    CHECK(zarc_trigger_init(&q,1,7,5) == ZARC_OK);
    CHECK(zarc_trigger_capture(&q,&s) == ZARC_OK);
    CHECK(zarc_trigger_capture(&q,&s) == ZARC_CONFLICT);
    CHECK(zarc_trigger_read(&q,1,8,105,&out) == ZARC_UNAVAILABLE);
    CHECK(zarc_trigger_read(&q,1,7,110,&out) == ZARC_OK);
    CHECK(out.age_ns == 7 && out.absolute_error_ns == 3 && out.late &&
          out.within_error_bound && !out.overrun);
    s.sequence = 3; s.expected_ns = 120; s.actual_ns = 116; s.uncertainty_ns = 2;
    CHECK(zarc_trigger_capture(&q,&s) == ZARC_OK);
    CHECK(zarc_trigger_read(&q,1,7,120,&out) == ZARC_OK);
    CHECK(!out.late && !out.within_error_bound && out.missed == 1 && out.overrun);
    for (uint32_t i = 0; i < ZARC_TRIGGER_CAPACITY; ++i) {
        ++s.sequence; s.actual_ns += 10;
        CHECK(zarc_trigger_capture(&q,&s) == ZARC_OK);
    }
    ++s.sequence; s.actual_ns += 10;
    CHECK(zarc_trigger_capture(&q,&s) == ZARC_FULL && q.dropped == 1);
    CHECK(zarc_trigger_init(&q,2,7,5) == ZARC_CONFLICT);
    CHECK(zarc_trigger_read(&q,1,7,200,&out) == ZARC_OK && out.dropped == 1);
    CHECK(zarc_trigger_read(&q,1,7,199,&out) == ZARC_UNAVAILABLE && q.clock_fault);
    CHECK(zarc_trigger_discard(&q) == ZARC_OK && q.dropped == 4);
    CHECK(zarc_trigger_init(&q,2,8,5) == ZARC_OK);
    CHECK(zarc_trigger_capture(&q,&s) == ZARC_UNAVAILABLE);
    s.epoch = 2; s.clock_id = 8; s.sequence = 1; s.actual_ns = UINT64_MAX;
    s.expected_ns = 0; s.uncertainty_ns = UINT64_MAX;
    CHECK(zarc_trigger_capture(&q,&s) == ZARC_OK);
    CHECK(zarc_trigger_read(&q,2,8,UINT64_MAX,&out) == ZARC_OK && !out.within_error_bound);
    CHECK(zarc_trigger_saturating_add(UINT32_MAX,1) == UINT32_MAX);
    CHECK(zarc_trigger_init(&q,3,8,5) == ZARC_OK);
    q.dropped=UINT32_MAX-1u;
    s.epoch=3; s.sequence=1; s.actual_ns=100; s.expected_ns=100; s.uncertainty_ns=0;
    for (unsigned i=0;i<ZARC_TRIGGER_CAPACITY;++i) {
        CHECK(zarc_trigger_capture(&q,&s)==ZARC_OK);
        ++s.sequence;
    }
    CHECK(zarc_trigger_capture(&q,&s)==ZARC_FULL && q.dropped==UINT32_MAX);
    CHECK(!q.loss_saturated && !q.dropped_saturated && !q.missed_saturated);
    ++s.sequence;
    CHECK(zarc_trigger_capture(&q,&s)==ZARC_FULL && q.loss_saturated);
    CHECK(q.dropped_saturated && !q.missed_saturated);
    CHECK(zarc_trigger_read(&q,3,8,100,&out)==ZARC_OK &&
          out.dropped==UINT32_MAX && out.loss_saturated && out.dropped_saturated &&
          !out.missed_saturated);
    CHECK(zarc_trigger_discard(&q)==ZARC_OK && q.dropped_saturated);
    CHECK(zarc_trigger_init(&q,4,8,5)==ZARC_OK);
    CHECK(!q.loss_saturated && !q.dropped_saturated && !q.missed_saturated);
    s.epoch=4; s.sequence=1;
    CHECK(zarc_trigger_capture(&q,&s)==ZARC_OK);
    /* Inject a boundary accounting state to exercise defensive saturation. */
    q.missed=UINT32_MAX;
    s.sequence=3;
    CHECK(zarc_trigger_capture(&q,&s)==ZARC_OK);
    CHECK(zarc_trigger_read(&q,4,8,100,&out)==ZARC_OK && out.sample.sequence==1);
    CHECK(out.missed==UINT32_MAX && out.missed_saturated && !out.dropped_saturated &&
          out.loss_saturated);
    return 0;
}
#endif
