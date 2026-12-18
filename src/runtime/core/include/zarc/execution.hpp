/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_EXECUTION_HPP
#define ZARC_EXECUTION_HPP
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <mutex>
#include <tuple>

namespace zarc {
// Host-native candidate: delivered public API of the ZarcNative package
// (package-scope.md); "candidate" scopes the non-sandboxed host guarantee
// below, not the shipping status (MD-D1-F12). Providers are trusted
// in-process adapters, not a sandbox.
// Mutating operations are excluded during callbacks; the state mutex is released.
// Callbacks must be bounded and noexcept. No forced interruption is provided.
enum class Result { ok, invalid, conflict, denied, full, unavailable, fault };
enum class State { stopped, ready, fault };
struct Message {
    std::uint64_t time{}, sequence{};
    std::uint32_t source{}, destination{}, value{};
    std::uint64_t epoch{1};
};
inline constexpr std::uint32_t cap_step=1, cap_reset=2, cap_message=4, cap_all=7;
struct Provider {
    virtual ~Provider() = default;
    virtual std::uint32_t capabilities() const noexcept = 0;
    virtual bool configure(std::uint32_t id, std::uint64_t resources) noexcept = 0;
    virtual bool initialize() noexcept = 0;
    virtual bool receive(const Message&) noexcept = 0;
    // Grant is absolute logical time; true acknowledges completion at that grant.
    virtual bool step(std::uint64_t grant) noexcept = 0;
    virtual bool reset() noexcept = 0;
    virtual bool shutdown() noexcept = 0;
};
struct Limits {
    std::size_t providers, messages; std::uint64_t resources;
    bool require_seals{false};
    std::uint64_t callback_budget_ns{0}; // shared default for all callback kinds; zero disables elapsed-time refusal
};
struct Policy {
    std::uint32_t required{cap_all};
    bool explicit_routes{}, reserved_queues{};
};
inline constexpr std::size_t execution_max_providers=16, execution_max_messages=64;
struct ProviderInfo {
    std::uint32_t id{}, capabilities{}, abi{1};
    std::uint64_t resources{};
    std::size_t queue_limit{};
    bool available{};
    std::uint64_t callback_budget_ns{};
    std::array<std::uint32_t,execution_max_providers> dependencies{};
    std::size_t dependency_count{};
};
struct Health {
    State state{State::stopped};
    std::uint64_t time{}, grants{}, rejected{};
    std::size_t queued{}, high_water{}, providers{};
    std::uint64_t epoch{1}, callbacks{}, max_callback_ns{}, deadline_misses{};
    bool busy{}, callback_active{}, callback_overdue{};
    std::uint64_t active_callback_ns{};
    bool counter_precision_lost{}; // sticky lifetime saturation disclosure
};
// Source queue accounting is cumulative across epochs. The last callback is
// measured in host monotonic nanoseconds relative to this object's creation;
// logical_time is the separate logical grant, never a wall-clock timestamp.
enum class CallbackKind { none, configure, initialize, receive, step, reset, shutdown };
struct ProviderStats {
    std::size_t pending{}, high_water{};
    std::uint64_t accepted{}, delivered{}, cancelled{}, uncertain{}, saturated{};
    std::uint64_t callbacks{}, deadline_misses{}, last_begin_ns{}, last_end_ns{}, last_logical_time{}, last_epoch{};
    CallbackKind last_kind{CallbackKind::none};
    bool last_callback_ok{}, last_overdue{};
    std::uint64_t last_budget_ns{};
    std::size_t last_queue_depth{};
    std::uint64_t max_callback_ns{};
};
// Latest completed callback, including the receive message identity. Non-receive
// callbacks have zero source and sequence; zero budget is not assessed.
struct CallbackSample {
    std::uint64_t epoch{}, logical_time{}, release_ns{}, complete_ns{}, budget_ns{}, sequence{};
    std::uint32_t provider{}, source{};
    std::size_t queued{};
    CallbackKind kind{CallbackKind::none};
    bool callback_ok{}, deadline_met{};
};
// Previous completed epoch, plus lifetime lifecycle-discard count. Explicit
// per-message cancellations are counted separately in lifetime QueueEvidence.
struct QueueMetrics {
    std::uint64_t previous_epoch{}, discarded_entries{};
    std::size_t queued{}, high_water{}, previous_queued{}, previous_high_water{};
};
// Lifetime grant-level disposition, separate from individual handler results.
// A partially failed grant cannot certify earlier handler acknowledgments as
// committed. Work never dispatched is cancelled only on explicit removal.
struct QueueEvidence {
    std::uint64_t admitted{}, committed{}, cancelled{}, unresolved{}, full{};
    std::size_t queued{}, high_water{};
    bool counter_precision_lost{}; // conservative lifetime or aggregate overflow
};
// Per-epoch queue evidence, distinct from lifetime provider statistics.
struct ProviderQueueHealth {
    std::uint64_t epoch{}, refused_full{};
    std::size_t queued{}, high_water{}, capacity{};
};
class Execution final {
    static constexpr std::size_t max_providers=execution_max_providers, max_messages=execution_max_messages;
    struct Slot {
        std::uint32_t id{}; std::uint64_t resources{}, sequence{}; Provider* p{};
        std::uint64_t sealed{};
        std::array<std::uint32_t,max_providers> dependencies{};
        std::size_t dependency_count{}, max_pending{};
        bool attempted{};
        std::uint32_t capabilities{};
        ProviderStats stats{};
        std::uint64_t epoch_refused_full{};
        std::size_t epoch_queue_high_water{};
        std::uint64_t committed{}, unresolved_grant{}, callback_budget_ns{};
    };
    struct Route { std::uint32_t source{}, destination{}; std::uint64_t resource{}; };
    Limits limits_;
    Policy policy_{};
    std::array<Route,64> routes_{};
    std::size_t route_count_{};
    mutable std::mutex mutex_;
    std::array<Slot, max_providers> slots_{};
    std::array<Message, max_messages> queue_{};
    Health health_{};
    std::size_t lifetime_high_water_{};
    CallbackSample last_callback_{};
    QueueMetrics queue_metrics_{};
    std::size_t epoch_discarded_{};
    std::uint64_t active_budget_ns_{};
    // Construction-time clock origin, used to report callback begin/end against
    // the epoch the Execution object started (see last_callback statistics).
    //
    // The only Execution constructor is noexcept, so a steady_clock::now() that
    // throws inside this default member initializer would reach std::terminate
    // with no diagnostic -- there is no error channel to fail through. The
    // standard does not close that door: the clock requirements only require
    // `static time_point now() noexcept` from C++20 onward (LWG 2992), and this
    // header is consumed as C++17. Rather than assume the property the toolchain
    // happens to provide, it is asserted at compile time: a steady clock that can
    // throw fails to build here instead of terminating a running ECU during
    // construction. The other now() reads in this class (invoke, health) sit in
    // functions that are not noexcept, where a throw propagates to the caller as
    // an ordinary diagnostic rather than a terminate edge.
    static_assert(noexcept(std::chrono::steady_clock::now()),
                  "zarc::Execution is constructed in a noexcept context; the steady"
                  " clock read must not be able to throw (MD-D1-07)");
    const std::chrono::steady_clock::time_point created_=std::chrono::steady_clock::now();
    std::chrono::steady_clock::time_point callback_started_{};
    std::array<std::size_t,max_providers> order_{};
    std::size_t order_count_{};
    bool valid() const noexcept {
        return limits_.providers && limits_.providers <= max_providers &&
               limits_.messages && limits_.messages <= max_messages;
    }
    Slot* find(std::uint32_t id) noexcept {
        for (std::size_t i=0; i<health_.providers; ++i)
            if (slots_[i].id == id) return &slots_[i];
        return nullptr;
    }
    bool resolve_order() noexcept {
        order_count_=0;
        std::array<bool,max_providers> resolved{};
        while (order_count_<health_.providers) {
            bool progress=false;
            for (std::size_t i=0;i<health_.providers;++i) {
                if (resolved[i]) continue;
                const auto& s=slots_[i];
                bool ready=true;
                for (std::size_t j=0;j<s.dependency_count;++j) {
                    const auto* dep=find(s.dependencies[j]);
                    if (!dep || !resolved[static_cast<std::size_t>(dep-slots_.data())]) {
                        ready=false; break;
                    }
                }
                if (ready) { resolved[i]=true; order_[order_count_++]=i; progress=true; break; }
            }
            if (!progress) { order_count_=0; return false; }
        }
        return true;
    }
    Result reject(Result r) noexcept {
        count(health_.rejected);
        return r;
    }
    Result fail() noexcept { health_.state = State::fault; return Result::fault; }
    struct Operation {
        bool& busy;
        explicit Operation(bool& flag) : busy(flag) { busy=true; }
        ~Operation() { busy=false; }
    };
    void count(std::uint64_t& n) noexcept {
        if (n==UINT64_MAX) health_.counter_precision_lost=true;
        else ++n;
    }
    bool capabilities_current() const noexcept {
        for (std::size_t i=0;i<health_.providers;++i)
            if (slots_[i].p->capabilities()!=slots_[i].capabilities) return false;
        return true;
    }
    template<class F> bool invoke(std::unique_lock<std::mutex>& lock, Slot& slot, CallbackKind kind,
                                  std::uint64_t logical_time, F callback, bool* completed=nullptr,
                                  std::uint32_t source=0, std::uint64_t sequence=0) {
        active_budget_ns_=slot.callback_budget_ns;
        callback_started_=std::chrono::steady_clock::now();
        health_.callback_active=true;
        const auto start=callback_started_;
        const auto queue_depth=health_.queued;
        lock.unlock();
        const bool ok=callback();
        const auto end=std::chrono::steady_clock::now();
        const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        lock.lock();
        health_.callback_active=false;
        const auto ns=static_cast<std::uint64_t>(elapsed);
        count(health_.callbacks);
        if (ns > health_.max_callback_ns) health_.max_callback_ns=ns;
        const bool overdue=active_budget_ns_ && ns>active_budget_ns_;
        auto& stats=slot.stats;
        count(stats.callbacks);
        if (ns>stats.max_callback_ns) stats.max_callback_ns=ns;
        stats.last_begin_ns=static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(start-created_).count());
        stats.last_end_ns=static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(end-created_).count());
        stats.last_logical_time=logical_time; stats.last_epoch=health_.epoch; stats.last_kind=kind;
        stats.last_callback_ok=ok; stats.last_overdue=overdue;
        stats.last_budget_ns=active_budget_ns_; stats.last_queue_depth=queue_depth;
        last_callback_={health_.epoch,logical_time,stats.last_begin_ns,stats.last_end_ns,
            active_budget_ns_,sequence,slot.id,source,queue_depth,kind,ok,
            active_budget_ns_!=0 && !overdue};
        if (overdue) { count(health_.deadline_misses); count(stats.deadline_misses); }
        if (completed) *completed=ok;
        return ok && !overdue;
    }
    bool cleanup(std::unique_lock<std::mutex>& lock) {
        bool ok=true;
        for (std::size_t i=health_.providers;i>0;--i) {
            const auto index=order_count_==health_.providers?order_[i-1]:i-1;
            auto& s=slots_[index];
            if (!s.attempted) continue;
            bool blocked=false;
            for (std::size_t j=0;j<health_.providers;++j) {
                const auto& dep=slots_[j];
                if (!dep.attempted) continue;
                for (std::size_t k=0;k<dep.dependency_count;++k)
                    if (dep.dependencies[k]==s.id) blocked=true;
            }
            if (blocked) { ok=false; continue; }
            bool completed=false;
            if (!invoke(lock,s,CallbackKind::shutdown,health_.time,[&]{return s.p->shutdown();},&completed)) ok=false;
            if (completed) s.attempted=false;
        }
        return ok;
    }
    void remove_message(std::size_t index) noexcept {
        auto* source=find(queue_[index].source);
        --source->stats.pending;
        for (std::size_t i=index+1;i<health_.queued;++i) queue_[i-1]=queue_[i];
        --health_.queued;
    }
    void cancel_pending() noexcept {
        while (health_.queued) {
            ++epoch_discarded_;
            count(queue_metrics_.discarded_entries);
            count(find(queue_[0].source)->stats.cancelled);
            remove_message(0);
        }
    }
    static bool before(const Message& a, const Message& b) noexcept {
        return std::tie(a.time,a.source,a.sequence) < std::tie(b.time,b.source,b.sequence);
    }
