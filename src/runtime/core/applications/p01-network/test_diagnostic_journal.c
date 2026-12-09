/* SPDX-License-Identifier: MIT */
#include "zarc/diagnostic_journal.h"
#include "zarc/diagnostic_history_codec.h"
#include "../../tests/test_check.h"

struct storage { uint8_t slots[ZARC_DIAG_MAX_SLOTS][ZARC_DIAG_SLOT_SIZE]; bool tear, fail_sync; };
static bool read_slot(void *ctx,uint32_t index,uint8_t *out)
{
    struct storage *s=ctx;
    if (index>=ZARC_DIAG_MAX_SLOTS) return false;
    memcpy(out,s->slots[index],ZARC_DIAG_SLOT_SIZE); return true;
}
static bool write_slot(void *ctx,uint32_t index,const uint8_t *data)
{
    struct storage *s=ctx;
    if (index>=ZARC_DIAG_MAX_SLOTS) return false;
    memcpy(s->slots[index],data,s->tear?12u:ZARC_DIAG_SLOT_SIZE);
    return !s->tear;
}
static bool sync_slots(void *ctx) { return !((struct storage *)ctx)->fail_sync; }
static void erase_fixture(struct storage *s)
{
    memset(s->slots,0xff,sizeof s->slots);
    s->tear=false; s->fail_sync=false;
}
/* Maximum-capacity fixture. This is still host memory, not storage media: it
 * establishes the documented exhaustion behaviour, not physical persistence or
 * power-loss retention, which remain separate host and target activities. */
