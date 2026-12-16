/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_DEVICE_OWNERSHIP_H
#define ZARC_ZEPHYR_DEVICE_OWNERSHIP_H
#include <zephyr/kernel.h>
#include "zarc/resource_provider.h"

/* Stable storage. Register during trusted composition before enabling
 * concurrent access. The selected resource bank is exclusively operated
 * by its designated writer; callers must not bypass this entry point.
 * Snapshot owner samples actual device state separately from command
 * acknowledgement, and readers see a coherent versioned record. */
struct zarc_zephyr_device_snapshot {
    uint64_t version;
    uint32_t value;
    bool valid;
};
struct zarc_zephyr_owned_device {
    struct k_spinlock lock;
    struct zarc_resource_bank *bank;
    k_tid_t writer, snapshot_owner;
    uint64_t command_epoch;
    uint8_t resource;
    bool writing;
    struct zarc_zephyr_device_snapshot snapshot;
};
static inline enum zarc_result zarc_zephyr_device_init(
    struct zarc_zephyr_owned_device *device,struct zarc_resource_bank *bank,
    uint8_t resource,k_tid_t writer,k_tid_t snapshot_owner)
{
    if (!device || !bank || !bank->configured || !writer || !snapshot_owner ||
        !(bank->selected&zarc_resource_bit(resource))) return ZARC_INVALID;
    if (device->bank) return ZARC_CONFLICT;
    device->bank=bank; device->resource=resource;
    device->writer=writer; device->snapshot_owner=snapshot_owner;
    return ZARC_OK;
}
static inline enum zarc_result zarc_zephyr_device_write(
    struct zarc_zephyr_owned_device *device,uint32_t value)
{
    if (!device || !device->bank || k_is_in_isr() ||
        k_current_get()!=device->writer) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&device->lock);
    if (device->writing || device->command_epoch==UINT64_MAX) {
        k_spin_unlock(&device->lock,key);
        return ZARC_UNAVAILABLE;
    }
    device->writing=true;
    ++device->command_epoch;
    device->snapshot.valid=false;
    k_spin_unlock(&device->lock,key);
    /* Native provider operation is outside the shared state lock. */
    enum zarc_result result=zarc_resource_bank_write(device->bank,device->resource,value);
    key=k_spin_lock(&device->lock);
    device->writing=false;
    k_spin_unlock(&device->lock,key);
    return result;
}
static inline enum zarc_result zarc_zephyr_device_observe_begin(
    struct zarc_zephyr_owned_device *device,uint64_t *epoch)
{
    if (!device || !device->bank || !epoch || k_is_in_isr() ||
        k_current_get()!=device->snapshot_owner) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&device->lock);
    enum zarc_result result=device->writing ? ZARC_UNAVAILABLE : ZARC_OK;
    if (result==ZARC_OK) *epoch=device->command_epoch;
    k_spin_unlock(&device->lock,key);
    return result;
}
/* Publish only after an authorized observation; a concurrent command
 * invalidates the observation. Version never wraps. No physical effect is
 * inferred from command success, and no lock is held during observation. */
static inline enum zarc_result zarc_zephyr_device_observe_publish(
    struct zarc_zephyr_owned_device *device,uint64_t epoch,uint32_t value)
{
    if (!device || !device->bank || k_is_in_isr() ||
        k_current_get()!=device->snapshot_owner) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&device->lock);
    enum zarc_result result=ZARC_UNAVAILABLE;
    if (!device->writing && epoch==device->command_epoch &&
        device->snapshot.version!=UINT64_MAX) {
        ++device->snapshot.version;
        device->snapshot.value=value;
        device->snapshot.valid=true;
        result=ZARC_OK;
    } else if (!device->writing && epoch==device->command_epoch &&
               device->snapshot.version==UINT64_MAX) {
        /* A fresh observation cannot be represented; do not retain the old
         * value as a valid current snapshot after refusing publication. */
        device->snapshot.valid=false;
    }
    k_spin_unlock(&device->lock,key);
    return result;
}
static inline enum zarc_result zarc_zephyr_device_read(
    struct zarc_zephyr_owned_device *device,struct zarc_zephyr_device_snapshot *out)
{
    if (!device || !device->bank || !out) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&device->lock);
    *out=device->snapshot;
    k_spin_unlock(&device->lock,key);
    return out->valid ? ZARC_OK : ZARC_UNAVAILABLE;
}

/* Shared application state uses an explicitly selected single native writer
 * and synchronized, coherent versioned reads. No dynamic allocation. */
struct zarc_zephyr_shared_value {
    struct k_spinlock lock;
    k_tid_t writer;
    uint64_t version;
    uint32_t value;
};
static inline enum zarc_result zarc_zephyr_shared_write(
    struct zarc_zephyr_shared_value *state,uint32_t value)
{
    if (!state || !state->writer || k_is_in_isr() ||
        state->writer!=k_current_get()) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&state->lock);
    enum zarc_result result=ZARC_FULL;
    if (state->version!=UINT64_MAX) {
        state->value=value; ++state->version; result=ZARC_OK;
    }
    k_spin_unlock(&state->lock,key);
    return result;
}
static inline enum zarc_result zarc_zephyr_shared_read(
    struct zarc_zephyr_shared_value *state,uint32_t *value,uint64_t *version)
{
    if (!state || !state->writer || !value || !version) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&state->lock);
    *value=state->value; *version=state->version;
    k_spin_unlock(&state->lock,key);
    return *version ? ZARC_OK : ZARC_UNAVAILABLE;
}
#endif
