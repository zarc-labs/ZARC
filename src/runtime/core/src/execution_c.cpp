/* SPDX-License-Identifier: MIT */
#include "zarc/execution_c.h"
#include "zarc/execution_wire.hpp"
#include <new>
namespace {
using namespace zarc;
int status(Result r) noexcept { return static_cast<int>(r); }
static_assert(static_cast<int>(Result::fault)==ZARC_EXEC_FAULT);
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
        return (c.capabilities&ZARC_EXEC_CAP_MESSAGE) && c.receive && c.receive(c.context,&value)==0;
    }
    bool step(std::uint64_t t) noexcept override { return c.step(c.context,t)==0; }
    bool reset() noexcept override { return (c.capabilities&ZARC_EXEC_CAP_RESET) && c.reset && c.reset(c.context)==0; }
    bool shutdown() noexcept override { return c.shutdown(c.context)==0; }
};
}
struct zarc_exec {
    std::array<Adapter,16> adapters{};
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
        !l->providers || l->providers>16 || !l->messages || l->messages>64 ||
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
        !c->step || !c->shutdown ||
        ((c->capabilities&ZARC_EXEC_CAP_MESSAGE) && !c->receive) ||
        ((c->capabilities&ZARC_EXEC_CAP_RESET) && !c->reset)) return ZARC_EXEC_INVALID;
    std::lock_guard<std::mutex> lock(e->registration);
    if (e->used==e->adapters.size()) return ZARC_EXEC_FULL;
    auto& a=e->adapters[e->used]; a.c=*c;
    auto result=e->execution.add(id,r,a,deps,count,pending);
    if (result==zarc::Result::ok) ++e->used;
    return status(result);
}
int zarc_exec_set_policy(zarc_exec *e,uint32_t required,int routes,int reserve) {
    if (!e || (routes!=0 && routes!=1) || (reserve!=0 && reserve!=1)) return ZARC_EXEC_INVALID;
    return status(e->execution.set_policy({required,routes!=0,reserve!=0}));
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
int zarc_exec_reset(zarc_exec *e) { return e?status(e->execution.reset()):ZARC_EXEC_INVALID; }
int zarc_exec_shutdown(zarc_exec *e) { return e?status(e->execution.shutdown()):ZARC_EXEC_INVALID; }
int zarc_exec_health_read(zarc_exec *e,zarc_exec_health *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    const auto h=e->execution.health();
    *out={h.time,h.epoch,h.grants,h.rejected,h.callbacks,h.max_callback_ns,h.deadline_misses,
          h.queued,h.high_water,h.providers,static_cast<int>(h.state),h.busy?1:0};
    return ZARC_EXEC_OK;
}
int zarc_exec_progress_read(zarc_exec *e,zarc_exec_progress *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    const auto h=e->execution.health();
    *out={h.active_callback_ns,h.callback_active?1:0,h.callback_overdue?1:0};
    return ZARC_EXEC_OK;
}
int zarc_exec_last_callback_read(zarc_exec *e,zarc_exec_callback_sample *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    zarc::CallbackSample sample{};
    if (!e->execution.last_callback(sample)) return ZARC_EXEC_UNAVAILABLE;
    static_assert(static_cast<int>(zarc::CallbackKind::shutdown)==ZARC_EXEC_SHUTDOWN);
    *out={sample.epoch,sample.logical_time,sample.release_ns,sample.complete_ns,sample.budget_ns,sample.sequence,
          sample.provider,sample.source,sample.queued,static_cast<int>(sample.kind),sample.callback_ok?1:0,sample.deadline_met?1:0};
    return ZARC_EXEC_OK;
}
int zarc_exec_queue_metrics_read(zarc_exec *e,zarc_exec_queue_metrics *out) {
    if (!e || !out) return ZARC_EXEC_INVALID;
    const auto q=e->execution.queue_metrics();
    *out={q.previous_epoch,q.discarded_entries,q.queued,q.high_water,q.previous_queued,q.previous_high_water};
    return ZARC_EXEC_OK;
}
}
