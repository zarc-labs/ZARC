/* SPDX-License-Identifier: MIT */
#ifndef ZARC_DIAGNOSTIC_JOURNAL_H
#define ZARC_DIAGNOSTIC_JOURNAL_H
#include "zarc/native_records.h"

/* Append-only, fixed-slot diagnostic storage contract. Single consumer owner.
 * Backend must supply erased (0xff) slots and guarantee write/sync semantics
 * for its medium. No erasure, rollover, blocking producer, or flash layout
 * assumption. A torn or corrupt slot blocks further writes until disposition:
 * the failing call clears readiness, every later call except a fresh open then
 * returns ZARC_DIAG_INVALID, and the owner decides whether to archive or erase.
 * CRC detects accidental corruption only; this is not authenticated storage.
 * Opening verifies contiguous individually valid slots, not the global
 * identity/order of records from different producers. The owner must
 * reconcile those identities and archive or retire full media explicitly.
 */
 *
 * Capacity: at most ZARC_DIAG_MAX_SLOTS slots are available, after which
 * append stops with ZARC_DIAG_FULL. There is no automatic rollover or archival,
 * so retention is a product-level procedure: the owner archives the surviving
 * records, erases the medium and re-opens before appending again. Reaching the
 * limit is a qualified stop, not silent data loss or overwrite. */
#define ZARC_DIAG_SLOT_SIZE 40u
#define ZARC_DIAG_MAX_SLOTS 1024u
enum zarc_journal_status { ZARC_DIAG_OK, ZARC_DIAG_EMPTY, ZARC_DIAG_FULL,
    ZARC_DIAG_INVALID, ZARC_DIAG_IO, ZARC_DIAG_CORRUPT };
struct zarc_diag_backend {
    void *context;
    bool (*read)(void *, uint32_t, uint8_t *);
    bool (*write)(void *, uint32_t, const uint8_t *);
    bool (*sync)(void *);
    uint32_t slots;
};
struct zarc_diag_journal {
    struct zarc_diag_backend backend;
    uint32_t next;
    bool ready;
};
static inline void zarc_journal_put32(uint8_t *p, uint32_t value)
{
    for (unsigned i=0;i<4;i++) p[i]=(uint8_t)(value>>(8u*i));
}
static inline uint32_t zarc_journal_get32(const uint8_t *p)
{
    uint32_t value=0;
    for (unsigned i=0;i<4;i++) value|=(uint32_t)p[i]<<(8u*i);
    return value;
}
static inline uint32_t zarc_diag_crc(const uint8_t *p, size_t size)
{
    uint32_t crc=UINT32_MAX;
    for (size_t i=0;i<size;i++) {
        crc^=p[i];
        for (unsigned j=0;j<8;j++)
            crc=(crc>>1)^((crc&1u)?UINT32_C(0xedb88320):0u);
    }
    return ~crc;
}
static inline bool zarc_diag_valid_record(const struct zarc_record *r)
{
    return r && r->epoch && r->service && r->sequence &&
        (r->kind==ZARC_RECORD_FAULT || r->kind==ZARC_RECORD_LOG);
}
static inline bool zarc_diag_encode(const struct zarc_record *r, uint8_t *p)
{
    if (!p || !zarc_diag_valid_record(r)) return false;
    memset(p,0,ZARC_DIAG_SLOT_SIZE);
    p[0]='Z'; p[1]='D'; p[2]=1; p[3]=(uint8_t)r->kind;
    zarc_journal_put32(p+4,r->epoch); zarc_journal_put32(p+8,r->tick);
    zarc_journal_put32(p+12,r->service); zarc_journal_put32(p+16,r->code);
    zarc_journal_put32(p+20,r->value);
    zarc_journal_put32(p+24,(uint32_t)r->sequence);
    zarc_journal_put32(p+28,(uint32_t)(r->sequence>>32));
    zarc_journal_put32(p+36,zarc_diag_crc(p,36));
    return true;
}
static inline enum zarc_journal_status zarc_diag_decode(const uint8_t *p, struct zarc_record *r)
{
    if (!p || !r) return ZARC_DIAG_INVALID;
    bool empty=true;
    for (size_t i=0;i<ZARC_DIAG_SLOT_SIZE;i++) if (p[i]!=0xffu) empty=false;
    if (empty) return ZARC_DIAG_EMPTY;
    if (p[0]!='Z'||p[1]!='D'||p[2]!=1||
        (p[3]!=ZARC_RECORD_FAULT && p[3]!=ZARC_RECORD_LOG)||
        zarc_journal_get32(p+32)!=0||zarc_journal_get32(p+36)!=zarc_diag_crc(p,36))
        return ZARC_DIAG_CORRUPT;
    struct zarc_record candidate={
        .epoch=zarc_journal_get32(p+4),.tick=zarc_journal_get32(p+8),
        .service=zarc_journal_get32(p+12),.code=zarc_journal_get32(p+16),
        .value=zarc_journal_get32(p+20),.kind=(enum zarc_record_class)p[3],
        .sequence=((uint64_t)zarc_journal_get32(p+28)<<32)|zarc_journal_get32(p+24)
    };
    if (!zarc_diag_valid_record(&candidate)) return ZARC_DIAG_CORRUPT;
    *r=candidate;
    return ZARC_DIAG_OK;
}
/* Open validates every slot and refuses an interrupted layout: a valid record
 * after an erased slot means the append point is ambiguous, so the journal is
 * reported as corrupt instead of being silently repaired. It establishes slot
 * integrity and contiguity only. Reconstructing historical identity and
 * ordering across boot boundaries, services or per-class record sequences stays
 * the caller's responsibility, using the boot records of zarc_diag_begin_epoch. */
