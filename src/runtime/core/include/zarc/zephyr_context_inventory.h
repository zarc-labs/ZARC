/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_CONTEXT_INVENTORY_H
#define ZARC_ZEPHYR_CONTEXT_INVENTORY_H
#include <zephyr/kernel.h>
#include <string.h>
#include "zarc/core.h"

#if !defined(CONFIG_THREAD_MONITOR) || !defined(CONFIG_THREAD_NAME) || !defined(CONFIG_THREAD_STACK_INFO)
#error Native context collection requires thread monitoring, names and stack information
#endif

#define ZARC_NATIVE_CONTEXT_CAPACITY 32u
#define ZARC_NATIVE_CONTEXT_NAME 48u
struct zarc_native_thread_record {
    char name[ZARC_NATIVE_CONTEXT_NAME];
    int priority;
    size_t usable_stack_bytes;
};
struct zarc_native_thread_inventory {
    size_t count;
    bool overflow, unnamed, duplicate;
    struct zarc_native_thread_record records[ZARC_NATIVE_CONTEXT_CAPACITY];
};
static inline void zarc_native_collect_thread(const struct k_thread *thread,void *context)
{
    struct zarc_native_thread_inventory *out=context;
    if (out->count==ZARC_NATIVE_CONTEXT_CAPACITY) {
        out->overflow=true; return;
    }
    const char *name=k_thread_name_get((k_tid_t)thread);
    struct zarc_native_thread_record *record=&out->records[out->count++];
    if (!name || !*name || strlen(name)>=sizeof record->name) {
        out->unnamed=true;
    } else {
        memcpy(record->name,name,strlen(name)+1);
    }
    record->priority=k_thread_priority_get((k_tid_t)thread);
    record->usable_stack_bytes=thread->stack_info.size;
}
/* Native enumeration holds the kernel thread-list lock. The callback
 * copies bounded metadata only; no logging, waiting or stack scanning.
 * Use a separately approved map report for full reservations/guard bytes. */
static inline enum zarc_result zarc_native_collect_threads(
    struct zarc_native_thread_inventory *out)
{
    if (!out || k_is_in_isr()) return ZARC_INVALID;
    memset(out,0,sizeof *out);
    k_thread_foreach(zarc_native_collect_thread,out);
    for (size_t i=0;i<out->count;++i)
        for (size_t j=0;j<i;++j)
            if (out->records[i].name[0] &&
                !strcmp(out->records[i].name,out->records[j].name)) out->duplicate=true;
    return out->overflow || out->unnamed || out->duplicate ? ZARC_UNAVAILABLE : ZARC_OK;
}

/* Static, explicitly instrumented callback entries. Call mark from the
 * actual native handler; observed execution domain is measured rather
 * than assumed from the declaration. Uninstrumented callbacks are not
 * discovered by this probe and require build inventory reconciliation. */
struct zarc_native_callback_probe {
    struct k_spinlock lock;
    uint32_t count;
    bool in_isr,in_thread,overflow;
};
struct zarc_native_callback_record {
    uint32_t count;
    bool in_isr,in_thread,overflow;
};
static inline void zarc_native_callback_mark(struct zarc_native_callback_probe *probe)
{
    k_spinlock_key_t key=k_spin_lock(&probe->lock);
    if (k_is_in_isr()) probe->in_isr=true;
    else probe->in_thread=true;
    if (probe->count==UINT32_MAX) probe->overflow=true;
    else ++probe->count;
    k_spin_unlock(&probe->lock,key);
}
static inline struct zarc_native_callback_record zarc_native_callback_snapshot(
    struct zarc_native_callback_probe *probe)
{
    k_spinlock_key_t key=k_spin_lock(&probe->lock);
    struct zarc_native_callback_record result={
        probe->count,probe->in_isr,probe->in_thread,probe->overflow};
    k_spin_unlock(&probe->lock,key);
    return result;
}
/* RT-002/019: map every actual named native thread to a supplied
 * approved allocation, rather than only checking selected test threads.
 * Kernel, vendor and workqueue threads must be included explicitly.
 * Stack reservations are full allocation values, usable native stack
 * observations are lower bounds; reconcile linker/ISR reserves separately.
 * The caller pins the approved build manifest and names. */
struct zarc_native_thread_allocation {
    char name[ZARC_NATIVE_CONTEXT_NAME];
    uint32_t id,owner,trigger;
    int priority;
    size_t reserved_stack_bytes;
    uint64_t deadline_ticks,cpu_ticks,max_blocking_ticks;
    bool blocking_not_applicable;
};
static inline enum zarc_result zarc_native_reconcile_threads(
    const struct zarc_native_thread_inventory *inventory,
    const struct zarc_native_thread_allocation *allocations,size_t count)
{
    if (!inventory || !allocations || !count || count>ZARC_NATIVE_CONTEXT_CAPACITY ||
        inventory->count>ZARC_NATIVE_CONTEXT_CAPACITY) return ZARC_INVALID;
    if (inventory->overflow || inventory->unnamed || inventory->duplicate ||
        inventory->count!=count) return ZARC_UNAVAILABLE;
    uint32_t seen=0;
    for (size_t i=0;i<count;++i) {
        const struct zarc_native_thread_allocation *a=&allocations[i];
        if (!a->name[0] || !memchr(a->name,0,sizeof a->name) ||
            !a->id || !a->owner || !a->trigger || !a->reserved_stack_bytes ||
            !a->deadline_ticks || !a->cpu_ticks || a->cpu_ticks>a->deadline_ticks ||
            (!a->max_blocking_ticks && !a->blocking_not_applicable)) return ZARC_INVALID;
        for (size_t j=0;j<i;++j)
            if (a->id==allocations[j].id || !strcmp(a->name,allocations[j].name))
                return ZARC_CONFLICT;
        size_t j=0;
        while (j<inventory->count && strcmp(a->name,inventory->records[j].name)) ++j;
        if (j==inventory->count || (seen&(UINT32_C(1)<<j))) return ZARC_UNAVAILABLE;
        seen|=UINT32_C(1)<<j;
        if (a->priority!=inventory->records[j].priority ||
            !inventory->records[j].usable_stack_bytes ||
            inventory->records[j].usable_stack_bytes>a->reserved_stack_bytes)
            return ZARC_UNAVAILABLE;
    }
    return ZARC_OK;
}
#endif
