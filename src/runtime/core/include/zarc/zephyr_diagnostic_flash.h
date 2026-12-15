/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_DIAGNOSTIC_FLASH_H
#define ZARC_ZEPHYR_DIAGNOSTIC_FLASH_H
/* Candidate Zephyr provider for an explicitly allocated dedicated flash area.
 * Single owner; synchronous writes on the diagnostic consumer path only.
 * Never erase or guess a partition. This provider detects accidental
 * corruption; it is not an authenticated or rollback-protected store.
 */
#include <zephyr/device.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/storage/flash_map.h>
#include "zarc/diagnostic_journal.h"

#define ZARC_DIAG_FLASH_MAX_STRIDE 128u
struct zarc_diag_flash {
    const struct flash_area *area;
    size_t stride;
    uint32_t slots;
};

static inline bool zarc_diag_flash_read(void *context,uint32_t index,uint8_t *data)
{
    struct zarc_diag_flash *f=context;
    if (!f || !f->area || !data || index>=f->slots) return false;
    uint8_t raw[ZARC_DIAG_FLASH_MAX_STRIDE] __aligned(ZARC_DIAG_FLASH_MAX_STRIDE);
    if (flash_area_read(f->area,(off_t)(index*f->stride),raw,f->stride)) return false;
    /* Padding remains erased even for populated slots. */
    for (size_t i=ZARC_DIAG_SLOT_SIZE;i<f->stride;i++) if (raw[i]!=0xffu) return false;
    memcpy(data,raw,ZARC_DIAG_SLOT_SIZE);
    return true;
}
static inline bool zarc_diag_flash_write(void *context,uint32_t index,const uint8_t *data)
{
    struct zarc_diag_flash *f=context;
    if (!f || !f->area || !data || index>=f->slots) return false;
    uint8_t raw[ZARC_DIAG_FLASH_MAX_STRIDE] __aligned(ZARC_DIAG_FLASH_MAX_STRIDE);
    memset(raw,0xff,f->stride);
    memcpy(raw,data,ZARC_DIAG_SLOT_SIZE);
    return flash_area_write(f->area,(off_t)(index*f->stride),raw,f->stride)==0;
}
static inline bool zarc_diag_flash_sync(void *context)
{
    /* The selected Zephyr driver must provide synchronous completion.
     * The journal independently reads back the slot after this call. */
    struct zarc_diag_flash *f=context;
    return f && f->area && device_is_ready(flash_area_get_device(f->area));
}
static inline bool zarc_diag_flash_open(struct zarc_diag_flash *f,uint8_t area_id,
    struct zarc_diag_backend *backend)
{
    if (!f || !backend || f->area) return false;
    const struct flash_area *area;
    if (flash_area_open(area_id,&area)) return false;
    const struct device *dev=flash_area_get_device(area);
    if (!device_is_ready(dev)) { flash_area_close(area); return false; }
    const struct flash_parameters *p=flash_get_parameters(dev);
    if (!p || p->erase_value!=0xffu || !p->write_block_size ||
        p->write_block_size>ZARC_DIAG_FLASH_MAX_STRIDE ||
        (p->write_block_size&(p->write_block_size-1u)) ||
        area->fa_off<0 || (size_t)area->fa_off%p->write_block_size) {
        flash_area_close(area); return false;
    }
    size_t stride=((ZARC_DIAG_SLOT_SIZE+p->write_block_size-1u)/p->write_block_size)*p->write_block_size;
    /* Do not silently discard remainder or share a partition with another owner. */
    if (!stride || stride>ZARC_DIAG_FLASH_MAX_STRIDE || area->fa_size%stride ||
        !area->fa_size || area->fa_size/stride>ZARC_DIAG_MAX_SLOTS) {
        flash_area_close(area); return false;
    }
    f->area=area; f->stride=stride; f->slots=(uint32_t)(area->fa_size/stride);
    *backend=(struct zarc_diag_backend){f,zarc_diag_flash_read,zarc_diag_flash_write,
        zarc_diag_flash_sync,f->slots};
    return true;
}
static inline void zarc_diag_flash_close(struct zarc_diag_flash *f)
{
    if (f && f->area) { flash_area_close(f->area); memset(f,0,sizeof *f); }
}
#endif
