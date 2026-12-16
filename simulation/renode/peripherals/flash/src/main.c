/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/storage/flash_map.h>
#include <zephyr/sys/printk.h>
#include <string.h>
#include <stdint.h>
/* Destructive only within the board's dedicated storage partition.
 * Candidate SIL fixture; physical execution requires explicit erase authorization. */
static int erased(const struct flash_area *fa)
{
    uint8_t bytes[256] __aligned(32);
    for (size_t offset=0; offset<fa->fa_size;) {
        const size_t remaining=fa->fa_size-offset;
        const size_t count=remaining<sizeof bytes?remaining:sizeof bytes;
        if (flash_area_read(fa,(off_t)offset,bytes,count)) return 0;
        for (size_t i=0;i<count;++i)
            if (bytes[i]!=0xff) return 0;
        offset+=count;
    }
    return 1;
}
int main(void)
{
    const struct flash_area *fa;
    uint8_t expected[32] __aligned(32);
    uint8_t observed[32] __aligned(32);
    if (flash_area_open(FIXED_PARTITION_ID(storage_partition),&fa)) {
        printk("ZARC-FLASH FAIL open\n"); return 1;
    }
    if (fa->fa_size<sizeof expected || flash_area_erase(fa,0,fa->fa_size) ||
        !erased(fa)) { goto fail; }
    for (unsigned int i=0;i<sizeof expected;i++) expected[i]=(uint8_t)(i ^ 0xa5);
    if (flash_area_write(fa,0,expected,sizeof expected) ||
        flash_area_read(fa,0,observed,sizeof observed) ||
        memcmp(expected,observed,sizeof expected)) { goto fail; }
    if (flash_area_erase(fa,0,fa->fa_size) || !erased(fa)) { goto fail; }
    flash_area_close(fa);
    printk("ZARC-FLASH ERASE WRITE READ ERASE OK\n");
    return 0;
fail:
    flash_area_close(fa);
    printk("ZARC-FLASH FAIL\n");
    return 1;
}
