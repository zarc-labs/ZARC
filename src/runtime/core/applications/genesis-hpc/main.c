/* SPDX-License-Identifier: Apache-2.0 */
/* Isolated Linux guest: five actual virtual zones; only benign LED commands.
 * Wall-clock polling is not a deterministic cross-provider grant mechanism. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <net/if.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#include "protocol.h"

static int address(int fd,unsigned long request,const char *ip)
{
    struct ifreq r={0};
    strcpy(r.ifr_name,"eth0");
    struct sockaddr_in addr={.sin_family=AF_INET};
    if (inet_pton(AF_INET,ip,&addr.sin_addr)!=1) return -1;
    memcpy(&r.ifr_addr,&addr,sizeof addr);
    return ioctl(fd,request,&r);
}
static int configure(int fd)
{
    struct ifreq r={0};
    strcpy(r.ifr_name,"eth0");
    if (address(fd,SIOCSIFADDR,"192.0.2.10")||
        address(fd,SIOCSIFNETMASK,"255.255.255.0")||
        ioctl(fd,SIOCGIFFLAGS,&r)) return -1;
    r.ifr_flags|=IFF_UP;
    return ioctl(fd,SIOCSIFFLAGS,&r);
}
static bool exchange(int fd, uint8_t kind, uint8_t zone, uint8_t value,
                     uint32_t sequence, uint8_t expected, uint8_t *received)
{
    struct sockaddr_in target={.sin_family=AF_INET,.sin_port=htons(GENESIS_ZONE_PORT)};
    target.sin_addr.s_addr=htonl(0xc0000200u+10u+zone);
    struct genesis_frame f={kind,zone,value,sequence};
    uint8_t raw[GENESIS_BYTES+1];
    if (!genesis_encode(raw,&f)||
        sendto(fd,raw,GENESIS_BYTES,0,(struct sockaddr *)&target,sizeof target)!=GENESIS_BYTES)
        return false;
    for (unsigned attempt=0;attempt<5;++attempt) {
        struct sockaddr_in peer={0};
        socklen_t length=sizeof peer;
        ssize_t n=recvfrom(fd,raw,sizeof raw,0,(struct sockaddr *)&peer,&length);
        if (n<0) { if (errno==EINTR) continue; return false; }
        if (length!=sizeof peer||peer.sin_addr.s_addr!=target.sin_addr.s_addr||
            peer.sin_port!=target.sin_port||!genesis_decode(raw,(size_t)n,&f)||
            f.kind!=expected||f.zone!=zone||f.sequence!=sequence) continue;
        *received=f.value;
        return true;
    }
    return false;
}
int main(void)
{
    setvbuf(stdout,NULL,_IOLBF,0);
    int fd=socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);
    if (fd<0) return 1;
    struct sockaddr_in local={.sin_family=AF_INET,.sin_port=htons(GENESIS_HPC_PORT)};
    struct timeval timeout={.tv_sec=0,.tv_usec=200000};
    bool configured=false;
    const struct timespec retry={.tv_sec=0,.tv_nsec=100000000};
    for (unsigned i=0;i<100;++i) {
        if (configure(fd)==0) { configured=true; break; }
        nanosleep(&retry,NULL);
    }
    if (!configured||inet_pton(AF_INET,"192.0.2.10",&local.sin_addr)!=1||
        setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof timeout)||
        bind(fd,(struct sockaddr *)&local,sizeof local)) { close(fd); return 1; }
    printf("ZARC-GENESIS-HPC READY zones=5\n");
    for (uint32_t sequence=1;sequence!=UINT32_MAX;++sequence) {
        uint8_t value[GENESIS_ZONES]={0};
        bool valid[GENESIS_ZONES]={false};
        bool complete=true;
        for (uint8_t z=1;z<=GENESIS_ZONES;++z) {
            valid[z-1]=exchange(fd,GENESIS_SAMPLE,z,0,sequence,GENESIS_VALUE,&value[z-1]);
            complete=complete&&valid[z-1];
            if (valid[z-1])
                printf("ZARC-GENESIS-HPC SAMPLE seq=%u zone=%u value=%u\n",sequence,z,value[z-1]);
            else
                printf("ZARC-GENESIS-HPC UNAVAILABLE seq=%u zone=%u\n",sequence,z);
        }
        /* Only the harmless cabin LED is a combined warning indicator.
         * Missing input forces zero, and unavailable peers get no command. */
        const bool warning=complete&&(value[0]||value[1]);
        for (uint8_t z=1;z<=GENESIS_ZONES;++z) {
            if (!valid[z-1]) continue;
            uint8_t command=complete?(z==5?(uint8_t)warning:value[z-1]):0, ack=0;
            bool matched=exchange(fd,GENESIS_LED,z,command,sequence,GENESIS_ACK,&ack)&&ack==command;
            printf("ZARC-GENESIS-HPC %s seq=%u zone=%u led=%u\n",
                   matched?"ACK":"NO_ACK",sequence,z,command);
        }
        printf("ZARC-GENESIS-HPC ROUND seq=%u complete=%u warning=%u\n",
               sequence,(unsigned)complete,(unsigned)warning);
        nanosleep(&retry,NULL);
    }
    close(fd);
    return 0;
}
