/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_RUNTIME_QEMU_PROVIDER_HPP
#define ZARC_RUNTIME_QEMU_PROVIDER_HPP
#include "zarc/execution_wire.hpp"
#include "zarc/link_session.hpp"
#include "grant_protocol.h"
#include <cerrno>
#include <chrono>
#include <csignal>
#include <poll.h>
#include <sys/socket.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>
#include <string>
#include <thread>
#include <vector>
namespace zarc {
// Linux host; trusted local executable and argv only, no shell. The guest
// acknowledges logical application grants, not QEMU's emulator clock.
struct ProcessBudget {
    // Zero disables the entire profile; otherwise every field must be nonzero.
    std::uint64_t address_bytes{}, stack_bytes{}, cpu_seconds{}, open_files{}, file_bytes{};
    bool enabled() const noexcept { return address_bytes || stack_bytes || cpu_seconds || open_files || file_bytes; }
    bool valid() const noexcept {
        return !enabled() || (address_bytes && stack_bytes && cpu_seconds && open_files>=8 && file_bytes &&
            stack_bytes<=address_bytes && address_bytes<RLIM_INFINITY && file_bytes<RLIM_INFINITY &&
            cpu_seconds<RLIM_INFINITY && open_files<RLIM_INFINITY);
    }
};
enum class ProcessExit { unavailable, clean_exit, nonzero_exit, signaled, other };
struct ProcessUsage {
    std::uint64_t max_rss_kib{}, user_us{}, system_us{};
    int wait_status{};
    bool valid{};
    ProcessExit exit_class() const noexcept {
        if (!valid) return ProcessExit::unavailable;
        if (WIFEXITED(wait_status)) return WEXITSTATUS(wait_status)==0 ?
            ProcessExit::clean_exit : ProcessExit::nonzero_exit;
        if (WIFSIGNALED(wait_status)) return ProcessExit::signaled;
        return ProcessExit::other;
    }
};
class QemuGuest final : public Provider {
    using Clock=std::chrono::steady_clock;
    using Packet=std::array<std::uint8_t,ZARC_QG_PACKET>;
    std::vector<std::string> command_;
    std::vector<char*> argv_;
    std::chrono::milliseconds timeout_;
    ProcessBudget budget_;
    ProcessUsage usage_{};
    pid_t pid_{-1}; int fd_{-1}; std::uint32_t id_{};
    // One synchronous transaction and the last result match the existing
    // guest protocol. No new wire fields or remote identity claims.
    LinkSession link_;
    const Clock::time_point origin_{Clock::now()};
    std::uint64_t transaction_{};
    Message retained_{};
    bool retained_valid_{};
    using LinkStatus=LinkSession::Status;
    std::uint64_t ticks() const noexcept {
        return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-origin_).count());
    }
    void close_link() noexcept { link_.close(); retained_valid_=false; }
    bool live() noexcept {
        if (link_.tick(ticks())!=LinkStatus::ok || !link_.available()) { close_link(); return false; }
        if (fd_<0 || pid_<0) { close_link(); return false; }
        pollfd f{fd_,0,0};
        if (poll(&f,1,0)>0 && (f.revents&(POLLHUP|POLLERR|POLLNVAL))) { close_link(); return false; }
        return true;
    }
    static bool same(const Message& a,const Message& b) noexcept {
        return a.epoch==b.epoch && a.time==b.time && a.sequence==b.sequence &&
            a.source==b.source && a.destination==b.destination && a.value==b.value;
    }
    bool transfer(std::uint8_t* p,std::size_t n,bool write,Clock::time_point end) noexcept {
        while (n) {
            const auto left=std::chrono::duration_cast<std::chrono::milliseconds>(end-Clock::now()).count();
            if (left<=0) return false;
            pollfd f{fd_,static_cast<short>(write?POLLOUT:POLLIN),0};
            const auto ready=poll(&f,1,static_cast<int>(left));
            if (ready<0 && errno==EINTR) continue;
            if (ready<=0) return false;
            const auto got=write?send(fd_,p,n,MSG_NOSIGNAL|MSG_DONTWAIT):recv(fd_,p,n,MSG_DONTWAIT);
            if (got<0 && (errno==EINTR || errno==EAGAIN || errno==EWOULDBLOCK)) continue;
            if (got<=0) return false;
            p+=got; n-=static_cast<std::size_t>(got);
        }
        return true;
    }
    // Bind all request and result state to the actual spawned child's socket.
    // A reply only refreshes liveness after an exact protocol or explicit
    // rejection response; uncertain I/O closes the session without an outcome.
    template<class Validate> bool exchange(Packet request,Validate validate,
        Clock::time_point deadline=Clock::time_point::max()) noexcept {
        if (!live() || transaction_==UINT64_MAX) { close_link(); return false; }
        const auto epoch=link_.epoch(), id=++transaction_;
        if (link_.submit(epoch,id)!=LinkStatus::ok) { close_link(); return false; }
        const auto local_end=Clock::now()+timeout_;
        const auto end=deadline<local_end?deadline:local_end;
        Packet reply{};
        if (!transfer(request.data(),request.size(),true,end) ||
            !transfer(reply.data(),reply.size(),false,end)) { close_link(); return false; }
        const bool ok=validate(reply);
        const bool refusal=reply[0]=='E' && [&]{
            for (std::size_t i=1;i<reply.size();++i) if (reply[i]) return false;
            return true;
        }();
        if (!ok && !refusal) { close_link(); return false; }
        const auto now=ticks();
        if (link_.heartbeat(epoch,now)!=LinkStatus::ok ||
            link_.complete(epoch,{id,ok?1u:0u})!=LinkStatus::ok) { close_link(); return false; }
        return ok;
    }
    bool echo(Packet request,Clock::time_point deadline=Clock::time_point::max()) noexcept {
        return exchange(request,[&](const Packet& reply){return reply==request;},deadline);
    }
    static Packet number(std::uint8_t op,std::uint64_t value,unsigned n) noexcept {
        Packet p{}; p[0]=op; for (unsigned i=0;i<n;++i) p[i+1]=static_cast<std::uint8_t>(value>>(8*i)); return p;
    }
    bool apply_budget() noexcept {
        const auto limit=[&](enum __rlimit_resource resource,std::uint64_t amount) {
            const struct rlimit value{static_cast<rlim_t>(amount),static_cast<rlim_t>(amount)};
            return prlimit(pid_,resource,&value,nullptr)==0;
        };
        if (!limit(RLIMIT_CORE,0)) return false;
        return !budget_.enabled() || (limit(RLIMIT_AS,budget_.address_bytes) &&
            limit(RLIMIT_STACK,budget_.stack_bytes) && limit(RLIMIT_CPU,budget_.cpu_seconds) &&
            limit(RLIMIT_NOFILE,budget_.open_files) && limit(RLIMIT_FSIZE,budget_.file_bytes));
    }
    bool reap(std::chrono::milliseconds wait) noexcept {
        const auto end=Clock::now()+wait;
        do {
            int status=0; struct rusage usage{};
            const auto p=wait4(pid_,&status,WNOHANG,&usage);
            if (p==pid_) {
                const auto us=[](const timeval& t) { return std::uint64_t(t.tv_sec)*1000000+std::uint64_t(t.tv_usec); };
                usage_={static_cast<std::uint64_t>(usage.ru_maxrss),us(usage.ru_utime),us(usage.ru_stime),status,true};
                pid_=-1; return true;
            }
            if (p<0 && errno==ECHILD) { pid_=-1; return false; }
            if (p<0 && errno!=EINTR) return false;
            std::this_thread::sleep_for(std::chrono::milliseconds(5));
        } while (Clock::now()<end);
        return false;
    }
    bool terminate() noexcept {
        close_link();
        if (fd_>=0) { close(fd_); fd_=-1; }
        if (pid_<0) return true;
        if (reap(std::chrono::milliseconds(25))) return true;
        if (pid_<0) return false;
        kill(pid_,SIGTERM);
        if (reap(std::chrono::milliseconds(250))) return true;
        if (pid_<0) return false;
        kill(pid_,SIGKILL); return reap(std::chrono::milliseconds(250));
    }
