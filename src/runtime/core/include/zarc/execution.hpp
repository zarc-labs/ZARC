/* SPDX-License-Identifier: MIT */
#ifndef ZARC_EXECUTION_HPP
#define ZARC_EXECUTION_HPP
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <mutex>
#include <tuple>

namespace zarc {
// Host-native candidate. Providers are trusted in-process adapters, not a sandbox.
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
    std::uint64_t callback_budget_ns{0}; // zero disables elapsed-time refusal
};
struct Policy {
    std::uint32_t required{cap_all};
    bool explicit_routes{}, reserved_queues{};
};
struct ProviderInfo {
    std::uint32_t id{}, capabilities{}, abi{1};
    std::uint64_t resources{};
    std::size_t queue_limit{};
    bool available{};
};
struct Health {
    State state{State::stopped};
    std::uint64_t time{}, grants{}, rejected{};
    std::size_t queued{}, high_water{}, providers{};
    std::uint64_t epoch{1}, callbacks{}, max_callback_ns{}, deadline_misses{};
    bool busy{}, callback_active{}, callback_overdue{};
    std::uint64_t active_callback_ns{};
};
// Host monotonic timestamps are relative to construction, never logical grants.
// This read-only sample is overwritten by the next completed callback; it is
// not a retained trace stream or a product timing/queue budget.
enum class CallbackKind { configure, initialize, receive, step, reset, shutdown };
struct CallbackSample {
    std::uint64_t epoch{}, logical_time{}, release_ns{}, complete_ns{}, budget_ns{}, sequence{};
    std::uint32_t provider{}, source{};
    std::size_t queued{};
    CallbackKind kind{CallbackKind::configure};
    bool callback_ok{}, deadline_met{}; // deadline_met is false when budget_ns is zero (not assessed)
};
struct QueueMetrics {
    std::uint64_t previous_epoch{}, discarded_entries{};
    std::size_t queued{}, high_water{}, previous_queued{}, previous_high_water{};
};
class Execution final {
    static constexpr std::size_t max_providers = 16, max_messages = 64;
    struct Slot {
        std::uint32_t id{}; std::uint64_t resources{}, sequence{}; Provider* p{};
        std::uint64_t sealed{};
        std::array<std::uint32_t,max_providers> dependencies{};
        std::size_t dependency_count{}, max_pending{};
        bool attempted{};
        std::uint32_t capabilities{};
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
    const std::chrono::steady_clock::time_point clock_origin_{std::chrono::steady_clock::now()};
    std::chrono::steady_clock::time_point callback_started_{};
    CallbackSample last_callback_{};
    bool callback_recorded_{};
    QueueMetrics queue_metrics_{};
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
                if (ready) { resolved[i]=true; order_[order_count_++]=i; progress=true; }
            }
            if (!progress) { order_count_=0; return false; }
        }
        return true;
    }
    Result reject(Result r) noexcept {
        if (health_.rejected != UINT64_MAX) ++health_.rejected;
        return r;
    }
    Result fail() noexcept { health_.state = State::fault; return Result::fault; }
    struct Operation {
        bool& busy;
        explicit Operation(bool& flag) : busy(flag) { busy=true; }
        ~Operation() { busy=false; }
    };
    template<class F> bool invoke(std::unique_lock<std::mutex>& lock,std::uint32_t provider,CallbackKind kind,
        std::uint64_t logical_time,F callback,std::uint32_t source=0,std::uint64_t sequence=0) {
        callback_started_=std::chrono::steady_clock::now();
        health_.callback_active=true;
        lock.unlock();
        const auto start=callback_started_;
        const bool ok=callback();
        const auto finish=std::chrono::steady_clock::now();
        const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(finish-start).count();
        lock.lock();
        health_.callback_active=false;
        const auto ns=static_cast<std::uint64_t>(elapsed);
        if (health_.callbacks != UINT64_MAX) ++health_.callbacks;
        if (ns > health_.max_callback_ns) health_.max_callback_ns=ns;
        const bool met=limits_.callback_budget_ns && ns<=limits_.callback_budget_ns;
        const auto relative=[&](std::chrono::steady_clock::time_point t) {
            return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t-clock_origin_).count());
        };
        last_callback_={health_.epoch,logical_time,relative(start),relative(finish),limits_.callback_budget_ns,
            sequence,provider,source,health_.queued,kind,ok,met};
        callback_recorded_=true;
        if (limits_.callback_budget_ns && !met && health_.deadline_misses != UINT64_MAX) ++health_.deadline_misses;
        return ok && (!limits_.callback_budget_ns || met);
    }
    // A failed teardown keeps its dependency claims until cleanup succeeds.
    // Reverse topological traversal also permits unrelated branches to stop.
    bool cleanup(std::unique_lock<std::mutex>& lock) {
        bool ok=true;
        for (std::size_t n=order_count_; n>0; --n) {
            auto& s=slots_[order_[n-1]];
            if (!s.attempted) continue;
            bool needed=false;
            for (std::size_t i=0;i<health_.providers && !needed;++i) {
                const auto& dependent=slots_[i];
                if (!dependent.attempted) continue;
                for (std::size_t j=0;j<dependent.dependency_count;++j)
                    if (dependent.dependencies[j]==s.id) { needed=true; break; }
            }
            if (needed || !invoke(lock,s.id,CallbackKind::shutdown,health_.time,[&]{return s.p->shutdown();})) ok=false;
            else s.attempted=false;
        }
        return ok;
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
              health_.state==State::ready && !health_.busy}; return Result::ok;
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
        slot.dependency_count=dependency_count;
        slot.max_pending=max_pending ? max_pending : limits_.messages;
        for (std::size_t j=0;j<dependency_count;++j) slot.dependencies[j]=dependencies[j];
        order_count_=0;
        return Result::ok;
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
        Operation operation(health_.busy);
        for (std::size_t i=0; i<order_count_; ++i) {
            auto& s=slots_[order_[i]];
            s.attempted=true;
            if (!invoke(lock,s.id,CallbackKind::configure,health_.time,[&]{return s.p->configure(s.id,s.resources);}) ||
                !invoke(lock,s.id,CallbackKind::initialize,health_.time,[&]{return s.p->initialize();})) {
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
        if (health_.queued == limits_.messages) return reject(Result::full);
        std::size_t pending=0;
        for (std::size_t i=0;i<health_.queued;++i)
            if (queue_[i].source==source) ++pending;
        if (pending>=s->max_pending) return reject(Result::full);
        std::size_t i=health_.queued++;
        while (i && before(m,queue_[i-1])) { queue_[i]=queue_[i-1]; --i; }
        queue_[i]=m; s->sequence=m.sequence;
        if (health_.queued > health_.high_water) health_.high_water=health_.queued;
        return Result::ok;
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
        if (limits_.require_seals)
            for (std::size_t i=0; i<health_.providers; ++i)
                if (slots_[i].sealed < target) return reject(Result::unavailable);
        Operation operation(health_.busy);
        while (health_.time < target) {
            const auto t=health_.queued && queue_[0].time < target ? queue_[0].time : target;
            if (health_.grants == UINT64_MAX) return fail();
            for (std::size_t i=0; i<health_.providers; ++i)
                if (!invoke(lock,slots_[i].id,CallbackKind::step,t,[&]{return slots_[i].p->step(t);})) return fail();
            std::size_t n=0;
            while (n<health_.queued && queue_[n].time == t) {
                const auto& m=queue_[n++];
                if (!invoke(lock,m.destination,CallbackKind::receive,t,[&]{return find(m.destination)->p->receive(m);},m.source,m.sequence)) return fail();
            }
            for (std::size_t i=n; i<health_.queued; ++i) queue_[i-n]=queue_[i];
            health_.queued-=n; health_.time=t; ++health_.grants;
        }
        return Result::ok;
    }
    // Stop attempted adapters in reverse dependency order; failed cleanup is retryable.
    // A provider must tolerate shutdown after unsuccessful configuration.
    Result shutdown() {
        std::unique_lock<std::mutex> lock(mutex_);
        if (health_.busy) return reject(Result::conflict);
        if (health_.epoch == UINT64_MAX) return fail();
        Operation operation(health_.busy);
        if (!cleanup(lock)) return fail();
        health_.state=State::stopped; clear_epoch(); return Result::ok;
    }
    Result reset() {
        std::unique_lock<std::mutex> lock(mutex_);
        if (health_.busy) return reject(Result::conflict);
        if (health_.state != State::ready) return reject(Result::unavailable);
        for (std::size_t i=0;i<health_.providers;++i)
            if (!(slots_[i].capabilities&cap_reset)) return reject(Result::unavailable);
        if (health_.epoch == UINT64_MAX) return fail();
        Operation operation(health_.busy);
        bool ok=true;
        for (std::size_t i=0; i<order_count_; ++i)
            if (!invoke(lock,slots_[order_[i]].id,CallbackKind::reset,health_.time,[&]{return slots_[order_[i]].p->reset();})) ok=false;
        if (!ok) return fail();
        clear_epoch(); return Result::ok;
    }
    bool last_callback(CallbackSample& out) const {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!callback_recorded_) return false;
        out=last_callback_; return true;
    }
    QueueMetrics queue_metrics() const {
        std::lock_guard<std::mutex> lock(mutex_);
        auto snapshot=queue_metrics_;
        snapshot.queued=health_.queued; snapshot.high_water=health_.high_water;
        return snapshot;
    }
    Health health() const {
        std::lock_guard<std::mutex> lock(mutex_);
        auto snapshot=health_;
        if (snapshot.callback_active) {
            const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(
                std::chrono::steady_clock::now()-callback_started_).count();
            snapshot.active_callback_ns=static_cast<std::uint64_t>(elapsed);
            snapshot.callback_overdue=limits_.callback_budget_ns &&
                snapshot.active_callback_ns>limits_.callback_budget_ns;
        }
        return snapshot;
    }
private:
    void clear_epoch() noexcept {
        queue_metrics_.previous_epoch=health_.epoch;
        queue_metrics_.previous_queued=health_.queued;
        queue_metrics_.previous_high_water=health_.high_water;
        // Discarded queue records do not imply that a partially executed effect
        // was cancelled or reversed. Preserve the accounting across epochs.
        queue_metrics_.discarded_entries=health_.queued>UINT64_MAX-queue_metrics_.discarded_entries?
            UINT64_MAX:queue_metrics_.discarded_entries+health_.queued;
        health_.time=0; health_.grants=0; health_.queued=0; health_.high_water=0;
        ++health_.epoch;
        for (std::size_t i=0; i<health_.providers; ++i) {
            slots_[i].sequence=0; slots_[i].sealed=0;
        }
    }
};
} // namespace zarc
#endif
