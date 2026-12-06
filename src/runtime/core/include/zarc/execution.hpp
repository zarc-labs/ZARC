/* SPDX-License-Identifier: MIT */
#ifndef ZARC_EXECUTION_HPP
#define ZARC_EXECUTION_HPP
#include <array>
#include <cstddef>
#include <cstdint>
#include <mutex>
#include <tuple>

namespace zarc {
// Host-native candidate. Providers are trusted in-process adapters, not a sandbox.
// Calls are serialized; callbacks must be bounded, noexcept and non-reentrant.
enum class Result { ok, invalid, conflict, denied, full, unavailable, fault };
enum class State { stopped, ready, fault };
struct Message {
    std::uint64_t time{}, sequence{};
    std::uint32_t source{}, destination{}, value{};
};
struct Provider {
    virtual ~Provider() = default;
    virtual bool configure(std::uint32_t id, std::uint64_t resources) noexcept = 0;
    virtual bool initialize() noexcept = 0;
    virtual bool receive(const Message&) noexcept = 0;
    // Grant is absolute logical time; true acknowledges completion at that grant.
    virtual bool step(std::uint64_t grant) noexcept = 0;
    virtual bool reset() noexcept = 0;
    virtual bool shutdown() noexcept = 0;
};
struct Limits { std::size_t providers, messages; std::uint64_t resources; };
struct Health {
    State state{State::stopped};
    std::uint64_t time{}, grants{}, rejected{};
    std::size_t queued{}, high_water{}, providers{};
};
class Execution final {
    static constexpr std::size_t max_providers = 16, max_messages = 64;
    struct Slot { std::uint32_t id{}; std::uint64_t resources{}, sequence{}; Provider* p{}; };
    Limits limits_;
    mutable std::mutex mutex_;
    std::array<Slot, max_providers> slots_{};
    std::array<Message, max_messages> queue_{};
    Health health_{};
    bool valid() const noexcept {
        return limits_.providers && limits_.providers <= max_providers &&
               limits_.messages && limits_.messages <= max_messages;
    }
    Slot* find(std::uint32_t id) noexcept {
        for (std::size_t i=0; i<health_.providers; ++i)
            if (slots_[i].id == id) return &slots_[i];
        return nullptr;
    }
    Result reject(Result r) noexcept {
        if (health_.rejected != UINT64_MAX) ++health_.rejected;
        return r;
    }
    Result fail() noexcept { health_.state = State::fault; return Result::fault; }
    static bool before(const Message& a, const Message& b) noexcept {
        return std::tie(a.time,a.source,a.sequence) < std::tie(b.time,b.source,b.sequence);
    }
public:
    explicit Execution(Limits limits) noexcept : limits_(limits) {}
    // Adapter lifetimes must exceed the execution object and its explicit shutdown.
    Result add(std::uint32_t id, std::uint64_t resources, Provider& p) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!valid() || !id || (resources & ~limits_.resources)) return reject(Result::invalid);
        if (health_.state != State::stopped) return reject(Result::conflict);
        if (health_.providers == limits_.providers) return reject(Result::full);
        for (std::size_t i=0; i<health_.providers; ++i)
            if (slots_[i].id == id || slots_[i].p == &p || (slots_[i].resources & resources))
                return reject(Result::conflict);
        std::size_t i=health_.providers++;
        while (i && slots_[i-1].id > id) { slots_[i]=slots_[i-1]; --i; }
        slots_[i]={id,resources,0,&p};
        return Result::ok;
    }
    bool available(std::uint32_t id) {
        std::lock_guard<std::mutex> lock(mutex_);
        return health_.state == State::ready && find(id);
    }
    bool authorized(std::uint32_t id, std::uint64_t resources) {
        std::lock_guard<std::mutex> lock(mutex_);
        const auto* s=find(id);
        return health_.state == State::ready && s && resources && !(resources & ~s->resources);
    }
    Result start() {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!valid() || !health_.providers || health_.state != State::stopped)
            return reject(Result::invalid);
        for (std::size_t i=0; i<health_.providers; ++i) {
            auto& s=slots_[i];
            if (!s.p->configure(s.id,s.resources) || !s.p->initialize()) return fail();
        }
        health_.state=State::ready; return Result::ok;
    }
    // Source is supplied by the trusted host binding, never by wire data alone.
    // Each source must submit consecutive sequence numbers; no allocation after construction.
    Result submit(std::uint32_t source, std::uint64_t resource, const Message& m) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.state != State::ready) return reject(Result::unavailable);
        auto* s=find(source);
        if (!s || source != m.source || !resource || (resource & ~s->resources))
            return reject(Result::denied);
        if (!find(m.destination) || m.time <= health_.time || s->sequence == UINT64_MAX ||
            m.sequence != s->sequence+1) return reject(Result::invalid);
        if (health_.queued == limits_.messages) return reject(Result::full);
        std::size_t i=health_.queued++;
        while (i && before(m,queue_[i-1])) { queue_[i]=queue_[i-1]; --i; }
        queue_[i]=m; s->sequence=m.sequence;
        if (health_.queued > health_.high_water) health_.high_water=health_.queued;
        return Result::ok;
    }
    // Host closes input for a grant before calling advance. All providers acknowledge
    // each event timestamp then the requested target. Partial failure latches fault;
    // no rollback or successful grant is reported for that failed boundary.
    Result advance(std::uint64_t target) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.state != State::ready) return reject(Result::unavailable);
        if (target <= health_.time) return reject(Result::invalid);
        while (health_.time < target) {
            const auto t=health_.queued && queue_[0].time < target ? queue_[0].time : target;
            if (health_.grants == UINT64_MAX) return fail();
            for (std::size_t i=0; i<health_.providers; ++i)
                if (!slots_[i].p->step(t)) return fail();
            std::size_t n=0;
            while (n<health_.queued && queue_[n].time == t) {
                const auto& m=queue_[n++];
                if (!find(m.destination)->p->receive(m)) return fail();
            }
            for (std::size_t i=n; i<health_.queued; ++i) queue_[i-n]=queue_[i];
            health_.queued-=n; health_.time=t; ++health_.grants;
        }
        return Result::ok;
    }
    // Shutdown is called in reverse ID order, even after partial startup failure.
    // Adapters must tolerate shutdown before initialization and repeated shutdown.
    Result shutdown() {
        std::lock_guard<std::mutex> lock(mutex_);
        bool ok=true;
        for (std::size_t i=health_.providers; i>0; --i)
            if (!slots_[i-1].p->shutdown()) ok=false;
        if (!ok) return fail();
        health_.state=State::stopped; clear_epoch(); return Result::ok;
    }
    Result reset() {
        std::lock_guard<std::mutex> lock(mutex_);
        if (health_.state != State::ready) return reject(Result::unavailable);
        bool ok=true;
        for (std::size_t i=0; i<health_.providers; ++i)
            if (!slots_[i].p->reset()) ok=false;
        if (!ok) return fail();
        clear_epoch(); return Result::ok;
    }
    Health health() const {
        std::lock_guard<std::mutex> lock(mutex_); return health_;
    }
private:
    void clear_epoch() noexcept {
        health_.time=0; health_.grants=0; health_.queued=0; health_.high_water=0;
        for (std::size_t i=0; i<health_.providers; ++i) slots_[i].sequence=0;
    }
};
} // namespace zarc
#endif