static inline enum zarc_journal_status zarc_diag_open(struct zarc_diag_journal *j,
    const struct zarc_diag_backend *backend)
{
    if (!j) return ZARC_DIAG_INVALID;
    j->ready=false;
    if (!backend || !backend->read || !backend->write || !backend->sync ||
        !backend->slots || backend->slots>ZARC_DIAG_MAX_SLOTS) return ZARC_DIAG_INVALID;
    j->backend=*backend; j->next=backend->slots;
    bool found_empty=false;
    for (uint32_t i=0;i<backend->slots;i++) {
        uint8_t data[ZARC_DIAG_SLOT_SIZE]; struct zarc_record record;
        if (!backend->read(backend->context,i,data)) return ZARC_DIAG_IO;
        enum zarc_journal_status status=zarc_diag_decode(data,&record);
        if (status==ZARC_DIAG_EMPTY) {
            if (!found_empty) { j->next=i; found_empty=true; }
        } else if (status!=ZARC_DIAG_OK || found_empty) return ZARC_DIAG_CORRUPT;
    }
    j->ready=true;
    return ZARC_DIAG_OK;
}
/* Returns ZARC_DIAG_FULL when every slot is consumed: the record is not written
 * and the journal remains ready, so retained records can still be read and
 * archived before the product erases the medium. */
static inline enum zarc_journal_status zarc_diag_append(struct zarc_diag_journal *j,
    const struct zarc_record *record)
{
    uint8_t data[ZARC_DIAG_SLOT_SIZE], observed[ZARC_DIAG_SLOT_SIZE];
    if (!j || !j->ready || !zarc_diag_encode(record,data)) return ZARC_DIAG_INVALID;
    if (j->next==j->backend.slots) return ZARC_DIAG_FULL;
    struct zarc_diag_backend *b=&j->backend;
    if (!b->read(b->context,j->next,observed)) { j->ready=false; return ZARC_DIAG_IO; }
    struct zarc_record old;
    if (zarc_diag_decode(observed,&old)!=ZARC_DIAG_EMPTY) {
        j->ready=false; return ZARC_DIAG_CORRUPT;
    }
    if (!b->write(b->context,j->next,data)||!b->sync(b->context)||
        !b->read(b->context,j->next,observed)) {
        j->ready=false; return ZARC_DIAG_IO;
    }
    if (memcmp(data,observed,sizeof data)) { j->ready=false; return ZARC_DIAG_CORRUPT; }
    ++j->next;
    return ZARC_DIAG_OK;
}
/* A record that fails integrity checks while being read is a storage fault, not
 * a local read miss: readiness is cleared so further appends are refused until
 * the journal is re-opened. */
static inline enum zarc_journal_status zarc_diag_read(struct zarc_diag_journal *j,
    uint32_t index, struct zarc_record *record)
{
    uint8_t data[ZARC_DIAG_SLOT_SIZE];
    if (!j || !j->ready || !record || index>=j->backend.slots) return ZARC_DIAG_INVALID;
    if (index>=j->next) return ZARC_DIAG_EMPTY;
    if (!j->backend.read(j->backend.context,index,data)) { j->ready=false; return ZARC_DIAG_IO; }
    enum zarc_journal_status status=zarc_diag_decode(data,record);
    if (status!=ZARC_DIAG_OK) j->ready=false;
    return status==ZARC_DIAG_EMPTY?ZARC_DIAG_CORRUPT:status;
}

/* Reserved journal-local identity; not a runtime service or a wire event.
 * Persist a boot boundary before accepting traffic, including empty boots.
 * This is local media continuity, not an authenticated anti-rollback epoch. */
#define ZARC_DIAG_BOOT_SERVICE UINT32_MAX
#define ZARC_DIAG_BOOT_CODE UINT32_C(0x424f4f54)
static inline enum zarc_journal_status zarc_diag_begin_epoch(
    struct zarc_diag_journal *j,uint32_t *epoch,uint64_t *sequence)
{
    if (!j || !j->ready || !epoch || !sequence) return ZARC_DIAG_INVALID;
    uint32_t previous_epoch=0;
    uint64_t previous_sequence=0;
    if (j->next) {
        struct zarc_record last;
        enum zarc_journal_status status=zarc_diag_read(j,j->next-1,&last);
        if (status!=ZARC_DIAG_OK) return status;
        previous_epoch=last.epoch;
        previous_sequence=last.sequence;
    }
    if (previous_epoch==UINT32_MAX || previous_sequence==UINT64_MAX)
        return ZARC_DIAG_FULL;
    const struct zarc_record boot={.epoch=previous_epoch+1u,.tick=0,
        .service=ZARC_DIAG_BOOT_SERVICE,.code=ZARC_DIAG_BOOT_CODE,.value=0,
        .sequence=previous_sequence+1u,.kind=ZARC_RECORD_LOG};
    enum zarc_journal_status status=zarc_diag_append(j,&boot);
    if (status==ZARC_DIAG_OK) {
        *epoch=boot.epoch;
        *sequence=boot.sequence;
    }
    return status;
}
#endif
