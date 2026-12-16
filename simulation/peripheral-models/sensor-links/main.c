/* SPDX-License-Identifier: Apache-2.0 */
#include "links.h"
#include <string.h>
#ifdef __ZEPHYR__
#include <zephyr/sys/printk.h>
#define OUT printk
#else
#include <stdio.h>
#define OUT printf
#endif
#define CHECK(x) do { if (!(x)) { OUT("FAIL line %d\n", __LINE__); return 1; } } while (0)
int main(void)
{
    const uint8_t expected[6]={4,10,12,4,10,12};
    uint16_t p[9]={56,12,16,22,24,16,22,24,22};
    struct sent_sample s={0};
    CHECK(sent_crc(expected)==10);
    CHECK(sent_decode(p,9,&s)==LINK_OK && !memcmp(s.data,expected,6) && s.status==0);
    p[1]=27; CHECK(sent_decode(p,9,&s)==LINK_OK && s.status==15);
    p[8]=23; CHECK(sent_decode(p,9,&s)==LINK_CHECKSUM && s.status==15);
    p[8]=22; p[3]=11; CHECK(sent_decode(p,9,&s)==LINK_TIMING);
    p[3]=28; CHECK(sent_decode(p,9,&s)==LINK_TIMING);
    p[3]=22; p[0]=55; CHECK(sent_decode(p,9,&s)==LINK_TIMING);
    p[0]=56; CHECK(sent_decode(p,8,&s)==LINK_LENGTH);
    CHECK(sent_decode(p,9,&s)==LINK_OK && !memcmp(s.data,expected,6));
    OUT("PASS SENT\n");
    /* 0x155: five one bits, even parity bit one. */
    uint8_t bits[26]={0,1,0,1,1,0,0,1,1,0,0,1,1,0,0,1,1,0,0,1,1,0,0,1,1,0};
    uint16_t value=0;
    CHECK(psi5_decode(bits,26,&value)==LINK_OK && value==0x155);
    bits[24]=0; bits[25]=1;
    CHECK(psi5_decode(bits,26,&value)==LINK_CHECKSUM && value==0x155);
    bits[24]=1; bits[25]=0; bits[0]=1; bits[1]=0;
    CHECK(psi5_decode(bits,26,&value)==LINK_FORMAT);
    bits[0]=0; bits[1]=1; bits[4]=1; bits[5]=1;
    CHECK(psi5_decode(bits,26,&value)==LINK_FORMAT);
    bits[5]=0; CHECK(psi5_decode(bits,24,&value)==LINK_LENGTH);
    for (unsigned x=0;x<1024;x++) {
        unsigned parity=0;
        for (unsigned i=0;i<10;i++) { unsigned b=(x>>i)&1; bits[4+2*i]=(uint8_t)b; bits[5+2*i]=(uint8_t)(1-b); parity^=b; }
        bits[24]=(uint8_t)parity; bits[25]=(uint8_t)(1-parity);
        CHECK(psi5_decode(bits,26,&value)==LINK_OK && value==x);
    }
    OUT("PASS PSI5\nZARC_SENSOR_LINKS_PASS\n");
    return 0;
}
