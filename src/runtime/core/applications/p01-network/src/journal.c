/* SPDX-License-Identifier: MIT */
/* Opt-in isolated reference bench only. No automatic flash erase, no writes
 * outside the board's dedicated storage partition. Torn records block reuse.
 * An exhausted journal refuses further writes; retention policy is explicit.
 */
#include <zephyr/kernel.h>
#include <zephyr/storage/flash_map.h>
#include <zephyr/sys/printk.h>
#include <string.h>
#include "journal.h"

static const struct flash_area *area;
static uint32_t count;
static bool valid;

void p01_journal_close(void)
{
    if (area) flash_area_close(area);
    area=NULL; valid=false;
}
int p01_journal_open(void)
{
    if (area) return -1;
    if (flash_area_open(FIXED_PARTITION_ID(storage_partition),&area)) return -1;
    size_t alignment=flash_area_align(area);
    if (!alignment||P01_JOURNAL_BYTES%alignment||
        area->fa_size<P01_JOURNAL_BYTES*P01_JOURNAL_SLOTS) goto fail;
    bool blank_seen=false;
    count=0;
    for (uint32_t i=0;i<P01_JOURNAL_SLOTS;i++) {
        uint8_t slot[P01_JOURNAL_BYTES] __aligned(32);
        if (flash_area_read(area,(off_t)i*P01_JOURNAL_BYTES,slot,sizeof slot)) goto fail;
        if (p01_journal_blank(slot)) { blank_seen=true; continue; }
        struct p01_journal_record row;
        if (blank_seen||!p01_journal_decode(slot,&row)||row.sequence!=i+1) goto fail;
        ++count;
        printk("ZARC-P01-JOURNAL RETAINED seq=%u kind=%u code=%u value=%u tick=%u epoch=%u\n",
            (unsigned)row.sequence,(unsigned)row.kind,(unsigned)row.code,
            (unsigned)row.value,(unsigned)row.tick,(unsigned)row.epoch);
    }
    valid=true;
    printk("ZARC-P01-JOURNAL READY retained=%u capacity=%u\n",(unsigned)count,P01_JOURNAL_SLOTS);
    return 0;
fail:
    p01_journal_close();
    return -1;
}
int p01_journal_append(uint32_t kind,uint32_t code,uint32_t value,uint32_t tick,uint32_t epoch)
{
    uint8_t slot[P01_JOURNAL_BYTES] __aligned(32), observed[P01_JOURNAL_BYTES] __aligned(32);
    if (!valid||!area||count>=P01_JOURNAL_SLOTS) return -1;
    off_t offset=(off_t)count*P01_JOURNAL_BYTES;
    const struct p01_journal_record row={count+1,kind,code,value,tick,epoch};
    if (!p01_journal_encode(slot,&row)||flash_area_read(area,offset,observed,sizeof observed)||
        !p01_journal_blank(observed)||flash_area_write(area,offset,slot,sizeof slot)||
        flash_area_read(area,offset,observed,sizeof observed)||memcmp(slot,observed,sizeof slot)) {
        valid=false; return -1;
    }
    ++count;
    printk("ZARC-P01-JOURNAL COMMIT seq=%u code=%u\n",(unsigned)count,(unsigned)code);
    return 0;
}
