/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_REQUEST_LINK_HPP
#define ZARC_REQUEST_LINK_HPP
#include "zarc/core.h"
#include "zarc/link_session.hpp"
namespace zarc {
/* Existing fixed request profile only. The transport must establish the peer
 * context out of band. An endpoint token is a local binding, NOT a credential.
 * Single owner, bounded synchronous handler, no physical-effect confirmation. */
class RequestLink final {
public:
    struct Peer { std::uint32_t endpoint, principal; };
    enum class Completion { not_admitted, known, link_lost, deadline, handler_unknown, retention_failed };
    struct Receipt {
        zarc_result admission=ZARC_UNKNOWN;
        bool repeat=false, completion_known=false;
        zarc_result handler_result=ZARC_UNKNOWN;
        Completion completion=Completion::not_admitted;
    };
    using Clock=std::uint32_t (*)(void *) noexcept;
    using Policy=bool (*)(void *,const zarc_request&) noexcept;
    using Handler=zarc_result (*)(void *,const zarc_request&) noexcept;
private:
    struct Entry { zarc_request request{}; zarc_result result=ZARC_UNKNOWN; };
    LinkSession session_;
    LinkSession::Version version_;
    std::size_t retention_;
    // Identity history is bounded independently of live outcome TTL. An
    // expired identity is never re-executed; only session_ authorizes replay.
    std::array<Entry,LinkSession::capacity> retained_{};
    std::size_t count_=0;
    Peer peer_{};
    std::uint32_t wire_session_=0,last_session_=0,now_=0;
    void* context_;
    Clock clock_;
    Policy policy_;
    Handler handler_;
    bool busy_=false;
    struct Guard { bool& busy; explicit Guard(bool& value) noexcept : busy(value) { busy=true; } ~Guard() { busy=false; } };
    static bool equal(Peer a,Peer b) noexcept { return a.endpoint==b.endpoint && a.principal==b.principal; }
    static bool same(const zarc_request& a,const zarc_request& b) noexcept {
        return a.major==b.major && a.method==b.method && a.value==b.value && a.reserved==b.reserved &&
            a.session==b.session && a.id==b.id && a.valid_until_ms==b.valid_until_ms && a.principal==b.principal;
    }
    static zarc_result result(LinkSession::Status s) noexcept {
        using S=LinkSession::Status;
        switch(s) {
        case S::ok: return ZARC_OK; case S::invalid: return ZARC_INVALID;
        case S::unavailable: return ZARC_UNAVAILABLE; case S::busy: return ZARC_FULL;
        case S::conflict: return ZARC_CONFLICT; case S::unknown: return ZARC_UNKNOWN;
        }
        return ZARC_INVALID;
    }
    void clear_peer() noexcept { peer_={}; wire_session_=0; count_=0; }
    bool tick_clock() noexcept {
        if (!clock_) return false;
        now_=clock_(context_);
        if (session_.tick(now_)!=LinkSession::Status::ok) { session_.close(); clear_peer(); return false; }
        if (!session_.available()) clear_peer();
        return true;
    }
    bool bound(Peer peer,std::uint64_t epoch) const noexcept {
        return session_.available() && equal(peer,peer_) && epoch==session_.epoch();
    }
    zarc_result check_peer(Peer peer,std::uint64_t epoch) noexcept {
        if (busy_) return ZARC_CONFLICT;
        if (!bound(peer,epoch)) return ZARC_DENIED;
        if (!tick_clock() || !bound(peer,epoch)) return ZARC_UNAVAILABLE;
        return ZARC_OK;
    }
    void retain(const zarc_request& request,zarc_result outcome) noexcept {
        if (count_==retention_) {
            for (std::size_t i=1;i<count_;++i) retained_[i-1]=retained_[i];
            --count_;
        }
        retained_[count_++]={request,outcome};
    }
public:
    RequestLink(LinkSession::Config config,LinkSession::Version local,void* context,Clock clock,Policy policy,Handler handler) noexcept
        : session_(config,local),version_(local),retention_(config.retained),context_(context),clock_(clock),policy_(policy),handler_(handler) {}
    RequestLink(const RequestLink&)=delete;
    RequestLink& operator=(const RequestLink&)=delete;
    bool configured() const noexcept { return session_.configured() && version_.major==1 && clock_ && policy_ && handler_; }
    zarc_result connect(Peer trusted,LinkSession::Version peer,std::uint32_t wire_session) noexcept {
        if (busy_) return ZARC_CONFLICT;
        if (!configured() || !trusted.endpoint || !trusted.principal || !wire_session || wire_session<=last_session_) return ZARC_INVALID;
        if (peer.major!=version_.major || peer.low>peer.high || peer.low>version_.high || version_.low>peer.high) return ZARC_INCOMPATIBLE;
        if (!tick_clock()) return ZARC_UNAVAILABLE;
        zarc_result state=result(session_.connect(peer,now_));
        if (state==ZARC_OK) { clear_peer(); peer_=trusted; last_session_=wire_session_=wire_session; }
        return state;
    }
    std::uint64_t epoch() const noexcept { return session_.epoch(); }
    std::uint16_t minor() const noexcept { return session_.minor(); }
    zarc_result tick() noexcept {
        if (busy_) return ZARC_CONFLICT;
        return tick_clock() && session_.available()?ZARC_OK:ZARC_UNAVAILABLE;
    }
    zarc_result heartbeat(Peer peer,std::uint64_t epoch) noexcept {
        zarc_result s=check_peer(peer,epoch);
        return s==ZARC_OK?result(session_.heartbeat(epoch,now_)):s;
    }
    zarc_result disconnect(Peer peer,std::uint64_t epoch) noexcept {
        if (busy_) return ZARC_CONFLICT;
        if (!bound(peer,epoch)) return ZARC_DENIED;
        session_.close(); clear_peer(); return ZARC_OK;
    }
    Receipt request(Peer peer,std::uint64_t epoch,const std::uint8_t* bytes,std::size_t size) noexcept {
        Receipt receipt;
        receipt.admission=check_peer(peer,epoch);
        if (receipt.admission!=ZARC_OK) return receipt;
        Guard guard(busy_);
        zarc_request r{}; receipt.admission=zarc_decode(bytes,size,&r);
        if (receipt.admission!=ZARC_OK) return receipt;
        if (r.session!=wire_session_) { receipt.admission=ZARC_UNAVAILABLE; return receipt; }
        if (r.principal!=peer_.principal || !policy_(context_,r)) { receipt.admission=ZARC_DENIED; return receipt; }
        if (!tick_clock() || !bound(peer,epoch)) { receipt.admission=ZARC_UNAVAILABLE; return receipt; }
        if (now_>r.valid_until_ms) { receipt.admission=ZARC_EXPIRED; return receipt; }
        for (std::size_t i=0;i<count_;++i) if (retained_[i].request.id==r.id) {
            if (!same(retained_[i].request,r)) { receipt.admission=ZARC_CONFLICT; return receipt; }
            LinkSession::Outcome known{};
            if (session_.outcome(epoch,r.id,known)!=LinkSession::Status::ok || known.value!=static_cast<std::uint32_t>(retained_[i].result)) {
                receipt.admission=ZARC_UNKNOWN; return receipt;
            }
            receipt.repeat=receipt.completion_known=true; receipt.completion=Completion::known; receipt.handler_result=retained_[i].result; return receipt;
        }
        receipt.admission=result(session_.submit(epoch,r.id));
        if (receipt.admission==ZARC_CONFLICT) receipt.admission=ZARC_UNKNOWN; // older/evicted identity
        if (receipt.admission!=ZARC_OK) return receipt;
        const auto actual=handler_(context_,r);
        // Admission remains recorded even when the handler outcome is ambiguous.
        if (!tick_clock() || !bound(peer,epoch)) receipt.completion=Completion::link_lost;
        else if (now_>r.valid_until_ms) receipt.completion=Completion::deadline;
        else if (static_cast<unsigned>(actual)>=ZARC_UNKNOWN) receipt.completion=Completion::handler_unknown;
        if (receipt.completion!=Completion::not_admitted) {
            session_.cancel_at(epoch,r.id,now_); return receipt;
        }
        if (session_.complete(epoch,{r.id,static_cast<std::uint32_t>(actual)})!=LinkSession::Status::ok) {
            receipt.completion=Completion::retention_failed; return receipt;
        }
        retain(r,actual); receipt.completion_known=true; receipt.completion=Completion::known; receipt.handler_result=actual; return receipt;
    }
    zarc_result begin_snapshot(Peer peer,std::uint64_t epoch) noexcept {
        zarc_result s=check_peer(peer,epoch); return s==ZARC_OK?result(session_.begin_snapshot(epoch)):s;
    }
    zarc_result event(Peer peer,std::uint64_t epoch,LinkSession::Event e) noexcept {
        zarc_result s=check_peer(peer,epoch); return s==ZARC_OK?result(session_.event(epoch,e)):s;
    }
    zarc_result snapshot(Peer peer,std::uint64_t epoch,LinkSession::Event e) noexcept {
        zarc_result s=check_peer(peer,epoch); return s==ZARC_OK?result(session_.snapshot(epoch,e)):s;
    }
    bool observe(LinkSession::Event& e) noexcept {
        return !busy_ && tick_clock() && session_.observe(e);
    }
};
} // namespace zarc
#endif
