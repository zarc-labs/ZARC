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
enum class CallbackKind { configure, initialize, step, receive, reset, shutdown };
struct CallbackSample {
    CallbackKind kind{};
    std::uint64_t epoch{}, logical_time{}, start_ns{}, end_ns{}, budget_ns{};
    std::size_t queue_depth{};
    bool handler_ok{}, overdue{}, valid{};
};
struct QueueUsage {
    std::size_t pending{}, limit{}, high_water{};
    std::uint64_t cancelled{}, unresolved{};
};
struct Health {
    State state{State::stopped};
    std::uint64_t time{}, grants{}, rejected{};
    std::size_t queued{}, high_water{}, providers{};
    std::uint64_t epoch{1}, callbacks{}, max_callback_ns{}, deadline_misses{};
    bool busy{}, callback_active{}, callback_overdue{};
    std::uint64_t active_callback_ns{};
};
class Execution final {
    static constexpr std::size_t max_providers = 16, max_messages = 64;
    struct Slot {
        std::uint32_t id{}; std::uint64_t resources{}, sequence{}; Provider* p{};
        std::uint64_t sealed{};
        std::array<std::uint32_t,max_providers> dependencies{};
        std::size_t dependency_count{}, max_pending{}, high_water{};
        std::uint64_t cancelled{}, unresolved{};
        CallbackSample sample{};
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
    const std::chrono::steady_clock::time_point origin_{std::chrono::steady_clock::now()};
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
                if (ready) { resolved[i]=true; order_[order_count_++]=i; progress=true; }
            }
            if (!progress) { order_count_=0; return false; }
        }
        return true;
    }
    bool has_attempted_dependent(std::uint32_t id) const noexcept {
        for (std::size_t i=0;i<health_.providers;++i) {
            const auto& s=slots_[i];
            if (!s.attempted) continue;
            for (std::size_t j=0;j<s.dependency_count;++j)
                if (s.dependencies[j]==id) return true;
        }
        return false;
    }
    void note_cancel(std::uint32_t source) noexcept {
        if (auto* s=find(source); s && s->cancelled!=UINT64_MAX) ++s->cancelled;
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
    template<class F> bool invoke(std::unique_lock<std::mutex>& lock, Slot& slot, CallbackKind kind, std::uint64_t logical_time, F callback) {
        callback_started_=std::chrono::steady_clock::now();
        health_.callback_active=true;
        lock.unlock();
        const auto start=callback_started_;
        const bool ok=callback();
        const auto end=std::chrono::steady_clock::now();
        const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        lock.lock();
        health_.callback_active=false;
        const auto ns=static_cast<std::uint64_t>(elapsed);
        if (health_.callbacks != UINT64_MAX) ++health_.callbacks;
        if (ns > health_.max_callback_ns) health_.max_callback_ns=ns;
        const bool overdue=limits_.callback_budget_ns && ns > limits_.callback_budget_ns;
        const auto relative=[&](auto point){return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(point-origin_).count());};
        slot.sample={kind,health_.epoch,logical_time,relative(start),relative(end),limits_.callback_budget_ns,health_.queued,ok,overdue,true};
        if (overdue) {
            if (health_.deadline_misses != UINT64_MAX) ++health_.deadline_misses;
            return false;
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
            if (!invoke(lock,s,CallbackKind::configure,health_.time,[&]{return s.p->configure(s.id,s.resources);}) ||
                !invoke(lock,s,CallbackKind::initialize,health_.time,[&]{return s.p->initialize();})) {
                for (std::size_t j=i+1;j>0;--j) {
                    auto& active=slots_[order_[j-1]];
                    if (!has_attempted_dependent(active.id) && invoke(lock,active,CallbackKind::shutdown,health_.time,[&]{return active.p->shutdown();})) active.attempted=false;
                }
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
        if (pending+1>s->high_water) s->high_water=pending+1;
        if (health_.queued > health_.high_water) health_.high_water=health_.queued;
        return Result::ok;
    }
    // Cancel an admitted but unsealed request. Its sequence stays consumed;
    // cancellation is not a successful handler outcome or permission to replay.
    Result cancel(std::uint32_t source,std::uint64_t epoch,std::uint64_t sequence) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.state!=State::ready) return reject(Result::unavailable);
        if (health_.busy) return reject(Result::conflict);
        auto* s=find(source);
        if (!s) return reject(Result::denied);
        if (epoch!=health_.epoch || !sequence) return reject(Result::invalid);
        for (std::size_t i=0;i<health_.queued;++i) {
            if (queue_[i].source!=source || queue_[i].sequence!=sequence) continue;
            if (queue_[i].time<=s->sealed) return reject(Result::conflict);
            for (std::size_t j=i+1;j<health_.queued;++j) queue_[j-1]=queue_[j];
            --health_.queued; note_cancel(source); return Result::ok;
        }
        return reject(Result::unavailable);
    }
    Result queue_usage(std::uint32_t source,QueueUsage& out) {
        std::lock_guard<std::mutex> lock(mutex_);
        const auto* s=find(source);
        if (!s) return reject(Result::unavailable);
        std::size_t pending=0;
        for (std::size_t i=0;i<health_.queued;++i) if (queue_[i].source==source) ++pending;
        out={pending,s->max_pending,s->high_water,s->cancelled,s->unresolved}; return Result::ok;
    }
    // Latest completed callback per provider; a sample from another epoch is
    // explicitly historical. The source verdict remains separate from timing.
    Result callback_sample(std::uint32_t id,CallbackSample& out) {
        std::lock_guard<std::mutex> lock(mutex_);
        const auto* s=find(id);
        if (!s || !s->sample.valid) return reject(Result::unavailable);
        out=s->sample; return Result::ok;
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
            for (std::size_t i=0; i<order_count_; ++i)
                if (!invoke(lock,slots_[order_[i]],CallbackKind::step,t,[&]{return slots_[order_[i]].p->step(t);})) return fail();
            std::size_t n=0;
            while (n<health_.queued && queue_[n].time == t) {
                const auto& m=queue_[n++];
                if (!invoke(lock,*find(m.destination),CallbackKind::receive,t,[&]{return find(m.destination)->p->receive(m);})) return fail();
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
        bool ok=true;
        for (std::size_t i=health_.providers; i>0; --i) {
            const auto index=order_count_==health_.providers ? order_[i-1] : i-1;
            auto& s=slots_[index];
            if (!s.attempted) continue;
            if (has_attempted_dependent(s.id) || !invoke(lock,s,CallbackKind::shutdown,health_.time,[&]{return s.p->shutdown();})) ok=false;
            else s.attempted=false;
        }
        if (!ok) return fail();
        const bool uncertain=health_.state==State::fault;
        health_.state=State::stopped; clear_epoch(uncertain); return Result::ok;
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
            if (!invoke(lock,slots_[order_[i]],CallbackKind::reset,health_.time,[&]{return slots_[order_[i]].p->reset();})) ok=false;
        if (!ok) return fail();
        clear_epoch(); return Result::ok;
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
    void clear_epoch(bool uncertain=false) noexcept {
        for (std::size_t i=0;i<health_.queued;++i) {
            // A failed grant may already have invoked a handler. Do not claim
            // those uncommitted deliveries were cancelled without effect.
            if (uncertain) {
                if (auto* s=find(queue_[i].source); s && s->unresolved!=UINT64_MAX) ++s->unresolved;
            } else note_cancel(queue_[i].source);
        }
        health_.time=0; health_.grants=0; health_.queued=0; health_.high_water=0;
        ++health_.epoch;
        for (std::size_t i=0; i<health_.providers; ++i) {
            slots_[i].sequence=0; slots_[i].sealed=0; slots_[i].high_water=0;
        }
    }
};
} // namespace zarc
#endif