public:
    explicit QemuGuest(std::vector<std::string> command,std::chrono::milliseconds timeout=std::chrono::seconds(2),
                       ProcessBudget budget={},std::uint64_t idle_timeout_ms=UINT64_MAX)
        : command_(std::move(command)),timeout_(timeout),budget_(budget),
          link_({1,1,1,timeout.count()>0?static_cast<std::uint64_t>(timeout.count()):0,idle_timeout_ms},{1,0,0}) {
        for (auto& arg:command_) argv_.push_back(arg.data());
        argv_.push_back(nullptr);
    }
    std::uint32_t capabilities() const noexcept override { return cap_all; }
    // Inspect only after runtime shutdown or from its serialized owner thread.
    ProcessUsage usage() const noexcept { return usage_; }
    bool link_available() noexcept { return live(); }
    std::uint64_t link_epoch() const noexcept { return link_.epoch(); }
    std::uint64_t last_transaction() const noexcept { return transaction_; }
    LinkStatus transaction_outcome(std::uint64_t epoch,std::uint64_t id,LinkSession::Outcome& out) noexcept {
        if (!live()) return LinkStatus::unavailable;
        return link_.outcome(epoch,id,out);
    }
    QemuGuest(const QemuGuest&)=delete;
    QemuGuest& operator=(const QemuGuest&)=delete;
    ~QemuGuest() override { terminate(); }
    static std::vector<std::string> cortex_m3(const std::string& binary,const std::string& elf) {
        return {binary,"-cpu","cortex-m3","-machine","lm3s6965evb","-vga","none","-nographic",
                "-monitor","none","-serial","stdio","-nic","none","-kernel",elf};
    }
    // Selected M-mode QEMU virt configurations match the pinned Zephyr
    // v4.2.0 qemu_riscv32 and qemu_riscv64 board flags.
    static std::vector<std::string> riscv(const std::string& binary,const std::string& elf,bool rv64) {
        return {binary,"-cpu",rv64?"riscv64":"riscv32","-machine","virt","-bios","none",
                "-m","256","-nographic","-monitor","none","-serial","stdio","-nic","none","-kernel",elf};
    }
    bool configure(std::uint32_t id,std::uint64_t resources) noexcept override {
        if (!id || !resources || pid_>=0 || fd_>=0 || command_.empty() || command_[0].empty() || command_[0][0]!='/' ||
            timeout_.count()<=0 || timeout_.count()>30000 || !budget_.valid() || !link_.configured()) return false;
        id_=id; return true;
    }
    bool initialize() noexcept override {
        if (!id_ || pid_>=0 || fd_>=0) return false;
        const auto deadline=Clock::now()+timeout_;
        int sockets[2];
        if (socketpair(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0,sockets)) return false;
        // Avoid dup2(old,old) retaining CLOEXEC when a caller closed stdio.
        if (sockets[0]<3 || sockets[1]<3) { close(sockets[0]); close(sockets[1]); return false; }
        const auto child=fork();
        if (child==0) {
            close(sockets[0]);
            if (dup2(sockets[1],STDIN_FILENO)<0 || dup2(sockets[1],STDOUT_FILENO)<0) _exit(126);
            close(sockets[1]);
            // Trusted child blocks before exec until parent admits its OS limits.
            char permit=0; ssize_t n;
            do { n=read(STDIN_FILENO,&permit,1); } while (n<0 && errno==EINTR);
            if (n!=1 || permit!='A') _exit(126);
            execv(argv_[0],argv_.data()); _exit(127);
        }
        close(sockets[1]);
        if (child<0) { close(sockets[0]); return false; }
        pid_=child; fd_=sockets[0]; usage_={};
        std::uint8_t permit='A';
        if (!apply_budget() || !transfer(&permit,1,true,deadline)) {
            terminate(); return false;
        }
        std::array<std::uint8_t,4> ready{};
        if (!transfer(ready.data(),ready.size(),false,deadline) ||
            ready!=std::array<std::uint8_t,4>{'Z','Q','G','1'} ||
            link_.connect({1,0,0},ticks())!=LinkStatus::ok) {
            terminate(); return false;
        }
        transaction_=0; retained_valid_=false;
        if (!echo(number('C',id_,4),deadline)) { terminate(); return false; }
        return true;
    }
    bool step(std::uint64_t target) noexcept override {
        if (echo(number('G',target,8))) return true;
        retained_valid_=false; return false;
    }
    bool receive(const Message& m) noexcept override {
        if (!live() || m.destination!=id_) return false;
        // Retry only the last exact confirmed intent. Older application IDs
        // are not globally ordered by arrival: the scheduler orders by time.
        if (retained_valid_ && m.epoch==retained_.epoch && m.source==retained_.source && m.sequence==retained_.sequence)
            return same(m,retained_);
        Packet p{},request{}; p[0]='M'; request[0]='O';
        if (!encode_message(m,p.data()+1,ZARC_QG_PAYLOAD)) return false;
        retained_valid_=false;
        const auto epoch=link_.epoch();
        if (link_.begin_snapshot(epoch)!=LinkStatus::ok || !echo(p)) return false;
        p[0]='O';
        if (!exchange(request,[&](const Packet& reply){return p==reply;})) return false;
        // O is an actual readback of the guest's retained value. Transaction
        // generation is local observation identity, not a wire event cursor.
        if (link_.snapshot(epoch,{transaction_,m.value})!=LinkStatus::ok) { close_link(); return false; }
        retained_=m; retained_valid_=true; return true;
    }
    bool observe_transformed(const Message& input,std::uint32_t& value) noexcept {
        LinkSession::Event observed{};
        if (!live() || !retained_valid_ || !same(input,retained_) || !link_.observe(observed) || observed.value!=input.value) return false;
        Packet request{}; request[0]='T'; Message output{};
        if (!exchange(request,[&](const Packet& reply){
            return reply[0]=='T' && decode_message(reply.data()+1,ZARC_QG_PAYLOAD,output) &&
                output.epoch==input.epoch && output.time==input.time && output.sequence==input.sequence &&
                output.source==input.source && output.destination==input.destination;
        })) { retained_valid_=false; return false; }
        value=output.value; return true;
    }
    bool reset() noexcept override { return shutdown() && initialize(); }
    bool shutdown() noexcept override {
        if (pid_<0) return true;
        // Even after uncertain link state, a bounded best-effort stop is
        // allowed solely on the owned socket; it never creates an outcome.
        bool acknowledged=false;
        if (link_.available()) acknowledged=echo(number('S',0,8));
        else if (fd_>=0) {
            auto request=number('S',0,8); Packet reply{}; const auto end=Clock::now()+timeout_;
            acknowledged=transfer(request.data(),request.size(),true,end) &&
                transfer(reply.data(),reply.size(),false,end) && reply==request;
        }
        // Protocol acknowledgement and OS exit classification are distinct.
        // An emulator may require host termination after the guest stops;
        // a product-specific exit admission policy is not implied here.
        const bool stopped=terminate(); return acknowledged && stopped;
    }
};
} // namespace zarc
#endif
