/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_FIXTURE_CONTRACT_H
#define ZARC_FIXTURE_CONTRACT_H
#include <stdbool.h>
#include <stdint.h>
static inline bool zarc_fixture_payload_valid(const uint8_t bytes[8], unsigned int seq)
{
    return bytes[0]==0x5a && bytes[1]==1 && bytes[2]==seq && bytes[3]<=1 &&
           bytes[4]==0x11 && bytes[5]==0x22 && bytes[6]==0x33 && bytes[7]==0x44;
}
static inline unsigned int zarc_fixture_duty(unsigned int input, unsigned int configured)
{
    return input == 1 ? configured : 0;
}
#endif
