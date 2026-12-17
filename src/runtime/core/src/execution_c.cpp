/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/execution_c.h"
#include "zarc/execution_wire.hpp"
#include <new>
namespace {
using namespace zarc;
int status(Result r) noexcept { return static_cast<int>(r); }
static_assert(static_cast<int>(Result::ok)==ZARC_EXEC_OK);
static_assert(static_cast<int>(Result::invalid)==ZARC_EXEC_INVALID);
static_assert(static_cast<int>(Result::conflict)==ZARC_EXEC_CONFLICT);
static_assert(static_cast<int>(Result::denied)==ZARC_EXEC_DENIED);
static_assert(static_cast<int>(Result::full)==ZARC_EXEC_FULL);
static_assert(static_cast<int>(Result::unavailable)==ZARC_EXEC_UNAVAILABLE);
static_assert(static_cast<int>(Result::fault)==ZARC_EXEC_FAULT);
static_assert(static_cast<int>(CallbackKind::none)==ZARC_EXEC_CALLBACK_NONE);
static_assert(static_cast<int>(CallbackKind::configure)==ZARC_EXEC_CALLBACK_CONFIGURE);
static_assert(static_cast<int>(CallbackKind::initialize)==ZARC_EXEC_CALLBACK_INITIALIZE);
static_assert(static_cast<int>(CallbackKind::receive)==ZARC_EXEC_CALLBACK_RECEIVE);
static_assert(static_cast<int>(CallbackKind::step)==ZARC_EXEC_CALLBACK_STEP);
static_assert(static_cast<int>(CallbackKind::reset)==ZARC_EXEC_CALLBACK_RESET);
static_assert(static_cast<int>(CallbackKind::shutdown)==ZARC_EXEC_CALLBACK_SHUTDOWN);
static_assert(static_cast<int>(State::stopped)==0);
static_assert(static_cast<int>(State::ready)==1);
static_assert(static_cast<int>(State::fault)==2);
static_assert(cap_step==ZARC_EXEC_CAP_ABSOLUTE_STEP && cap_reset==ZARC_EXEC_CAP_RESET && cap_message==ZARC_EXEC_CAP_MESSAGE);
Message native(const zarc_exec_message& m) noexcept {
    return {m.time,m.sequence,m.source,m.destination,m.value,m.epoch};
}
struct Adapter final : Provider {
    zarc_exec_callbacks c{};
    std::uint32_t capabilities() const noexcept override { return c.capabilities; }
    bool configure(std::uint32_t id,std::uint64_t r) noexcept override { return c.configure(c.context,id,r)==0; }
    bool initialize() noexcept override { return c.initialize(c.context)==0; }
    bool receive(const Message& m) noexcept override {
        const zarc_exec_message value{m.time,m.sequence,m.epoch,m.source,m.destination,m.value};
        return c.receive(c.context,&value)==0;
    }
    bool step(std::uint64_t t) noexcept override { return c.step(c.context,t)==0; }
    bool reset() noexcept override { return c.reset(c.context)==0; }
    bool shutdown() noexcept override { return c.shutdown(c.context)==0; }
};
}
struct zarc_exec {
    std::array<Adapter,zarc::execution_max_providers> adapters{};
    std::size_t used{};
    std::mutex registration;
    zarc::Execution execution;
    explicit zarc_exec(const zarc_exec_limits& l) noexcept
        : execution({l.providers,l.messages,l.resources,l.require_seals!=0,l.callback_budget_ns}) {}
};
extern "C" {
size_t zarc_exec_size(void) { return sizeof(zarc_exec); }
size_t zarc_exec_alignment(void) { return alignof(zarc_exec); }
zarc_exec *zarc_exec_create(void *p,size_t n,const zarc_exec_limits *l) {
    if (!p || !l || n<sizeof(zarc_exec) || reinterpret_cast<std::uintptr_t>(p)%alignof(zarc_exec) ||
        !l->providers || l->providers>zarc::execution_max_providers ||
        !l->messages || l->messages>zarc::execution_max_messages ||
        (l->require_seals!=0 && l->require_seals!=1)) return nullptr;
    return new(p) zarc_exec(*l);
}
int zarc_exec_destroy(zarc_exec *e) {
    if (!e) return ZARC_EXEC_INVALID;
    const auto h=e->execution.health();
    if (h.busy || h.state!=zarc::State::stopped) return ZARC_EXEC_CONFLICT;
    e->~zarc_exec(); return ZARC_EXEC_OK;
}
int zarc_exec_register(zarc_exec *e,uint32_t id,uint64_t r,const zarc_exec_callbacks *c,
                       const uint32_t *deps,size_t count,size_t pending) {
    if (!e || !c || c->abi!=ZARC_EXEC_ABI || !c->configure || !c->initialize ||
        !c->step || !c->shutdown || ((c->capabilities&ZARC_EXEC_CAP_MESSAGE) && !c->receive) ||
        ((c->capabilities&ZARC_EXEC_CAP_RESET) && !c->reset)) return ZARC_EXEC_INVALID;
    std::lock_guard<std::mutex> lock(e->registration);
    if (e->used==e->adapters.size()) return ZARC_EXEC_FULL;
    auto& a=e->adapters[e->used]; a.c=*c;
    auto result=e->execution.add(id,r,a,deps,count,pending);
    if (result==zarc::Result::ok) ++e->used;
    return status(result);
}
int zarc_exec_set_policy(zarc_exec *e,uint32_t required,int explicit_routes,int reserved_queues) {
    if (!e || (explicit_routes!=0 && explicit_routes!=1) ||
        (reserved_queues!=0 && reserved_queues!=1)) return ZARC_EXEC_INVALID;
    return status(e->execution.set_policy({required,explicit_routes!=0,reserved_queues!=0}));
}
int zarc_exec_allow_route(zarc_exec *e,uint32_t s,uint32_t d,uint64_t r) {
    return e?status(e->execution.allow_route(s,d,r)):ZARC_EXEC_INVALID;
}
int zarc_exec_discover(zarc_exec *e,uint32_t id,zarc_exec_provider_info *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    zarc::ProviderInfo info{};
    const auto result=e->execution.discover(id,info);
    if (result==zarc::Result::ok) *out={info.id,info.capabilities,info.abi,info.resources,info.queue_limit,info.available?1:0};
    return status(result);
}
int zarc_exec_set_callback_budget(zarc_exec *e,uint32_t provider,uint64_t budget_ns) {
    return e?status(e->execution.set_callback_budget(provider,budget_ns)):ZARC_EXEC_INVALID;
}
int zarc_exec_start(zarc_exec *e) { return e?status(e->execution.start()):ZARC_EXEC_INVALID; }
int zarc_exec_submit(zarc_exec *e,uint32_t source,uint64_t resource,const zarc_exec_message *m) {
    return e&&m?status(e->execution.submit(source,resource,native(*m))):ZARC_EXEC_INVALID;
}
int zarc_exec_submit_wire(zarc_exec *e,uint32_t source,uint64_t resource,const uint8_t *p,size_t n) {
    return e?status(zarc::submit_wire(e->execution,source,resource,p,n)):ZARC_EXEC_INVALID;
}
int zarc_exec_encode(const zarc_exec_message *m,uint8_t *p,size_t n) {
    return m&&zarc::encode_message(native(*m),p,n)?ZARC_EXEC_OK:ZARC_EXEC_INVALID;
}
int zarc_exec_seal(zarc_exec *e,uint32_t source,uint64_t epoch,uint64_t t) {
    return e?status(e->execution.seal(source,epoch,t)):ZARC_EXEC_INVALID;
}
int zarc_exec_step(zarc_exec *e,uint64_t t) { return e?status(e->execution.advance(t)):ZARC_EXEC_INVALID; }
int zarc_exec_cancel(zarc_exec *e,uint32_t source,uint64_t epoch,uint64_t sequence) {
    return e?status(e->execution.cancel(source,epoch,sequence)):ZARC_EXEC_INVALID;
}
int zarc_exec_provider_stats_read(zarc_exec *e,uint32_t id,zarc_exec_provider_stats *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    zarc::ProviderStats s{}; const auto result=e->execution.provider_stats(id,s);
    if (result==zarc::Result::ok) *out={s.pending,s.high_water,s.accepted,s.delivered,s.cancelled,s.uncertain,s.saturated,
        s.callbacks,s.deadline_misses,s.last_begin_ns,s.last_end_ns,s.last_logical_time,s.last_epoch,
        static_cast<int>(s.last_kind),s.last_callback_ok?1:0,s.last_overdue?1:0,s.last_budget_ns,s.last_queue_depth,s.max_callback_ns};
    return status(result);
}
int zarc_exec_last_callback_read(zarc_exec *e,zarc_exec_callback_sample *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    zarc::CallbackSample s{};
    if (!e->execution.last_callback(s)) return ZARC_EXEC_UNAVAILABLE;
    *out={s.epoch,s.logical_time,s.release_ns,s.complete_ns,s.budget_ns,s.sequence,
        s.provider,s.source,s.queued,static_cast<int>(s.kind),s.callback_ok?1:0,s.deadline_met?1:0};
    return ZARC_EXEC_OK;
}
int zarc_exec_queue_metrics_read(zarc_exec *e,zarc_exec_queue_metrics *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    const auto q=e->execution.queue_metrics();
    *out={q.previous_epoch,q.discarded_entries,q.queued,q.high_water,q.previous_queued,q.previous_high_water};
    return ZARC_EXEC_OK;
}
int zarc_exec_provider_queue_read(zarc_exec *e,uint32_t source,zarc_exec_provider_queue_health *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    zarc::ProviderQueueHealth q{}; const auto result=e->execution.queue_health(source,q);
    if (result==zarc::Result::ok) *out={q.epoch,q.refused_full,q.queued,q.high_water,q.capacity};
    return status(result);
}
int zarc_exec_queue_evidence_read(zarc_exec *e,uint32_t source,zarc_exec_queue_evidence *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    zarc::QueueEvidence q{}; const auto result=e->execution.queue_evidence(source,q);
    /* The saturation disclosure crosses the C ABI too (MD-D1-05); a caller that
     * sees an unknown source keeps its previous evidence, including the bit. */
    if (result==zarc::Result::ok) *out={q.admitted,q.committed,q.cancelled,q.unresolved,q.full,q.queued,q.high_water,q.counter_precision_lost?1:0};
    return status(result);
}
int zarc_exec_reset(zarc_exec *e) { return e?status(e->execution.reset()):ZARC_EXEC_INVALID; }
int zarc_exec_shutdown(zarc_exec *e) { return e?status(e->execution.shutdown()):ZARC_EXEC_INVALID; }
int zarc_exec_health_read(zarc_exec *e,zarc_exec_health *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    const auto h=e->execution.health();
    *out={h.time,h.epoch,h.grants,h.rejected,h.callbacks,h.max_callback_ns,h.deadline_misses,
          h.queued,h.high_water,h.providers,static_cast<int>(h.state),h.busy?1:0};
    return ZARC_EXEC_OK;
}
int zarc_exec_snapshot_read(zarc_exec *e,zarc_exec_health *out,zarc_exec_progress *progress) {
    if (!e || !out || !progress) return ZARC_EXEC_INVALID;
    const auto h=e->execution.health();
    *out={h.time,h.epoch,h.grants,h.rejected,h.callbacks,h.max_callback_ns,h.deadline_misses,
          h.queued,h.high_water,h.providers,static_cast<int>(h.state),h.busy?1:0};
    *progress={h.active_callback_ns,h.callback_active?1:0,h.callback_overdue?1:0};
    return ZARC_EXEC_OK;
}
int zarc_exec_progress_read(zarc_exec *e,zarc_exec_progress *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    const auto h=e->execution.health();
    *out={h.active_callback_ns,h.callback_active?1:0,h.callback_overdue?1:0};
    return ZARC_EXEC_OK;
}
}