public:
    explicit Execution(Limits limits) noexcept : limits_(limits) {}
    Result set_policy(Policy policy) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.busy || health_.state!=State::stopped || health_.providers)
            return reject(Result::conflict);
        if (!(policy.required&cap_step) || (policy.required&~cap_all)) return reject(Result::invalid);
        policy_=policy; return Result::ok;
    }
    Result allow_route(std::uint32_t source,std::uint32_t destination,std::uint64_t resource) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.busy || health_.state!=State::stopped) return reject(Result::conflict);
        const auto* s=find(source); const auto* d=find(destination);
        if (!s || !d || !resource || (resource&~s->resources)) return reject(Result::denied);
        if (!(s->capabilities&cap_message) || !(d->capabilities&cap_message)) return reject(Result::unavailable);
        for (std::size_t i=0;i<route_count_;++i)
            if (routes_[i].source==source && routes_[i].destination==destination && routes_[i].resource==resource)
                return reject(Result::conflict);
        if (route_count_==routes_.size()) return reject(Result::full);
        routes_[route_count_++]={source,destination,resource}; return Result::ok;
    }
    Result discover(std::uint32_t id,ProviderInfo& info) {
        std::lock_guard<std::mutex> lock(mutex_);
        const auto* s=find(id);
        if (!s) return reject(Result::unavailable);
        info={s->id,s->capabilities,1,s->resources,s->max_pending,
              health_.state==State::ready && !health_.busy,s->callback_budget_ns,s->dependencies,s->dependency_count}; return Result::ok;
    }
    Result queue_health(std::uint32_t id,ProviderQueueHealth& out) {
        std::lock_guard<std::mutex> lock(mutex_);
        const auto* s=find(id);
        if (!s) return reject(Result::unavailable);
        out={health_.epoch,s->epoch_refused_full,s->stats.pending,s->epoch_queue_high_water,s->max_pending};
        return Result::ok;
    }
    Result provider_stats(std::uint32_t id,ProviderStats& out) {
        std::lock_guard<std::mutex> lock(mutex_);
        const auto* s=find(id);
        if (!s) return reject(Result::unavailable);
        out=s->stats; return Result::ok;
    }
    // Latest completed callback only. Archive it externally before later calls.
    bool last_callback(CallbackSample& out) const {
        std::lock_guard<std::mutex> lock(mutex_);
        if (last_callback_.kind==CallbackKind::none) return false;
        out=last_callback_; return true;
    }
    // Only the preceding epoch is retained; archive before the next rollover.
    QueueMetrics queue_metrics() const {
        std::lock_guard<std::mutex> lock(mutex_);
        auto snapshot=queue_metrics_;
        snapshot.queued=health_.queued; snapshot.high_water=health_.high_water;
        return snapshot;
    }
    // Source 0 aggregates all registered sources. Do not expose a partially
    // classified grant while an owner callback has temporarily released the lock.
    Result queue_evidence(std::uint32_t source,QueueEvidence& out) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.busy) return Result::conflict;
        QueueEvidence value{};
        value.counter_precision_lost=health_.counter_precision_lost;
        const auto add=[&](std::uint64_t& a,std::uint64_t b) {
            if (b>UINT64_MAX-a) { a=UINT64_MAX; value.counter_precision_lost=true; }
            else a+=b;
        };
        for (std::size_t i=0;i<health_.providers;++i) {
            const auto& slot=slots_[i];
            if (source && slot.id!=source) continue;
            const auto& stats=slot.stats;
            add(value.admitted,stats.accepted);
            add(value.committed,slot.committed);
            add(value.cancelled,stats.cancelled);
            add(value.unresolved,slot.unresolved_grant);
            add(value.full,stats.saturated);
            value.queued+=stats.pending;
            if (source) { value.high_water=stats.high_water; out=value; return Result::ok; }
        }
        if (source) return Result::unavailable;
        value.high_water=lifetime_high_water_;
        out=value; return Result::ok;
    }
    // Adapter lifetimes must exceed the execution object and its explicit shutdown.
    Result add(std::uint32_t id, std::uint64_t resources, Provider& p,
               const std::uint32_t* dependencies=nullptr, std::size_t dependency_count=0,
               std::size_t max_pending=0) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!valid() || !id || (resources & ~limits_.resources) ||
            dependency_count >= max_providers || (dependency_count && !dependencies) ||
            max_pending > limits_.messages) return reject(Result::invalid);
        for (std::size_t i=0;i<dependency_count;++i) {
            if (!dependencies[i] || dependencies[i]==id) return reject(Result::invalid);
            for (std::size_t j=0;j<i;++j)
                if (dependencies[i]==dependencies[j]) return reject(Result::invalid);
        }
        if (health_.busy || health_.state != State::stopped) return reject(Result::conflict);
        if (health_.providers == limits_.providers) return reject(Result::full);
        // Metadata query is a local, immutable declaration; no remote I/O allowed.
        const auto caps=p.capabilities();
        if ((caps&policy_.required)!=policy_.required || (caps&~cap_all)) return reject(Result::unavailable);
        if (policy_.reserved_queues) {
            if (!max_pending) return reject(Result::invalid);
            std::size_t sum=max_pending;
            for (std::size_t j=0;j<health_.providers;++j) sum+=slots_[j].max_pending;
            if (sum>limits_.messages) return reject(Result::full);
        }
        for (std::size_t i=0; i<health_.providers; ++i)
            if (slots_[i].id == id || slots_[i].p == &p || (slots_[i].resources & resources))
                return reject(Result::conflict);
        std::size_t i=health_.providers++;
        while (i && slots_[i-1].id > id) { slots_[i]=slots_[i-1]; --i; }
        slots_[i]=Slot{};
        auto& slot=slots_[i]; slot.id=id; slot.resources=resources; slot.p=&p; slot.capabilities=caps;
        slot.callback_budget_ns=limits_.callback_budget_ns;
        slot.dependency_count=dependency_count;
        slot.max_pending=max_pending ? max_pending : limits_.messages;
        for (std::size_t j=0;j<dependency_count;++j) slot.dependencies[j]=dependencies[j];
        order_count_=0;
        return Result::ok;
    }
    // Caller selects a fixture/provider-specific positive elapsed-time budget.
    // The global default still applies to providers without an override.
    Result set_callback_budget(std::uint32_t id,std::uint64_t budget_ns) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.busy || health_.state!=State::stopped) return reject(Result::conflict);
        auto* slot=find(id);
        if (!slot || !budget_ns) return reject(Result::invalid);
        slot->callback_budget_ns=budget_ns; return Result::ok;
    }
    bool available(std::uint32_t id) {
        std::lock_guard<std::mutex> lock(mutex_);
        return health_.state == State::ready && !health_.busy && find(id);
    }
    bool authorized(std::uint32_t id, std::uint64_t resources) {
        std::lock_guard<std::mutex> lock(mutex_);
        const auto* s=find(id);
        return health_.state == State::ready && !health_.busy && s && resources && !(resources & ~s->resources);
    }
    Result start() {
        std::unique_lock<std::mutex> lock(mutex_);
        if (health_.busy) return reject(Result::conflict);
        if (!valid() || !health_.providers || health_.state != State::stopped)
            return reject(Result::invalid);
        if (!resolve_order()) return reject(Result::conflict);
        if (health_.epoch==UINT64_MAX || !capabilities_current()) return reject(Result::unavailable);
        Operation operation(health_.busy);
        for (std::size_t i=0; i<order_count_; ++i) {
            auto& s=slots_[order_[i]];
            s.attempted=true;
            if (!invoke(lock,s,CallbackKind::configure,0,[&]{return s.p->configure(s.id,s.resources);}) ||
                !invoke(lock,s,CallbackKind::initialize,0,[&]{return s.p->initialize();})) {
                cleanup(lock);
                return fail();
            }
        }
        health_.state=State::ready; return Result::ok;
    }
    // Source is supplied by the trusted host binding, never by wire data alone.
    // Each source must submit consecutive sequence numbers; no allocation after construction.
    Result submit(std::uint32_t source, std::uint64_t resource, const Message& m) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.state != State::ready) return reject(Result::unavailable);
        if (health_.busy) return reject(Result::conflict);
        auto* s=find(source);
        if (!s || source != m.source || !resource || (resource & ~s->resources))
            return reject(Result::denied);
        const auto* d=find(m.destination);
        if (!d) return reject(Result::invalid);
        if (!(s->capabilities&cap_message) || !(d->capabilities&cap_message)) return reject(Result::unavailable);
        if (policy_.explicit_routes) {
            bool allowed=false;
            for (std::size_t i=0;i<route_count_;++i)
                if (routes_[i].source==source && routes_[i].destination==m.destination && routes_[i].resource==resource)
                    allowed=true;
            if (!allowed) return reject(Result::denied);
        }
        if (m.epoch != health_.epoch || m.time <= health_.time ||
            m.time <= s->sealed || s->sequence == UINT64_MAX ||
            m.sequence != s->sequence+1) return reject(Result::invalid);
        if (health_.queued == limits_.messages || s->stats.pending>=s->max_pending) {
            count(s->stats.saturated); count(s->epoch_refused_full); return reject(Result::full);
        }
        std::size_t i=health_.queued++;
        while (i && before(m,queue_[i-1])) { queue_[i]=queue_[i-1]; --i; }
        queue_[i]=m; s->sequence=m.sequence;
        count(s->stats.accepted); ++s->stats.pending;
        if (s->stats.pending>s->stats.high_water) s->stats.high_water=s->stats.pending;
        if (s->stats.pending>s->epoch_queue_high_water) s->epoch_queue_high_water=s->stats.pending;
        if (health_.queued > health_.high_water) health_.high_water=health_.queued;
        if (health_.queued > lifetime_high_water_) lifetime_high_water_=health_.queued;
        return Result::ok;
    }
    // Cancel only undispatched work before a source seals the timestamp. A
    // cancelled sequence cannot be reused, and no handler result is fabricated.
    Result cancel(std::uint32_t source,std::uint64_t epoch,std::uint64_t sequence) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.state!=State::ready) return reject(Result::unavailable);
        if (health_.busy) return reject(Result::conflict);
        auto* s=find(source);
        if (!s) return reject(Result::denied);
        if (epoch!=health_.epoch || !sequence) return reject(Result::invalid);
        for (std::size_t i=0;i<health_.queued;++i)
            if (queue_[i].source==source && queue_[i].sequence==sequence) {
                if (queue_[i].time<=s->sealed) return reject(Result::conflict);
                count(s->stats.cancelled); remove_message(i); return Result::ok;
            }
        return reject(Result::unavailable);
    }
    // The trusted host binding seals each source through an inclusive logical time.
    Result seal(std::uint32_t source, std::uint64_t epoch, std::uint64_t through) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.state != State::ready) return reject(Result::unavailable);
        if (health_.busy) return reject(Result::conflict);
        auto* s=find(source);
        if (!s) return reject(Result::denied);
        if (epoch != health_.epoch || through < health_.time || through < s->sealed)
            return reject(Result::invalid);
        s->sealed=through; return Result::ok;
    }
    // Host closes input for a grant before calling advance. All providers acknowledge
    // each event timestamp then the requested target. Partial failure latches fault;
    // no rollback or successful grant is reported for that failed boundary.
    Result advance(std::uint64_t target) {
        std::unique_lock<std::mutex> lock(mutex_);
        if (health_.busy) return reject(Result::conflict);
        if (health_.state != State::ready) return reject(Result::unavailable);
        if (target <= health_.time) return reject(Result::invalid);
        if (!capabilities_current()) return fail();
        if (limits_.require_seals)
            for (std::size_t i=0; i<health_.providers; ++i)
                if (slots_[i].sealed < target) return reject(Result::unavailable);
        Operation operation(health_.busy);
        while (health_.time < target) {
            const auto t=health_.queued && queue_[0].time < target ? queue_[0].time : target;
            if (health_.grants == UINT64_MAX) return fail();
            for (std::size_t i=0; i<order_count_; ++i) {
                auto& slot=slots_[order_[i]];
                if (!invoke(lock,slot,CallbackKind::step,t,[&]{return slot.p->step(t);})) return fail();
            }
            std::array<std::size_t,max_providers> attempted{};
            bool grant_ok=true;
            while (health_.queued && queue_[0].time==t) {
                const auto m=queue_[0];
                auto& destination=*find(m.destination);
                auto& source=*find(m.source);
                const bool ok=invoke(lock,destination,CallbackKind::receive,t,[&]{return destination.p->receive(m);},nullptr,m.source,m.sequence);
                // A failed/late handler may have performed an effect: do not
                // retain the attempted request as safe-to-replay pending work.
                if (ok) count(source.stats.delivered); else count(source.stats.uncertain);
                ++attempted[static_cast<std::size_t>(&source-slots_.data())];
                remove_message(0);
                if (!ok) { grant_ok=false; break; }
            }
            for (std::size_t i=0;i<health_.providers;++i)
                for (std::size_t n=0;n<attempted[i];++n)
                    count(grant_ok?slots_[i].committed:slots_[i].unresolved_grant);
            if (!grant_ok) return fail();
            health_.time=t; ++health_.grants;
        }
        return Result::ok;
    }
    // Stop attempted adapters in reverse dependency order; failed cleanup is retryable.
    // A provider must tolerate shutdown after unsuccessful configuration.
    // Already-stopped shutdown preserves the current epoch and evidence.
    Result shutdown() {
        std::unique_lock<std::mutex> lock(mutex_);
        if (health_.busy) return reject(Result::conflict);
        if (health_.state==State::stopped) return Result::ok;
        Operation operation(health_.busy);
        cancel_pending();
        const bool ok=cleanup(lock);
        if (!ok) return fail();
        // Cleanup success is independent of identity exhaustion. At the final
        // epoch stop is terminal; start/reset cannot reuse or wrap the epoch.
        health_.state=State::stopped; clear_epoch(); return Result::ok;
    }
    Result reset() {
        std::unique_lock<std::mutex> lock(mutex_);
        if (health_.busy) return reject(Result::conflict);
        if (health_.state != State::ready) return reject(Result::unavailable);
        for (std::size_t i=0;i<health_.providers;++i)
            if (!(slots_[i].capabilities&cap_reset)) return reject(Result::unavailable);
        if (health_.epoch == UINT64_MAX || !capabilities_current()) return fail();
        Operation operation(health_.busy);
        cancel_pending();
        for (std::size_t i=0; i<order_count_; ++i) {
            auto& slot=slots_[order_[i]];
            if (!invoke(lock,slot,CallbackKind::reset,health_.time,[&]{return slot.p->reset();})) return fail();
        }
        if (!capabilities_current()) return fail();
        clear_epoch(); return Result::ok;
    }
    Health health() const {
        std::lock_guard<std::mutex> lock(mutex_);
        auto snapshot=health_;
        if (snapshot.callback_active) {
            const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(
                std::chrono::steady_clock::now()-callback_started_).count();
            snapshot.active_callback_ns=static_cast<std::uint64_t>(elapsed);
            snapshot.callback_overdue=active_budget_ns_ &&
                snapshot.active_callback_ns>active_budget_ns_;
        }
        return snapshot;
    }
private:
    void clear_epoch() noexcept {
        queue_metrics_.previous_epoch=health_.epoch;
        queue_metrics_.previous_queued=epoch_discarded_;
        queue_metrics_.previous_high_water=health_.high_water;
        epoch_discarded_=0;
        health_.time=0; health_.grants=0; health_.queued=0; health_.high_water=0;
        if (health_.epoch!=UINT64_MAX) ++health_.epoch;
        for (std::size_t i=0; i<health_.providers; ++i) {
            slots_[i].sequence=0; slots_[i].sealed=0;
            slots_[i].epoch_refused_full=0; slots_[i].epoch_queue_high_water=0;
        }
    }
};
} // namespace zarc
#endif
