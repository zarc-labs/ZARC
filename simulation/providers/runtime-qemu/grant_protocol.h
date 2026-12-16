/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_GRANT_PROTOCOL_H
#define ZARC_GRANT_PROTOCOL_H
#include <stdint.h>
#define ZARC_QG_PAYLOAD 40u
#define ZARC_QG_PACKET 41u
#define ZARC_QG_READY "ZQG1"
struct zarc_qg_state {
    uint64_t time, epoch;
    uint32_t id;
    uint8_t retained[ZARC_QG_PAYLOAD];
    int seen, stopped;
};
/* Input and output are distinct complete packets. Returns 0 on refusal. */
int zarc_qg_apply(struct zarc_qg_state *, const uint8_t *, uint8_t *);
#endif
