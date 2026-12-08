/* SPDX-License-Identifier: MIT */
#include "journal_codec.h"
#include <assert.h>
#include <string.h>
int main(void)
{
    uint8_t b[P01_JOURNAL_BYTES];
    memset(b,0xff,sizeof b); assert(p01_journal_blank(b));
    struct p01_journal_record in={1,0,100,2,500,1},out={0};
    assert(p01_journal_encode(b,&in)&&!p01_journal_blank(b));
    assert(p01_journal_decode(b,&out)&&out.sequence==1&&out.code==100&&out.value==2);
    b[12]^=1; assert(!p01_journal_decode(b,&out)); b[12]^=1;
    memset(b+16,0xff,16); assert(!p01_journal_decode(b,&out));
    in.sequence=65; assert(!p01_journal_encode(b,&in));
    in.sequence=1; in.epoch=0; assert(!p01_journal_encode(b,&in));
    return 0;
}
