/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_LINK_SESSION_HPP
#define ZARC_LINK_SESSION_HPP
#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <type_traits>
namespace zarc {
// Single-owner, bounded host link state; caller supplies trusted link identity
// and monotonic ticks. No wire authentication or physical timing claim.
template<class EventValue, class ResultValue>
class BasicLinkSession final {
    static_assert(std::is_trivial<EventValue>::value && std::is_standard_layout<EventValue>::value
        && sizeof(EventValue)<=256,"bounded fixed-size event value required");
    static_assert(std::is_trivial<ResultValue>::value && std::is_standard_layout<ResultValue>::value
        && sizeof(ResultValue)<=256,"bounded fixed-size result required");
public:
    enum class Status { ok, invalid, unavailable, busy, unknown, conflict };
    struct Version { std::uint16_t major, low, high; };
    // A zero result TTL retains outcomes until capacity eviction or link loss.
    // A nonzero result TTL expires outcomes at the owner-clock deadline.
    struct Config { std::size_t pending, retained, buffered; std::uint64_t ttl, timeout, result_ttl=0; };
    struct Event { std::uint64_t generation; EventValue value; };
    struct Request { std::uint64_t id, expires; };
    struct Outcome { std::uint64_t id; ResultValue value; };
    struct Metrics {
        std::size_t pending{}, retained{}, buffered{}, pending_high_water{}, retained_high_water{}, buffered_high_water{};
        std::uint64_t saturated{}, expired{}, cancelled{}, disconnected_pending{}, evicted{}, expired_retained{}, lost_events{}, discarded_events{};
        std::uint64_t pending_full{}, buffered_full{}, clock_regressions{}, disconnected_retained{};
        bool counter_saturated{};
    };
    static constexpr std::size_t capacity=32;
private:
    Config cfg_; Version local_;
    bool up_=false, valid_=false, syncing_=false;
    std::uint64_t epoch_=0, now_=0, last_=0, last_id_=0, floor_=0;
    std::uint64_t conflict_generation_=0;
    std::uint16_t minor_=0;
    Event current_{}; // Retain the last value internally for consistency checks.
    std::array<Event,capacity> events_{};
    std::array<Request,capacity> requests_{};
    struct Retained { Outcome outcome; std::uint64_t completed; };
    std::array<Retained,capacity> outcomes_{};
    std::size_t events_n_=0, requests_n_=0, outcomes_n_=0;
    Metrics metrics_{}, epoch_metrics_{};
    static void count(Metrics& m,std::uint64_t Metrics::*field,std::size_t amount) noexcept {
        const auto max=std::numeric_limits<std::uint64_t>::max();
        auto& n=m.*field;
        if (amount>max-n) { n=max; m.counter_saturated=true; }
        else n+=amount;
    }
    static void high(std::size_t& peak,std::size_t current) noexcept {
        if (current>peak) peak=current;
    }
    void count_both(std::uint64_t Metrics::*field,std::size_t amount=1) noexcept {
        count(metrics_,field,amount); count(epoch_metrics_,field,amount);
    }
    void high_both(std::size_t Metrics::*field,std::size_t current) noexcept {
        high(metrics_.*field,current); high(epoch_metrics_.*field,current);
    }
    bool current_epoch(std::uint64_t epoch) const noexcept { return up_ && epoch==epoch_; }
    Status synchronize(std::uint64_t epoch,std::uint64_t now) noexcept {
        // A stale peer epoch must not advance or otherwise mutate the new link.
        if (!current_epoch(epoch)) return Status::unavailable;
        if (tick(now)!=Status::ok) return Status::invalid;
        return current_epoch(epoch)?Status::ok:Status::unavailable;
    }
    void remove_request(std::size_t i) noexcept {
        for (;i+1<requests_n_;++i) requests_[i]=requests_[i+1];
        --requests_n_;
    }
    void invalidate() noexcept {
        if (events_n_ && events_[events_n_-1].generation>floor_) floor_=events_[events_n_-1].generation;
        count_both(&Metrics::discarded_events,events_n_);
        valid_=false; syncing_=false; events_n_=0;
    }
    void disconnect() noexcept {
        count_both(&Metrics::disconnected_pending,requests_n_);
        count_both(&Metrics::disconnected_retained,outcomes_n_);
        up_=false; invalidate(); requests_n_=outcomes_n_=0;
        last_id_=floor_=conflict_generation_=0; minor_=0; current_={};
    }
    void lose(Event e) noexcept { count_both(&Metrics::lost_events); if (e.generation>floor_) floor_=e.generation; invalidate(); }
    Status contradict(Event e) noexcept {
        if (e.generation>conflict_generation_) conflict_generation_=e.generation;
        lose(e); return Status::conflict;
    }
    static bool next(std::uint64_t previous,std::uint64_t following) noexcept {
        return previous!=std::numeric_limits<std::uint64_t>::max() && following==previous+1;
    }
public:
    BasicLinkSession(Config config, Version local) noexcept : cfg_(config), local_(local) {}
    bool configured() const noexcept {
        return cfg_.pending>0 && cfg_.pending<=capacity && cfg_.retained>0 && cfg_.retained<=capacity &&
            cfg_.buffered>0 && cfg_.buffered<=capacity && cfg_.ttl>0 && cfg_.timeout>0 && local_.major>0 && local_.low<=local_.high;
    }
    Status tick(std::uint64_t now) noexcept {
        if (now<now_) {
            if (up_) { count_both(&Metrics::clock_regressions); disconnect(); }
            return Status::invalid;
        }
        now_=now;
        if (up_ && now_-last_>=cfg_.timeout) disconnect();
        std::size_t n=0;
        for (std::size_t i=0;i<requests_n_;++i)
            if (requests_[i].expires>now_) requests_[n++]=requests_[i];
            else count_both(&Metrics::expired);
        requests_n_=n;
        if (cfg_.result_ttl) {
            n=0;
            for (std::size_t i=0;i<outcomes_n_;++i)
                if (now_-outcomes_[i].completed<cfg_.result_ttl) outcomes_[n++]=outcomes_[i];
                else count_both(&Metrics::expired_retained);
            outcomes_n_=n;
        }
        return Status::ok;
    }
    Status connect(Version peer, std::uint64_t now) noexcept {
        if (now<now_) return tick(now);
        if (!configured() || peer.major!=local_.major || peer.low>peer.high ||
            peer.low>local_.high || local_.low>peer.high || epoch_==std::numeric_limits<std::uint64_t>::max()) return Status::invalid;
        // The caller supplies local monotonic time; a new valid negotiation
        // at or after the heartbeat deadline may recover a timed-out link.
        if (up_) {
            if (now-last_<cfg_.timeout) return Status::conflict;
            tick(now);
        }
        disconnect(); epoch_metrics_={}; now_=last_=now; ++epoch_; up_=true;
        minor_=peer.high<local_.high?peer.high:local_.high; return Status::ok;
    }
    Status heartbeat(std::uint64_t epoch, std::uint64_t now) noexcept {
        const auto status=synchronize(epoch,now);
        if (status!=Status::ok) return status;
        last_=now_; return Status::ok;
    }
    void close() noexcept { disconnect(); } // trusted local shutdown
    Status close(std::uint64_t epoch) noexcept {
        if (!current_epoch(epoch)) return Status::unavailable;
        disconnect(); return Status::ok;
    }
    std::uint64_t epoch() const noexcept { return epoch_; }
    std::uint16_t minor() const noexcept { return minor_; }
    bool available() const noexcept { return up_; }
    bool observe(Event& out) const noexcept { if (!valid_) return false; out=current_; return true; }
    // Timed entry points below are for the owner/transport tick boundary.
    // Do not infer identity or clock synchronization from a wire timestamp.
    Status observe_at(std::uint64_t epoch,std::uint64_t now,Event& out) noexcept {
        const auto status=synchronize(epoch,now);
        if (status!=Status::ok) return status;
        return observe(out)?Status::ok:Status::unknown;
    }
    Metrics metrics() const noexcept {
        auto m=metrics_; m.pending=requests_n_; m.retained=outcomes_n_; m.buffered=events_n_; return m;
    }
    // Lifetime metrics remain the existing default. Per-link counters are
    // retained after close, then reset only on successful new negotiation.
    Metrics epoch_metrics() const noexcept {
        auto m=epoch_metrics_; m.pending=requests_n_; m.retained=outcomes_n_; m.buffered=events_n_; return m;
    }
    Status begin_snapshot(std::uint64_t epoch) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        invalidate(); syncing_=true; return Status::ok;
    }
    Status event(std::uint64_t epoch, Event e) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        if (!e.generation) return Status::invalid;
        if (e.generation<=conflict_generation_) return Status::unknown;
        if (e.generation==current_.generation) {
            if (e.value!=current_.value) return contradict(e);
            return valid_ || syncing_ ? Status::ok : Status::unknown;
        }
        if (syncing_) {
            for (std::size_t i=0;i<events_n_;++i)
                if (events_[i].generation==e.generation)
                    return events_[i].value==e.value ? Status::ok : contradict(e);
            if (events_n_==cfg_.buffered) { count_both(&Metrics::saturated); count_both(&Metrics::buffered_full); lose(e); return Status::busy; }
            if (events_n_ && !next(events_[events_n_-1].generation,e.generation)) { lose(e); return Status::unknown; }
            events_[events_n_++]=e; high_both(&Metrics::buffered_high_water,events_n_); return Status::ok;
        }
        if (!valid_ || !next(current_.generation,e.generation)) { lose(e); return Status::unknown; }
        current_=e; floor_=e.generation; return Status::ok;
    }
    Status snapshot(std::uint64_t epoch, Event base) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        if (!syncing_ || !base.generation) return Status::invalid;
        if (base.generation<floor_ || base.generation<=conflict_generation_) return Status::unknown;
        if (base.generation==current_.generation && base.value!=current_.value) return contradict(base);
        for (std::size_t i=0;i<events_n_;++i) {
            if (events_[i].generation==base.generation && events_[i].value!=base.value) return contradict(base);
            if (events_[i].generation<=base.generation) continue;
            if (!next(base.generation,events_[i].generation)) { lose(events_[events_n_-1]); return Status::unknown; }
            base=events_[i];
        }
        current_=base; floor_=base.generation; conflict_generation_=0; valid_=true; syncing_=false; events_n_=0; return Status::ok;
    }
    Status begin_snapshot_at(std::uint64_t epoch,std::uint64_t now) noexcept {
        const auto status=synchronize(epoch,now);
        return status==Status::ok?begin_snapshot(epoch):status;
    }
    Status event_at(std::uint64_t epoch,std::uint64_t now,Event e) noexcept {
        const auto status=synchronize(epoch,now);
        return status==Status::ok?event(epoch,e):status;
    }
    Status snapshot_at(std::uint64_t epoch,std::uint64_t now,Event base) noexcept {
        const auto status=synchronize(epoch,now);
        return status==Status::ok?snapshot(epoch,base):status;
    }
    Status submit(std::uint64_t epoch, std::uint64_t id) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        if (!id || id<=last_id_) return Status::conflict;
        if (requests_n_==cfg_.pending) { count_both(&Metrics::saturated); count_both(&Metrics::pending_full); return Status::busy; }
        if (cfg_.ttl>std::numeric_limits<std::uint64_t>::max()-now_) return Status::invalid;
        requests_[requests_n_++]={id,now_+cfg_.ttl}; last_id_=id;
        high_both(&Metrics::pending_high_water,requests_n_); return Status::ok;
    }
    Status submit_until(std::uint64_t epoch,std::uint64_t id,std::uint64_t now,std::uint64_t deadline) noexcept {
        const auto status=synchronize(epoch,now);
        if (status!=Status::ok) return status;
        if (deadline<=now_) return Status::invalid;
        // Both limits are in the same declared local clock domain.
        if (!id || id<=last_id_) return Status::conflict;
        if (requests_n_==cfg_.pending) { count_both(&Metrics::saturated); count_both(&Metrics::pending_full); return Status::busy; }
        const auto remaining=deadline-now_;
        requests_[requests_n_++]={id,now_+(remaining<cfg_.ttl?remaining:cfg_.ttl)};
        last_id_=id; high_both(&Metrics::pending_high_water,requests_n_); return Status::ok;
    }
    // Cancellation removes an admitted pending correlation, not an already
    // observed effect. Never manufacture a successful result for a cancelled ID.
    Status cancel_at(std::uint64_t epoch,std::uint64_t id,std::uint64_t now) noexcept {
        const auto status=synchronize(epoch,now);
        if (status!=Status::ok) return status;
        for (std::size_t i=0;i<requests_n_;++i) if (requests_[i].id==id) {
            remove_request(i); count_both(&Metrics::cancelled); return Status::ok;
        }
        return Status::unknown;
    }
    Status complete(std::uint64_t epoch, Outcome result) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        std::size_t i=0; while(i<requests_n_ && requests_[i].id!=result.id) ++i;
        if (i==requests_n_) return Status::unknown;
        remove_request(i);
        if (outcomes_n_==cfg_.retained) {
            count_both(&Metrics::evicted);
            for (i=1;i<outcomes_n_;++i) outcomes_[i-1]=outcomes_[i];
            --outcomes_n_;
        }
        outcomes_[outcomes_n_++]={result,now_}; high_both(&Metrics::retained_high_water,outcomes_n_); return Status::ok;
    }
    Status complete_at(std::uint64_t epoch,std::uint64_t now,Outcome result) noexcept {
        const auto status=synchronize(epoch,now);
        return status==Status::ok?complete(epoch,result):status;
    }
    Status outcome_at(std::uint64_t epoch,std::uint64_t now,std::uint64_t id,Outcome& out) noexcept {
        const auto status=synchronize(epoch,now);
        return status==Status::ok?outcome(epoch,id,out):status;
    }
    Status outcome(std::uint64_t epoch, std::uint64_t id, Outcome& out) const noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        for (std::size_t i=0;i<outcomes_n_;++i) if (outcomes_[i].outcome.id==id) { out=outcomes_[i].outcome; return Status::ok; }
        return Status::unknown;
    }
};
// Preserve the existing fixed scalar binding and public source interface.
using LinkSession=BasicLinkSession<std::uint32_t,std::uint32_t>;
} // namespace zarc
#endif
