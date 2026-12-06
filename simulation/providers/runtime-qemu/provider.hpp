/* SPDX-License-Identifier: MIT */
#ifndef ZARC_RUNTIME_QEMU_PROVIDER_HPP
#define ZARC_RUNTIME_QEMU_PROVIDER_HPP
#include "zarc/execution_wire.hpp"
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
struct ProcessUsage {
    std::uint64_t max_rss_kib{}, user_us{}, system_us{};
    int wait_status{};
    bool valid{};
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
    bool exchange(Packet request,Packet& reply) noexcept {
        const auto end=Clock::now()+timeout_;
        return fd_>=0 && transfer(request.data(),request.size(),true,end) &&
               transfer(reply.data(),reply.size(),false,end);
    }
    bool echo(Packet request) noexcept { Packet reply{}; return exchange(request,reply) && reply==request; }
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
                       ProcessBudget budget={})
        : command_(std::move(command)),timeout_(timeout),budget_(budget) {
        for (auto& arg:command_) argv_.push_back(arg.data());
        argv_.push_back(nullptr);
    }
    std::uint32_t capabilities() const noexcept override { return cap_all; }
    // Inspect only after runtime shutdown or from its serialized owner thread.
    ProcessUsage usage() const noexcept { return usage_; }
    QemuGuest(const QemuGuest&)=delete;
    QemuGuest& operator=(const QemuGuest&)=delete;
    ~QemuGuest() override { terminate(); }
    static std::vector<std::string> cortex_m3(const std::string& binary,const std::string& elf) {
        return {binary,"-cpu","cortex-m3","-machine","lm3s6965evb","-vga","none","-nographic",
                "-monitor","none","-serial","stdio","-nic","none","-kernel",elf};
    }
    bool configure(std::uint32_t id,std::uint64_t resources) noexcept override {
        if (!id || !resources || pid_>=0 || command_.empty() || command_[0].empty() || command_[0][0]!='/' ||
            timeout_.count()<=0 || timeout_.count()>30000 || !budget_.valid()) return false;
        id_=id; return true;
    }
    bool initialize() noexcept override {
        if (!id_ || pid_>=0) return false;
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
        if (!apply_budget() || !transfer(&permit,1,true,Clock::now()+timeout_)) {
            terminate(); return false;
        }
        std::array<std::uint8_t,4> ready{};
        if (!transfer(ready.data(),ready.size(),false,Clock::now()+timeout_) ||
            ready!=std::array<std::uint8_t,4>{'Z','Q','G','1'} || !echo(number('C',id_,4))) {
            terminate(); return false;
        }
        return true;
    }
    bool step(std::uint64_t target) noexcept override { return echo(number('G',target,8)); }
    bool receive(const Message& m) noexcept override {
        Packet p{},request{},reply{}; p[0]='M'; request[0]='O';
        if (!encode_message(m,p.data()+1,ZARC_QG_PAYLOAD) || !echo(p) || !exchange(request,reply)) return false;
        p[0]='O'; return p==reply;
    }
    bool observe_transformed(const Message& input,std::uint32_t& value) noexcept {
        Packet request{},reply{}; request[0]='T'; Message output{};
        if (!exchange(request,reply) || reply[0]!='T' ||
            !decode_message(reply.data()+1,ZARC_QG_PAYLOAD,output) ||
            output.epoch!=input.epoch || output.time!=input.time || output.sequence!=input.sequence ||
            output.source!=input.source || output.destination!=input.destination) return false;
        value=output.value; return true;
    }
    bool reset() noexcept override { return shutdown() && initialize(); }
    bool shutdown() noexcept override {
        if (pid_<0) return true;
        const bool acknowledged=echo(number('S',0,8));
        const bool stopped=terminate(); return acknowledged && stopped;
    }
};
} // namespace zarc
#endif
