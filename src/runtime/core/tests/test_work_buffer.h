/* SPDX-License-Identifier: MIT */
#ifndef ZARC_WORK_BUFFER_TEST_H
#define ZARC_WORK_BUFFER_TEST_H
#include "zarc/work_buffer.h"
static int work_buffer_test(void)
{
    struct zarc_work_buffer_pool p = {0};
    struct zarc_buffer_ticket tickets[ZARC_WORK_BUFFER_COUNT], again = {0};
    uint8_t *bytes[ZARC_WORK_BUFFER_COUNT], *ptr = NULL;
    for (size_t i = 0; i < ZARC_WORK_BUFFER_COUNT; ++i) {
        CHECK(zarc_buffer_acquire(&p,&tickets[i],&bytes[i]) == ZARC_OK);
        bytes[i][0] = (uint8_t)(i + 1u);
        CHECK(zarc_buffer_ack(&p,tickets[i]) == ZARC_CONFLICT);
        CHECK(zarc_buffer_submit(&p,tickets[i]) == ZARC_OK);
        CHECK(zarc_buffer_submit(&p,tickets[i]) == ZARC_CONFLICT);
    }
    CHECK(zarc_buffer_acquire(&p,&again,&ptr) == ZARC_FULL && ptr == NULL);
    CHECK(zarc_buffer_cancel(&p,tickets[0]) == ZARC_OK);
    CHECK(zarc_buffer_cancel(&p,tickets[0]) == ZARC_OK);
    CHECK(bytes[0][0] == 1);
    CHECK(zarc_buffer_acquire(&p,&again,&ptr) == ZARC_FULL);
    CHECK(zarc_buffer_ack(&p,tickets[0]) == ZARC_OK);
    CHECK(zarc_buffer_ack(&p,tickets[0]) == ZARC_UNKNOWN);
    CHECK(zarc_buffer_acquire(&p,&again,&ptr) == ZARC_OK);
    CHECK(again.slot == tickets[0].slot && again.generation > tickets[0].generation);
    CHECK(ptr == bytes[0] && ptr[0] == 0);
    CHECK(zarc_buffer_ack(&p,tickets[0]) == ZARC_UNKNOWN);
    CHECK(zarc_buffer_cancel(&p,again) == ZARC_OK);
    CHECK(zarc_buffer_submit(&p,again) == ZARC_UNKNOWN);
    CHECK(zarc_buffer_ack(&p,tickets[1]) == ZARC_OK);
    CHECK(bytes[2][0] == 3 && bytes[3][0] == 4);
    p.slots[0].generation = UINT32_MAX;
    CHECK(zarc_buffer_acquire(&p,&again,&ptr) == ZARC_OK && again.slot == 1);
    CHECK(zarc_buffer_acquire(&p,&again,&ptr) == ZARC_FULL);
    CHECK(zarc_buffer_acquire(NULL,&again,&ptr) == ZARC_INVALID);
    struct zarc_work_buffer_pool exhausted={0};
    for (size_t i=0;i<ZARC_WORK_BUFFER_COUNT;++i) exhausted.slots[i].generation=UINT32_MAX;
    CHECK(zarc_buffer_acquire(&exhausted,&again,&ptr)==ZARC_UNAVAILABLE);

    /* Temporary pool fullness and permanent generation exhaustion share the
     * ZARC_FULL result but are distinguishable through zarc_buffer_exhausted. */
    struct zarc_work_buffer_pool x = {0};
    CHECK(!zarc_buffer_exhausted(&x));
    CHECK(zarc_buffer_acquire(&x,&again,&ptr) == ZARC_OK);
    CHECK(!zarc_buffer_exhausted(&x));
    for (uint8_t i = 0; i < ZARC_WORK_BUFFER_COUNT; ++i)
        x.slots[i].generation = UINT32_MAX;
    CHECK(zarc_buffer_exhausted(&x));
    CHECK(zarc_buffer_acquire(&x,&again,&ptr) == ZARC_FULL);
    CHECK(!zarc_buffer_exhausted(NULL));

    /* A request to cancel is not a terminal result or measured feedback. */
    struct zarc_work_buffer_pool q = {0};
    struct zarc_buffer_ticket first = {0}, next = {0};
    struct zarc_buffer_completion result = {{99,3}, ZARC_WORK_OUTCOME_UNKNOWN, false};
    CHECK(zarc_buffer_acquire(&q,&first,&ptr) == ZARC_OK);
    CHECK(zarc_buffer_ack_outcome(&q,first,ZARC_WORK_COMPLETED,&result) == ZARC_CONFLICT);
    CHECK(result.ticket.generation == 99);
    CHECK(zarc_buffer_submit(&q,first) == ZARC_OK);
    CHECK(zarc_buffer_ack_outcome(&q,first,ZARC_WORK_CANCELLED,&result) == ZARC_CONFLICT);
    CHECK(q.slots[first.slot].state == ZARC_BUFFER_PENDING && result.ticket.generation == 99);
    CHECK(zarc_buffer_cancel(&q,first) == ZARC_OK);
    CHECK(q.slots[first.slot].state == ZARC_BUFFER_CANCEL_PENDING && result.ticket.generation == 99);
    CHECK(zarc_buffer_ack_outcome(&q,first,ZARC_WORK_COMPLETED,&result) == ZARC_OK);
    CHECK(result.outcome == ZARC_WORK_COMPLETED && result.cancellation_requested);
    CHECK(zarc_buffer_acquire(&q,&next,&ptr) == ZARC_OK);
    CHECK(zarc_buffer_submit(&q,next) == ZARC_OK);
    CHECK(zarc_buffer_ack_outcome(&q,first,ZARC_WORK_CANCELLED,&result) == ZARC_UNKNOWN);
    CHECK(result.ticket.generation == first.generation && q.slots[next.slot].state == ZARC_BUFFER_PENDING);
    CHECK(zarc_buffer_cancel(&q,next) == ZARC_OK);
    CHECK(zarc_buffer_ack_outcome(&q,next,ZARC_WORK_CANCELLED,&result) == ZARC_OK);
    CHECK(result.outcome == ZARC_WORK_CANCELLED && result.cancellation_requested);
    CHECK(zarc_buffer_acquire(&q,&next,&ptr) == ZARC_OK);
    CHECK(zarc_buffer_submit(&q,next) == ZARC_OK);
    CHECK(zarc_buffer_ack_outcome(&q,next,(enum zarc_buffer_outcome)99,&result) == ZARC_INVALID);
    CHECK(result.outcome == ZARC_WORK_CANCELLED && q.slots[next.slot].state == ZARC_BUFFER_PENDING);
    CHECK(zarc_buffer_ack_outcome(&q,next,ZARC_WORK_OUTCOME_UNKNOWN,&result) == ZARC_OK);
    CHECK(result.outcome == ZARC_WORK_OUTCOME_UNKNOWN && !result.cancellation_requested);
    return 0;
}
#endif
