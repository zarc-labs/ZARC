/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_P01_PROTOCOL_H
#define ZARC_P01_PROTOCOL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
enum { P01_FRONT=1, P01_REAR=2, P01_BODY=3, P01_POWER=4 };
enum { P01_SIZE=8, P01_PORT=42001 };
/* Start-of-frame marker and the two declared bench payload revisions. */
enum { P01_MARKER=0x5a, P01_WIRE_V1=1, P01_WIRE_V2=2 };
/* Private benign bench contract, not a normative automotive protocol.
 * No authentication, global time, or restart authority is inferred. */
static inline void p01_encode(uint8_t p[P01_SIZE], uint8_t role, uint32_t seq, uint8_t value)
{
    p[0]=P01_MARKER; p[1]=P01_WIRE_V1; p[2]=role; p[3]=value;
    p[4]=(uint8_t)(seq>>24); p[5]=(uint8_t)(seq>>16);
    p[6]=(uint8_t)(seq>>8); p[7]=(uint8_t)seq;
}
static inline bool p01_decode(const uint8_t *p, size_t n, uint8_t role,
                              uint32_t *seq, uint8_t *value)
{
    if (!p || !seq || !value || n!=P01_SIZE || role<P01_FRONT || role>P01_POWER ||
        p[0]!=P01_MARKER || p[1]!=P01_WIRE_V1 || p[2]!=role || p[3]>1) return false;
    uint32_t s=((uint32_t)p[4]<<24)|((uint32_t)p[5]<<16)|((uint32_t)p[6]<<8)|p[7];
    if (!s) return false;
    *seq=s; *value=p[3]; return true;
}
/* Selected CAN FD bench binding v2. UDP telemetry remains v1 and uses
 * the zone's local monotonic observation sequence. The boot epoch is
 * journal-local continuity, not an authenticated peer identity.
 * The firmware puts the raw CAN FD data length code in can_frame.dlc, the
 * representation Zephyr converts with can_dlc_to_bytes(); code 9 is 12 bytes. */
enum { P01_CAN_DLC=9 };
/* Payload bytes encoded by a raw CAN FD data length code: codes 0..8 carry
 * their own count, codes 9..15 carry 12,16,20,24,32,48,64 bytes. */
#define P01_CAN_DLC_BYTES(dlc) (                                          \
    (dlc)<9 ? (dlc) : (dlc)==9 ? 12 : (dlc)==10 ? 16 : (dlc)==11 ? 20 :   \
    (dlc)==12 ? 24 : (dlc)==13 ? 32 : (dlc)==14 ? 48 : 64)
enum { P01_CAN_SIZE=P01_CAN_DLC_BYTES(P01_CAN_DLC) };
_Static_assert(P01_CAN_DLC==9 && P01_CAN_SIZE==12,
    "CAN FD bench frame must stay on DLC code 9 with its 12-byte payload");
static inline void p01_can_encode(uint8_t p[P01_CAN_SIZE],uint8_t role,
    uint32_t epoch,uint32_t seq,uint8_t value)
{
    p01_encode(p,role,seq,value);
    p[1]=P01_WIRE_V2;
    p[8]=(uint8_t)(epoch>>24); p[9]=(uint8_t)(epoch>>16);
    p[10]=(uint8_t)(epoch>>8); p[11]=(uint8_t)epoch;
}
static inline bool p01_can_decode(const uint8_t *p,size_t n,uint8_t role,
    uint32_t *epoch,uint32_t *seq,uint8_t *value)
{
    if (!p || !epoch || !seq || !value || n!=P01_CAN_SIZE ||
        role<P01_FRONT || role>P01_POWER || p[0]!=P01_MARKER || p[1]!=P01_WIRE_V2 ||
        p[2]!=role || p[3]>1) return false;
    const uint32_t e=((uint32_t)p[8]<<24)|((uint32_t)p[9]<<16)|
        ((uint32_t)p[10]<<8)|p[11];
    const uint32_t s=((uint32_t)p[4]<<24)|((uint32_t)p[5]<<16)|
        ((uint32_t)p[6]<<8)|p[7];
    if (!e || !s) return false;
    *epoch=e; *seq=s; *value=p[3];
    return true;
}
#endif