static uint8_t capacity_slots[ZARC_DIAG_MAX_SLOTS][ZARC_DIAG_SLOT_SIZE];
static bool capacity_read(void *ctx,uint32_t index,uint8_t *out)
{
    (void)ctx;
    if (index>=ZARC_DIAG_MAX_SLOTS) return false;
    memcpy(out,capacity_slots[index],ZARC_DIAG_SLOT_SIZE); return true;
}
static bool capacity_write(void *ctx,uint32_t index,const uint8_t *data)
{
    (void)ctx;
    if (index>=ZARC_DIAG_MAX_SLOTS) return false;
    memcpy(capacity_slots[index],data,ZARC_DIAG_SLOT_SIZE); return true;
}
static bool capacity_sync(void *ctx) { (void)ctx; return true; }
int main(void)
{
    static struct storage s; erase_fixture(&s);
    struct zarc_diag_backend b={&s,read_slot,write_slot,sync_slots,3};
    struct zarc_diag_journal j={0};
    struct zarc_record record={.epoch=5,.tick=123,.service=2,.code=100,.value=7,
        .kind=ZARC_RECORD_FAULT,.sequence=UINT64_C(0x100000001)}, out={0};
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(zarc_diag_read(&j,0,&out)==ZARC_DIAG_EMPTY);
    ZARC_TEST_CHECK(zarc_diag_append(&j,&record)==ZARC_DIAG_OK);
    /* Reopen using a fresh runtime object against the same storage. */
    struct zarc_diag_journal recovered={0};
    ZARC_TEST_CHECK(zarc_diag_open(&recovered,&b)==ZARC_DIAG_OK && recovered.next==1);
    ZARC_TEST_CHECK(zarc_diag_read(&recovered,0,&out)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(out.sequence==record.sequence && out.epoch==5 && out.tick==123 &&
        out.service==2 && out.code==100 && out.value==7 && out.kind==ZARC_RECORD_FAULT);
    /* A corrupt read after admission must block further appends until reopen. */
    s.slots[0][16]^=1;
    ZARC_TEST_CHECK(zarc_diag_read(&recovered,0,&out)==ZARC_DIAG_CORRUPT);
    ZARC_TEST_CHECK(!recovered.ready && recovered.next==1);
    ZARC_TEST_CHECK(zarc_diag_append(&recovered,&record)==ZARC_DIAG_INVALID);
    s.slots[0][16]^=1;
    ZARC_TEST_CHECK(zarc_diag_open(&recovered,&b)==ZARC_DIAG_OK && recovered.next==1);
    record.kind=ZARC_RECORD_LOG; record.sequence++;
    ZARC_TEST_CHECK(zarc_diag_append(&recovered,&record)==ZARC_DIAG_OK);
    record.sequence++;
    ZARC_TEST_CHECK(zarc_diag_append(&recovered,&record)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(zarc_diag_append(&recovered,&record)==ZARC_DIAG_FULL);
    s.slots[0][16]^=1;
    ZARC_TEST_CHECK(zarc_diag_open(&recovered,&b)==ZARC_DIAG_CORRUPT && !recovered.ready);

    erase_fixture(&s);
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_OK);
    s.tear=true;
    ZARC_TEST_CHECK(zarc_diag_append(&j,&record)==ZARC_DIAG_IO && !j.ready);
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_CORRUPT);
    erase_fixture(&s);
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_OK);
    s.fail_sync=true;
    ZARC_TEST_CHECK(zarc_diag_append(&j,&record)==ZARC_DIAG_IO && !j.ready);
    /* Unacknowledged writes may survive: reopen scans actual bytes. */
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_OK && j.next==1);
    record.kind=ZARC_RECORD_TELEMETRY;
    ZARC_TEST_CHECK(zarc_diag_append(&j,&record)==ZARC_DIAG_INVALID);
    memcpy(s.slots[2],s.slots[0],ZARC_DIAG_SLOT_SIZE);
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_CORRUPT);

    erase_fixture(&s);
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_OK);
    uint32_t epoch=0;
    uint64_t sequence=0;
    ZARC_TEST_CHECK(zarc_diag_begin_epoch(&j,&epoch,&sequence)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(epoch==1 && sequence==1);
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(zarc_diag_begin_epoch(&j,&epoch,&sequence)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(epoch==2 && sequence==2);
    ZARC_TEST_CHECK(zarc_diag_read(&j,1,&out)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(out.service==ZARC_DIAG_BOOT_SERVICE && out.code==ZARC_DIAG_BOOT_CODE);
    s.fail_sync=true;
    ZARC_TEST_CHECK(zarc_diag_begin_epoch(&j,&epoch,&sequence)==ZARC_DIAG_IO);
    ZARC_TEST_CHECK(epoch==2 && sequence==2 && !j.ready);
    s.fail_sync=false;
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_OK && j.next==3);
    ZARC_TEST_CHECK(zarc_diag_begin_epoch(&j,&epoch,&sequence)==ZARC_DIAG_FULL);
    erase_fixture(&s);
    b.slots=ZARC_DIAG_MAX_SLOTS;
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_OK);
    for (uint32_t i=0;i<ZARC_DIAG_MAX_SLOTS;++i) {
        const struct zarc_record entry={.epoch=1,.tick=i,.service=1,.sequence=(uint64_t)i+1,.kind=ZARC_RECORD_LOG};
        ZARC_TEST_CHECK(zarc_diag_append(&j,&entry)==ZARC_DIAG_OK);
    }
    const struct zarc_record extra={.epoch=1,.service=1,.sequence=ZARC_DIAG_MAX_SLOTS+1u,.kind=ZARC_RECORD_LOG};
    ZARC_TEST_CHECK(zarc_diag_append(&j,&extra)==ZARC_DIAG_FULL);
    ZARC_TEST_CHECK(zarc_diag_open(&j,&b)==ZARC_DIAG_OK && j.next==ZARC_DIAG_MAX_SLOTS);
    ZARC_TEST_CHECK(zarc_diag_read(&j,ZARC_DIAG_MAX_SLOTS-1u,&out)==ZARC_DIAG_OK && out.sequence==ZARC_DIAG_MAX_SLOTS);
    ZARC_TEST_CHECK(zarc_diag_open(&j,NULL)==ZARC_DIAG_INVALID && !j.ready);
    ZARC_TEST_CHECK(zarc_diag_read(&j,0,&out)==ZARC_DIAG_INVALID);

    /* Maximum capacity: exactly ZARC_DIAG_MAX_SLOTS records are accepted, the
     * next append is a qualified FULL stop, and every retained slot stays
     * readable afterwards instead of being overwritten. */
    memset(capacity_slots,0xff,sizeof capacity_slots);
    struct zarc_diag_backend full_backend={NULL,capacity_read,capacity_write,
        capacity_sync,ZARC_DIAG_MAX_SLOTS};
    struct zarc_diag_journal full={0};
    struct zarc_record entry={.epoch=1,.tick=0,.service=1,.code=1,.value=0,
        .sequence=1,.kind=ZARC_RECORD_LOG};
    ZARC_TEST_CHECK(zarc_diag_open(&full,&full_backend)==ZARC_DIAG_OK);
    for (uint32_t i=0;i<ZARC_DIAG_MAX_SLOTS;i++) {
        entry.tick=i; entry.sequence=(uint64_t)i+1u;
        ZARC_TEST_CHECK(zarc_diag_append(&full,&entry)==ZARC_DIAG_OK);
    }
    ZARC_TEST_CHECK(full.ready && full.next==ZARC_DIAG_MAX_SLOTS);
    entry.sequence++;
    ZARC_TEST_CHECK(zarc_diag_append(&full,&entry)==ZARC_DIAG_FULL && full.ready);
    ZARC_TEST_CHECK(zarc_diag_read(&full,0,&out)==ZARC_DIAG_OK && out.sequence==1);
    ZARC_TEST_CHECK(zarc_diag_read(&full,ZARC_DIAG_MAX_SLOTS-1,&out)==ZARC_DIAG_OK &&
        out.sequence==ZARC_DIAG_MAX_SLOTS && out.tick==ZARC_DIAG_MAX_SLOTS-1);
    /* One slot beyond the contract is refused, never clamped. */
    struct zarc_diag_backend oversized={NULL,capacity_read,capacity_write,capacity_sync,
        ZARC_DIAG_MAX_SLOTS+1u};
    ZARC_TEST_CHECK(zarc_diag_open(&full,&oversized)==ZARC_DIAG_INVALID && !full.ready);
    return 0;
}
