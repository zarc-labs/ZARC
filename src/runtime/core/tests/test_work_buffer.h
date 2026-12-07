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
    return 0;
}
#endif
