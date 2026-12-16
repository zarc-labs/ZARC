/* SPDX-License-Identifier: Apache-2.0 */
// Private shared-memory host fixture, no PCIe BAR, DMA or hardware access.
#include "zarc/request_link.hpp"
#include <cerrno>
#include <charconv>
#include <chrono>
#include <climits>
#include <cstring>
#include <poll.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace {
constexpr std::size_t region_size=64;
constexpr std::size_t reply_offset=32;
using Clock=std::chrono::steady_clock;
struct Fixture { Clock::time_point start=Clock::now(); std::uint8_t value=0; };
std::uint32_t tick(void* p) noexcept {
    const auto& f=*static_cast<Fixture*>(p);
    return static_cast<std::uint32_t>(std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-f.start).count());
}
bool policy(void*,const zarc_request& r) noexcept { return r.method==1 && r.value<=100; }
zarc_result handle(void* p,const zarc_request& r) noexcept {
    static_cast<Fixture*>(p)->value=r.value; return ZARC_OK;
}
bool number(const char* raw,std::uint32_t& value) {
    auto result=std::from_chars(raw,raw+std::strlen(raw),value);
    return result.ec==std::errc{} && *result.ptr=='\0';
}
std::uint32_t get(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0])|(static_cast<std::uint32_t>(p[1])<<8)|
        (static_cast<std::uint32_t>(p[2])<<16)|(static_cast<std::uint32_t>(p[3])<<24);
}
void put(std::uint8_t* p,std::uint32_t n) {
    for(unsigned i=0;i<4;i++) p[i]=static_cast<std::uint8_t>(n>>(i*8u));
}
bool notify(int fd,bool writing,std::uint8_t& value) {
    const auto deadline=Clock::now()+std::chrono::seconds(2);
    for(;;) {
        const auto remaining=std::chrono::duration_cast<std::chrono::milliseconds>(deadline-Clock::now()).count();
        if(remaining<=0) return false;
        pollfd p{fd,static_cast<short>(writing?POLLOUT:POLLIN),0};
        const int ready=poll(&p,1,static_cast<int>(remaining));
        if(ready<0 && errno==EINTR) continue;
        if(ready<=0 || !(p.revents&p.events)) return false;
        const auto n=writing?write(fd,&value,1):read(fd,&value,1);
        if(n<0 && (errno==EINTR || errno==EAGAIN)) continue;
        return n==1;
    }
}
int run(std::uint8_t* memory,int request_fd,int reply_fd,std::uint32_t generation,std::uint32_t count) {
    Fixture f;
    const zarc::RequestLink::Peer peer{1,11}; // trusted local synthetic allocation
    zarc::RequestLink link({1,4,1,2000,15000},{1,0,0},&f,tick,policy,handle);
    if(link.connect(peer,{1,0,0},generation)!=ZARC_OK) return 3;
    for(std::uint32_t seq=1;seq<=count;seq++) {
        std::uint8_t notification=0;
        if(!notify(request_fd,false,notification)||notification!='R') return 4;
        // The parent owns the request slot until notification; no concurrent
        // access is allowed. Copy before validation; reply ownership transfers
        // only after the acknowledgement. No retry after an ambiguous timeout.
        std::uint8_t request[8+ZARC_WIRE_SIZE]{};
        std::memcpy(request,memory,sizeof request);
        zarc::RequestLink::Receipt receipt;
        if(get(request)!=generation) receipt.admission=ZARC_UNAVAILABLE;
        else if(get(request+4)!=seq) receipt.admission=ZARC_CONFLICT;
        else receipt=link.request(peer,link.epoch(),request+8,ZARC_WIRE_SIZE);
        std::uint8_t response[13]{};
        put(response,generation);put(response+4,seq);
        response[8]=static_cast<std::uint8_t>(receipt.admission);
        response[9]=static_cast<std::uint8_t>(receipt.repeat);
        response[10]=static_cast<std::uint8_t>(receipt.completion_known);
        response[11]=static_cast<std::uint8_t>(receipt.handler_result);
        response[12]=f.value;
        std::memcpy(memory+reply_offset,response,sizeof response);
        notification='A';
        if(!notify(reply_fd,true,notification)) return 5;
    }
    return link.disconnect(peer,link.epoch())==ZARC_OK?0:6;
}
}
int main(int argc,char** argv) {
    if(argc!=6) return 1;
    std::uint32_t input[5]{};
    for(unsigned i=0;i<5;i++) if(!number(argv[i+1],input[i])) return 1;
    if(input[0]>INT_MAX||input[1]>INT_MAX||input[2]>INT_MAX||
       input[0]==input[1]||input[0]==input[2]||input[1]==input[2]||
       !input[3]||!input[4]||input[4]>8) return 1;
    const int fd=static_cast<int>(input[0]), request=static_cast<int>(input[1]), reply=static_cast<int>(input[2]);
    struct stat s{},a{},b{};
    if(fstat(fd,&s)||!S_ISREG(s.st_mode)||s.st_size!=static_cast<off_t>(region_size)||
       fstat(request,&a)||!S_ISFIFO(a.st_mode)||fstat(reply,&b)||!S_ISFIFO(b.st_mode)) return 2;
    // Parent provides private fixture pipes; bound I/O independently of poll.
    for (int pipe_fd : {request,reply}) {
        const int flags=fcntl(pipe_fd,F_GETFL);
        if (flags<0 || fcntl(pipe_fd,F_SETFL,flags|O_NONBLOCK)<0) return 2;
    }
    void* raw=mmap(nullptr,region_size,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if(raw==MAP_FAILED) return 2;
    const int result=run(static_cast<std::uint8_t*>(raw),request,reply,input[3],input[4]);
    return munmap(raw,region_size)?7:result;
}
