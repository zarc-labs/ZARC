/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_SENSOR_LINKS_H
#define ZARC_SENSOR_LINKS_H
#include <stddef.h>
#include <stdint.h>
enum link_result { LINK_OK, LINK_LENGTH, LINK_TIMING, LINK_FORMAT, LINK_CHECKSUM };
struct sent_sample { uint8_t status, data[6]; };
static inline uint8_t sent_shift(uint8_t v)
{
    for (unsigned i=0;i<4;i++) v=(uint8_t)(((v<<1)^((v&8)?13:0))&15);
    return v;
}
static inline uint8_t sent_crc(const uint8_t data[6])
{
    uint8_t v=5;
    for (unsigned i=0;i<6;i++) v=sent_shift(v)^data[i];
    return sent_shift(v);
}
/* Falling-edge intervals, in already normalized integer ticks. */
static inline enum link_result sent_decode(const uint16_t *p, size_t n, struct sent_sample *out)
{
    if (!p || !out || n!=9) return LINK_LENGTH;
    if (p[0]!=56) return LINK_TIMING;
    for (unsigned i=1;i<9;i++) if (p[i]<12 || p[i]>27) return LINK_TIMING;
    struct sent_sample s;
    s.status=(uint8_t)(p[1]-12);
    for (unsigned i=0;i<6;i++) s.data[i]=(uint8_t)(p[i+2]-12);
    if (sent_crc(s.data)!=p[8]-12) return LINK_CHECKSUM;
    *out=s;
    return LINK_OK;
}
/* One pre-aligned logical current-level pair per bit; rising=0, falling=1.
 * Selected PSI5 10P frame: two zero start bits, ten LSB-first data bits,
 * even parity. No analog levels, edge recovery, timing or sync scheduling. */
static inline enum link_result psi5_decode(const uint8_t *halves, size_t n, uint16_t *out)
{
    if (!halves || !out || n!=26) return LINK_LENGTH;
    uint16_t data=0; unsigned parity=0;
    for (unsigned i=0;i<13;i++) {
        unsigned a=halves[2*i], b=halves[2*i+1];
        if (a>1 || b>1 || a==b) return LINK_FORMAT;
        if (i<2) { if (a) return LINK_FORMAT; }
        else if (i<12) { data|=(uint16_t)(a<<(i-2)); parity^=a; }
        else if (parity!=a) return LINK_CHECKSUM;
    }
    *out=data;
    return LINK_OK;
}
#endif
