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
#include <sys/wait.h>
#include <unistd.h>
#include <string>
#include <thread>
#include <vector>
namespace zarc {
// Linux host; trusted local executable and argv only, no shell. The guest
// acknowledges logical application grants, not QEMU's emulator clock.
class QemuGuest final : public Provider {
    using Clock=std::chrono::steady_clock;
    using Packet=std::array<std::uint8_t,ZARC_QG_PACKET>;
    std::vector<std::string> command_;
    std::vector<char*> argv_;
    std::chrono::milliseconds timeout_;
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
    bool reap(std::chrono::milliseconds wait) noexcept {
        const auto end=Clock::now()+wait;
        do {
            const auto p=waitpid(pid_,nullptr,WNOHANG);
            if (p==pid_) { pid_=-1; return true; }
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
    explicit QemuGuest(std::vector<std::string> command,std::chrono::milliseconds timeout=std::chrono::seconds(2))
        : command_(std::move(command)),timeout_(timeout) {
        for (auto& arg:command_) argv_.push_back(arg.data());
        argv_.push_back(nullptr);
    }
    QemuGuest(const QemuGuest&)=delete;
    QemuGuest& operator=(const QemuGuest&)=delete;
    ~QemuGuest() override { terminate(); }
    static std::vector<std::string> cortex_m3(const std::string& binary,const std::string& elf) {
        return {binary,"-cpu","cortex-m3","-machine","lm3s6965evb","-vga","none","-nographic",
                "-monitor","none","-serial","stdio","-nic","none","-kernel",elf};
    }
    bool configure(std::uint32_t id,std::uint64_t resources) noexcept override {
        if (!id || !resources || pid_>=0 || command_.empty() || command_[0].empty() || command_[0][0]!='/' ||
            timeout_.count()<=0 || timeout_.count()>30000) return false;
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
            close(sockets[1]); execv(argv_[0],argv_.data()); _exit(127);
        }
        close(sockets[1]);
        if (child<0) { close(sockets[0]); return false; }
        pid_=child; fd_=sockets[0];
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
    bool reset() noexcept override { return shutdown() && initialize(); }
    bool shutdown() noexcept override {
        if (pid_<0) return true;
        const bool acknowledged=echo(number('S',0,8));
        const bool stopped=terminate(); return acknowledged && stopped;
    }
};
} // namespace zarc
#endif
