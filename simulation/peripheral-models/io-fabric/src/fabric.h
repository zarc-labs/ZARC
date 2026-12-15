/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_IO_FABRIC_H
#define ZARC_IO_FABRIC_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

enum result { OK, RANGE, BUSY, OFF, FAULT, EMPTY, FULL, CONFLICT };
enum power { ACTIVE, SLEEP, DOWN };
enum { CAP = 64, PAGE = 16, BLOCK = 8, IRQ_DONE = 1, IRQ_ERROR = 2 };
struct fabric {
    enum power power;
    uint8_t nor[CAP], block[CAP], ram[CAP], staged[CAP];
    size_t dst, len;
    bool busy, dma_fault;
    unsigned irq, mask, dac;
    uint8_t address[2];
    uint16_t sensor[2];
    uint8_t frames[2][BLOCK];
    size_t head, count;
    bool drop;
    unsigned lost;
    /* Lifetime model evidence across reset/power-down; not persistent storage. */
    uint32_t prior_lost,reset_discarded_frames,reset_aborted_dma;
    bool accounting_saturated;
};
static inline bool span(size_t at, size_t n) { return n != 0 && at < CAP && n <= CAP - at; }
static inline void account(struct fabric *f,uint32_t *counter,uint32_t amount) {
    if (UINT32_MAX-*counter<amount) {
        *counter=UINT32_MAX; f->accounting_saturated=true;
    } else *counter+=amount;
}
static inline void reset(struct fabric *f) {
    account(f,&f->prior_lost,f->lost);
    account(f,&f->reset_discarded_frames,(uint32_t)f->count);
    account(f,&f->reset_aborted_dma,f->busy?1u:0u);
    memset(f->ram, 0, CAP); memset(f->staged, 0, CAP);
    f->power = ACTIVE; f->dst = f->len = 0;
    f->busy = f->dma_fault = false; f->irq = f->mask = f->dac = 0;
    memset(f->address, 0, sizeof(f->address)); memset(f->sensor, 0, sizeof(f->sensor));
    memset(f->frames, 0, sizeof(f->frames)); f->head = f->count = 0;
    f->drop = false; f->lost = 0;
}
static inline void init(struct fabric *f) {
    memset(f, 0, sizeof(*f)); memset(f->nor, 0xff, CAP); reset(f);
}
static inline enum result set_power(struct fabric *f, enum power p) {
    if (p != ACTIVE && p != SLEEP && p != DOWN) return RANGE;
    if (f->busy) return BUSY;
    if (p == DOWN) { reset(f); f->power = DOWN; }
    else if (f->power == DOWN && p != ACTIVE) return OFF;
    else f->power = p;
    return OK;
}
static inline enum result dac_write(struct fabric *f, unsigned code) {
    if (f->power != ACTIVE) return OFF;
    if (code > 4095) return RANGE;
    f->dac = code; return OK;
}
static inline enum result nor_erase(struct fabric *f, size_t at) {
    if (f->power != ACTIVE) return OFF;
    if (!span(at, PAGE) || at % PAGE) return RANGE;
    memset(f->nor + at, 0xff, PAGE); return OK;
}
static inline enum result nor_program(struct fabric *f, size_t at, const uint8_t *v, size_t n) {
    if (f->power != ACTIVE) return OFF;
    if (!v || !span(at, n) || at / PAGE != (at+n-1) / PAGE) return RANGE;
    for (size_t i=0; i<n; ++i) if ((f->nor[at+i] & v[i]) != v[i]) return CONFLICT;
    for (size_t i=0; i<n; ++i) f->nor[at+i] &= v[i];
    return OK;
}
static inline enum result block_write(struct fabric *f, size_t at, const uint8_t *v, bool fail) {
    if (f->power != ACTIVE) return OFF;
    if (!v || !span(at, BLOCK) || at % BLOCK) return RANGE;
    if (fail) return FAULT;
    memmove(f->block + at, v, BLOCK); return OK;
}
static inline enum result dma_submit(struct fabric *f, size_t src, size_t dst, size_t n, bool fail) {
    if (f->power != ACTIVE) return OFF;
    if (f->busy) return BUSY;
    if (!span(src,n) || !span(dst,n)) return RANGE;
    memcpy(f->staged, f->ram + src, n); f->dst=dst; f->len=n;
    f->dma_fault=fail; f->busy=true; return OK;
}
static inline enum result dma_tick(struct fabric *f) {
    if (f->power != ACTIVE) return OFF;
    if (!f->busy) return EMPTY;
    f->busy=false;
    if (f->dma_fault) { f->irq |= IRQ_ERROR; return FAULT; }
    memcpy(f->ram+f->dst, f->staged, f->len); f->irq |= IRQ_DONE; return OK;
}
static inline unsigned irq_pending(const struct fabric *f) { return f->irq & f->mask; }
static inline void irq_ack(struct fabric *f, unsigned flags) { f->irq &= ~flags; }
static inline enum result assign(struct fabric *f, size_t slot, uint8_t addr) {
    if (f->power != ACTIVE) return OFF;
    if (slot >= 2 || addr < 8 || addr > 0x77) return RANGE;
    if (f->address[1-slot] == addr) return CONFLICT;
    f->address[slot]=addr; return OK;
}
static inline enum result sensor_read(const struct fabric *f, uint8_t addr, uint16_t *value) {
    if (f->power != ACTIVE) return OFF;
    if (!value || addr == 0) return RANGE;
    for (size_t i=0;i<2;++i) if (f->address[i]==addr) { *value=f->sensor[i]; return OK; }
    return EMPTY;
}
static inline enum result frame_push(struct fabric *f, const uint8_t *data) {
    if (f->power != ACTIVE) return OFF;
    if (!data) return RANGE;
    if (f->drop || f->count == 2) { if (f->lost != UINT32_MAX) ++f->lost; else f->accounting_saturated=true; return f->drop ? FAULT : FULL; }
    memcpy(f->frames[(f->head+f->count)%2], data, BLOCK); ++f->count; return OK;
}
static inline enum result frame_pop(struct fabric *f, uint8_t *data) {
    if (f->power != ACTIVE) return OFF;
    if (!data) return RANGE;
    if (!f->count) return EMPTY;
    memcpy(data, f->frames[f->head], BLOCK); f->head=(f->head+1)%2; --f->count; return OK;
}
#endif
