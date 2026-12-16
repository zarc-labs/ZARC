/* SPDX-License-Identifier: Apache-2.0 */
// Private host PTY fixture. File descriptors are inherited; no device discovery.
#include "zarc/request_link.hpp"
#include <cerrno>
#include <chrono>
#include <poll.h>
#include <fcntl.h>
#include <unistd.h>

namespace {
using Clock = std::chrono::steady_clock;
struct Fixture { Clock::time_point start=Clock::now(); std::uint8_t value=0; };
std::uint32_t clock_ms(void* context) noexcept {
    const auto& f=*static_cast<Fixture*>(context);
    return static_cast<std::uint32_t>(std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-f.start).count());
}
bool policy(void*,const zarc_request& r) noexcept { return r.method==1 && r.value<=100; }
zarc_result handle(void* context,const zarc_request& r) noexcept {
    static_cast<Fixture*>(context)->value=r.value;
    return ZARC_OK;
}
bool transfer(int fd,std::uint8_t* bytes,std::size_t n,bool writing,Clock::time_point end) {
    std::size_t done=0;
    while(done<n) {
        const auto remaining=std::chrono::duration_cast<std::chrono::milliseconds>(end-Clock::now()).count();
        if(remaining<=0) return false;
        pollfd p{fd,static_cast<short>(writing?POLLOUT:POLLIN),0};
        const int ready=poll(&p,1,static_cast<int>(remaining));
        if(ready<0 && errno==EINTR) continue;
        if(ready<=0 || !(p.revents&p.events)) return false;
        const auto count=writing?write(fd,bytes+done,n-done):read(fd,bytes+done,n-done);
        if(count<0 && (errno==EINTR || errno==EAGAIN)) continue;
        if(count<=0) return false;
        done+=static_cast<std::size_t>(count);
    }
    return true;
}
}
int main() {
    if(!isatty(STDIN_FILENO)||!isatty(STDOUT_FILENO)) return 1;
    // Isolated fixture descriptors are owned for this process lifetime.
    for (int fd : {STDIN_FILENO,STDOUT_FILENO}) {
        const int flags=fcntl(fd,F_GETFL);
        if (flags<0 || fcntl(fd,F_SETFL,flags|O_NONBLOCK)<0) return 1;
    }
    Fixture f;
    zarc::RequestLink link({1,4,1,2000,10000},{1,0,0},&f,clock_ms,policy,handle);
    const zarc::RequestLink::Peer peer{1,11}; // trusted local synthetic allocation
    if(link.connect(peer,{1,0,0},7)!=ZARC_OK) return 2;
    for(unsigned i=0;i<5;++i) {
        const auto deadline=Clock::now()+std::chrono::seconds(2);
        std::uint8_t header[4]{};
        if(!transfer(STDIN_FILENO,header,sizeof header,false,deadline)) return 3;
        if(header[0]||header[1]||header[2]||header[3]!=ZARC_WIRE_SIZE) return 4;
        std::uint8_t request[ZARC_WIRE_SIZE]{};
        if(!transfer(STDIN_FILENO,request,sizeof request,false,deadline)) return 5;
        auto r=link.request(peer,link.epoch(),request,sizeof request);
        std::uint8_t response[]{0,0,0,5,static_cast<std::uint8_t>(r.admission),
            static_cast<std::uint8_t>(r.repeat),static_cast<std::uint8_t>(r.completion_known),
            static_cast<std::uint8_t>(r.handler_result),f.value};
        if(!transfer(STDOUT_FILENO,response,sizeof response,true,deadline)) return 6;
    }
    return link.disconnect(peer,link.epoch())==ZARC_OK?0:7;
}
