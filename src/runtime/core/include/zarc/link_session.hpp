/* SPDX-License-Identifier: MIT */
#ifndef ZARC_LINK_SESSION_HPP
#define ZARC_LINK_SESSION_HPP
#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
namespace zarc {
// Single-owner, bounded host link state; caller supplies trusted link identity
// and monotonic ticks. No wire authentication or physical timing claim.
class LinkSession final {
public:
    enum class Status { ok, invalid, unavailable, busy, unknown, conflict };
    struct Version { std::uint16_t major, low, high; };
    struct Config { std::size_t pending, retained, buffered; std::uint64_t ttl, timeout; };
    struct Event { std::uint64_t generation; std::uint32_t value; };
    struct Request { std::uint64_t id, expires; };
    struct Outcome { std::uint64_t id; std::uint32_t value; };
    static constexpr std::size_t capacity=32;
private:
    Config cfg_; Version local_;
    bool up_=false, valid_=false, syncing_=false;
    std::uint64_t epoch_=0, now_=0, last_=0, last_id_=0, floor_=0;
    std::uint16_t minor_=0;
    std::uint32_t floor_value_=0;
    bool floor_known_=false, floor_conflict_=false;
    Event current_{};
    std::array<Event,capacity> events_{};
    std::array<Request,capacity> requests_{};
    std::array<Outcome,capacity> outcomes_{};
    std::size_t events_n_=0, requests_n_=0, outcomes_n_=0;
    void advance_floor(std::uint64_t generation) noexcept {
        if (generation>floor_) { floor_=generation; floor_known_=false; floor_conflict_=false; }
    }
    void remember(Event e) noexcept {
        advance_floor(e.generation); floor_value_=e.value; floor_known_=true; floor_conflict_=false;
    }
    void invalidate() noexcept {
        if (events_n_) advance_floor(events_[events_n_-1].generation);
        valid_=false; syncing_=false; current_={}; events_n_=0;
    }
    void disconnect() noexcept { up_=false; invalidate(); requests_n_=outcomes_n_=0; last_id_=0; floor_=0; minor_=0; floor_known_=floor_conflict_=false; }
    void lose(Event e) noexcept {
        if (e.generation==floor_ && floor_known_ && e.value!=floor_value_) floor_conflict_=true;
        if (events_n_ && events_[events_n_-1].generation==e.generation && events_[events_n_-1].value!=e.value) {
            advance_floor(e.generation); floor_conflict_=true;
        }
        advance_floor(e.generation); invalidate();
    }
    static bool next(std::uint64_t previous,std::uint64_t following) noexcept {
        return previous!=std::numeric_limits<std::uint64_t>::max() && following==previous+1;
    }
public:
    LinkSession(Config config, Version local) noexcept : cfg_(config), local_(local) {}
    bool configured() const noexcept {
        return cfg_.pending>0 && cfg_.pending<=capacity && cfg_.retained>0 && cfg_.retained<=capacity &&
            cfg_.buffered>0 && cfg_.buffered<=capacity && cfg_.ttl>0 && cfg_.timeout>0 && local_.major>0 && local_.low<=local_.high;
    }
    Status tick(std::uint64_t now) noexcept {
        if (now<now_) return Status::invalid;
        now_=now;
        if (up_ && now_-last_>=cfg_.timeout) disconnect();
        std::size_t n=0;
        for (std::size_t i=0;i<requests_n_;++i)
            if (requests_[i].expires>now_) requests_[n++]=requests_[i];
        requests_n_=n; return Status::ok;
    }
    Status connect(Version peer, std::uint64_t now) noexcept {
        if (!configured() || now<now_ || peer.major!=local_.major || peer.low>peer.high ||
            peer.low>local_.high || local_.low>peer.high || epoch_==std::numeric_limits<std::uint64_t>::max()) return Status::invalid;
        if (up_) return Status::conflict;
        disconnect(); now_=last_=now; ++epoch_; up_=true;
        minor_=peer.high<local_.high?peer.high:local_.high; return Status::ok;
    }
    Status heartbeat(std::uint64_t epoch, std::uint64_t now) noexcept {
        if (tick(now)!=Status::ok) return Status::invalid;
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        last_=now_; return Status::ok;
    }
    void close() noexcept { disconnect(); }
    std::uint64_t epoch() const noexcept { return epoch_; }
    std::uint16_t minor() const noexcept { return minor_; }
    bool available() const noexcept { return up_; }
    bool observe(Event& out) const noexcept { if (!valid_) return false; out=current_; return true; }
    Status begin_snapshot(std::uint64_t epoch) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        invalidate(); syncing_=true; return Status::ok;
    }
    Status event(std::uint64_t epoch, Event e) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        if (!e.generation) return Status::invalid;
        if (syncing_) {
            if (events_n_==cfg_.buffered) { lose(e); return Status::busy; }
            if (events_n_ && !next(events_[events_n_-1].generation,e.generation)) { lose(e); return Status::unknown; }
            events_[events_n_++]=e; return Status::ok;
        }
        if (!valid_ || !next(current_.generation,e.generation)) { lose(e); return Status::unknown; }
        current_=e; remember(e); return Status::ok;
    }
    Status snapshot(std::uint64_t epoch, Event base) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        if (!syncing_ || !base.generation) return Status::invalid;
        if (base.generation<floor_ || (base.generation==floor_ && floor_conflict_)) return Status::unknown;
        if (base.generation==floor_ && floor_known_ && base.value!=floor_value_) { lose(base); return Status::unknown; }
        for (std::size_t i=0;i<events_n_;++i) {
            if (events_[i].generation==base.generation && events_[i].value!=base.value) {
                advance_floor(base.generation); floor_conflict_=true; invalidate(); return Status::unknown;
            }
            if (events_[i].generation<=base.generation) continue;
            if (!next(base.generation,events_[i].generation)) { lose(events_[events_n_-1]); return Status::unknown; }
            base=events_[i];
        }
        current_=base; remember(base); valid_=true; syncing_=false; events_n_=0; return Status::ok;
    }
    Status submit(std::uint64_t epoch, std::uint64_t id) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        if (!id || id<=last_id_) return Status::conflict;
        if (requests_n_==cfg_.pending) return Status::busy;
        if (cfg_.ttl>std::numeric_limits<std::uint64_t>::max()-now_) return Status::invalid;
        requests_[requests_n_++]={id,now_+cfg_.ttl}; last_id_=id; return Status::ok;
    }
    Status abandon(std::uint64_t epoch, std::uint64_t id) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        std::size_t i=0; while(i<requests_n_ && requests_[i].id!=id) ++i;
        if (i==requests_n_) return Status::unknown;
        for (;i+1<requests_n_;++i) requests_[i]=requests_[i+1];
        --requests_n_; return Status::ok;
    }
    Status complete(std::uint64_t epoch, Outcome result) noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        std::size_t i=0; while(i<requests_n_ && requests_[i].id!=result.id) ++i;
        if (i==requests_n_) return Status::unknown;
        for (;i+1<requests_n_;++i) requests_[i]=requests_[i+1];
        --requests_n_;
        if (outcomes_n_==cfg_.retained) {
            for (i=1;i<outcomes_n_;++i) outcomes_[i-1]=outcomes_[i];
            --outcomes_n_;
        }
        outcomes_[outcomes_n_++]=result; return Status::ok;
    }
    Status outcome(std::uint64_t epoch, std::uint64_t id, Outcome& out) const noexcept {
        if (!up_ || epoch!=epoch_) return Status::unavailable;
        for (std::size_t i=0;i<outcomes_n_;++i) if (outcomes_[i].id==id) { out=outcomes_[i]; return Status::ok; }
        return Status::unknown;
    }
};
} // namespace zarc
#endif
