/* SPDX-License-Identifier: MIT */
#include "zarc/diagnostic_readonly.h"
#include "../../tests/test_check.h"

static uint8_t stored[ZARC_DIAG_SLOT_SIZE];
static bool read_slot(void *ctx,uint32_t index,uint8_t *out)
{
    (void)ctx;
    if (index) return false;
    memcpy(out,stored,sizeof stored); return true;
}
static bool refuse_write(void *ctx,uint32_t index,const uint8_t *data)
{
    (void)ctx; (void)index; (void)data; return false;
}
static bool refuse_sync(void *ctx) { (void)ctx; return false; }
int main(void)
{
    struct zarc_diag_backend backend={NULL,read_slot,refuse_write,refuse_sync,1};
    struct zarc_diag_journal j={0};
    uint8_t count[]={0x22,0xf1,0x00}, last[]={0x22,0xf1,0x01};
    uint8_t out[ZARC_P01_DIAG_RESPONSE_MAX], original[sizeof stored];
    memset(stored,0xff,sizeof stored);
    ZARC_TEST_CHECK(zarc_diag_open(&j,&backend)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(zarc_diag_readonly_exchange(&j,true,count,3,out,sizeof out)==8);
    ZARC_TEST_CHECK(!memcmp(out,(uint8_t[]){0x62,0xf1,0,1,0,0,0,0},8));
    ZARC_TEST_CHECK(zarc_diag_readonly_exchange(&j,true,last,3,out,sizeof out)==3&&out[2]==0x22);
    struct zarc_record r={.kind=ZARC_RECORD_FAULT,.epoch=2,.tick=3,.service=4,
        .code=5,.value=6,.sequence=UINT64_C(0x100000007)};
    ZARC_TEST_CHECK(zarc_diag_encode(&r,stored));
    memcpy(original,stored,sizeof stored);
    ZARC_TEST_CHECK(zarc_diag_open(&j,&backend)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(zarc_diag_readonly_exchange(&j,true,last,3,out,sizeof out)==33);
    ZARC_TEST_CHECK(!memcmp(out,(uint8_t[]){0x62,0xf1,1,1,0,0,0,0,2,0,0,0,3,
        0,0,0,4,0,0,0,5,0,0,0,6,0,0,0,1,0,0,0,7},33));
    ZARC_TEST_CHECK(zarc_diag_readonly_exchange(&j,false,last,3,out,sizeof out)==3&&out[2]==0x33);
    ZARC_TEST_CHECK(zarc_diag_readonly_exchange(&j,true,(uint8_t[]){0x2e},1,out,sizeof out)==3&&out[2]==0x11);
    ZARC_TEST_CHECK(zarc_diag_readonly_exchange(&j,true,last,2,out,sizeof out)==3&&out[2]==0x13);
    ZARC_TEST_CHECK(zarc_diag_readonly_exchange(&j,true,(uint8_t[]){0x22,0,0},3,out,sizeof out)==3&&out[2]==0x31);
    ZARC_TEST_CHECK(zarc_diag_readonly_exchange(&j,true,last,3,out,1)==0);
    ZARC_TEST_CHECK(!memcmp(original,stored,sizeof stored));
    stored[4]^=1;
    ZARC_TEST_CHECK(zarc_diag_readonly_exchange(&j,true,last,3,out,sizeof out)==3&&out[2]==0x22);
    return 0;
}
