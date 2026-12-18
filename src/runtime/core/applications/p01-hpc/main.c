/* SPDX-License-Identifier: Apache-2.0 */
/* Linux ARM64 application. Read-only telemetry processing and acknowledgement.
 * No actuation, authenticated identity, or cross-provider time authority. */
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
#include "grant.h"
#include "zarc/native_queue.h"
#include "zarc/diagnostic_file.h"
#include "zarc/diagnostic_session.h"
/* Build-selected isolated fixture profile. Defaults preserve the reference
 * campaign. These values are not product allocations or network authority. */
#ifndef P01_HPC_DEADLINE_MS
#define P01_HPC_DEADLINE_MS 1000u
#endif
#ifndef P01_HPC_QUEUE_ITEMS
#define P01_HPC_QUEUE_ITEMS 4u
#endif
#ifndef P01_HPC_INTERFACE
#define P01_HPC_INTERFACE "eth0"
#endif
#ifndef P01_HPC_LOCAL_IP
#define P01_HPC_LOCAL_IP "192.0.2.10"
#endif
#ifndef P01_HPC_NETMASK
#define P01_HPC_NETMASK "255.255.255.0"
#endif
#ifndef P01_HPC_FRONT_IP
#define P01_HPC_FRONT_IP "192.0.2.11"
#endif
#ifndef P01_HPC_REAR_IP
#define P01_HPC_REAR_IP "192.0.2.12"
#endif
#ifndef P01_HPC_MASTER_IP
#define P01_HPC_MASTER_IP "192.0.2.9"
#endif
_Static_assert(P01_HPC_DEADLINE_MS>0 && P01_HPC_DEADLINE_MS<=UINT32_MAX,"fixture deadline");
_Static_assert(P01_HPC_QUEUE_ITEMS>0 && P01_HPC_QUEUE_ITEMS<=ZARC_EVENT_CAPACITY,"fixture queue");
_Static_assert(sizeof(P01_HPC_INTERFACE)>1 && sizeof(P01_HPC_INTERFACE)<=IFNAMSIZ,"fixture interface");
static struct in_addr local_ip,front_ip,rear_ip,master_ip;
static bool network_profile(void)
{
    struct in_addr mask;
    if (inet_pton(AF_INET,P01_HPC_LOCAL_IP,&local_ip)!=1 ||
        inet_pton(AF_INET,P01_HPC_NETMASK,&mask)!=1 ||
        inet_pton(AF_INET,P01_HPC_FRONT_IP,&front_ip)!=1 ||
        inet_pton(AF_INET,P01_HPC_REAR_IP,&rear_ip)!=1 ||
        inet_pton(AF_INET,P01_HPC_MASTER_IP,&master_ip)!=1) return false;
    const uint32_t ips[]={local_ip.s_addr,front_ip.s_addr,rear_ip.s_addr,master_ip.s_addr};
    for (size_t i=0;i<sizeof ips/sizeof ips[0];++i) {
        if (!ips[i] || (ips[i]&mask.s_addr)!=(ips[0]&mask.s_addr)) return false;
        for (size_t j=0;j<i;++j) if (ips[i]==ips[j]) return false;
    }
    return true;
}
enum { SOURCE=1, SINK=2, INPUT=0, OUTPUT=1 };
struct zone {
    struct zarc_native_app runtime;
    struct zarc_native_queue queue;
    struct zarc_native_transition_report transitions;
    uint32_t received, generation, persisted, acknowledged;
    int value;
    uint8_t role;
};
static struct zone zones[2];
static uint32_t logical_step, grant_front, grant_rear;
static uint8_t last_grant[P01_GRANT_SIZE];
static struct zarc_diag_file diagnostic_file={.fd=-1};
static struct zarc_diag_journal diagnostic_journal;
static uint32_t diagnostic_epoch;
static uint64_t diagnostic_sequence;
static int diagnostic_open(const char *path)
{
    struct zarc_diag_backend backend;
    /* Own failures release the descriptor and the lock it holds; the caller's
     * shared cleanup may close again, which is a no-op on a closed handle. */
    if (!zarc_diag_file_open(&diagnostic_file,path,&backend)) return -1;
    if (zarc_diag_open(&diagnostic_journal,&backend)!=ZARC_DIAG_OK ||
        zarc_diag_begin_epoch(&diagnostic_journal,&diagnostic_epoch,
            &diagnostic_sequence)!=ZARC_DIAG_OK) {
        zarc_diag_file_close(&diagnostic_file);
        return -1;
    }
    return 0;
}
static int diagnostic_record(uint8_t role,uint32_t value,uint32_t tick)
{
    if (diagnostic_file.fd<0) return 0;
    if (diagnostic_sequence==UINT64_MAX) return -1;
    struct zarc_record record={.epoch=diagnostic_epoch,.tick=tick,.service=role,
        .code=1,.value=value,.sequence=diagnostic_sequence+1,.kind=ZARC_RECORD_LOG};
    if (zarc_diag_append(&diagnostic_journal,&record)!=ZARC_DIAG_OK) return -1;
    ++diagnostic_sequence;
    return 0;
}
static const struct zarc_native_transition_limits limits[]={{SOURCE,P01_HPC_DEADLINE_MS,P01_HPC_DEADLINE_MS,P01_HPC_DEADLINE_MS,P01_HPC_DEADLINE_MS},{SINK,P01_HPC_DEADLINE_MS,P01_HPC_DEADLINE_MS,P01_HPC_DEADLINE_MS,P01_HPC_DEADLINE_MS}};
static const struct zarc_native_lifecycle_policy policy={limits,2,ZARC_NATIVE_FAIL_STOP};
/* The runtime uses non-wrapping 32-bit milliseconds. Use a process-relative
 * origin and refuse operation before exhaustion, rather than silently wrap.
 * The legacy callback cannot return an error; its owner checks this latch
 * before accepting any externally visible result. */
static bool clock_started,clock_failed;
static uint64_t clock_origin;
static uint32_t clock_last;
static uint32_t clock_ms(void *p)
{
    (void)p; struct timespec t;
    if (clock_failed) return clock_last;
    if (clock_gettime(CLOCK_MONOTONIC,&t) || t.tv_sec<0 || t.tv_nsec<0 ||
        t.tv_nsec>=1000000000L || (uint64_t)t.tv_sec>(UINT64_MAX-999u)/1000u) {
        clock_failed=true;
        return clock_last;
    }
    const uint64_t now=(uint64_t)t.tv_sec*1000u+(uint64_t)t.tv_nsec/1000000u;
    if (!clock_started) { clock_origin=now; clock_started=true; }
    if (now<clock_origin || now-clock_origin>UINT32_MAX ||
        now-clock_origin<clock_last) {
        clock_failed=true;
        return clock_last;
    }
    clock_last=(uint32_t)(now-clock_origin);
    return clock_last;
}
static int idle(void *p) { (void)p; return 0; }
static int no_event(void *p,const struct zarc_native_observation *o) { (void)p;(void)o;return -1; }
static int observe(void *p,uint8_t resource,uint32_t value)
{
    struct zone *z=p;
    if (resource!=OUTPUT||value>1) return -1;
    z->value=(int)value; return 0;
}
static int event(void *p,const struct zarc_native_observation *o)
{
    struct zone *z=p;
    return o->value>=0&&o->value<=1&&zarc_native_access(&z->runtime,SINK,OUTPUT,(uint32_t)o->value)==ZARC_OK?0:-1;
}
static int setup(struct zone *z,uint8_t role)
{
    z->role=role; z->value=-1;
    const struct zarc_native_descriptor s={.id=SOURCE,.abi=ZARC_NATIVE_APP_ABI,.deadline_ms=P01_HPC_DEADLINE_MS,
        .producer="zone",.resources=1u<<INPUT,.mandatory=true,.start=idle,.stop=idle,.pause=idle,.resume=idle,.event=no_event};
    const struct zarc_native_descriptor d={.id=SINK,.abi=ZARC_NATIVE_APP_ABI,.deadline_ms=P01_HPC_DEADLINE_MS,
        .producer="telemetry",.resources=1u<<OUTPUT,.mandatory=true,.dependency_count=1,.dependencies={SOURCE},
        .context=z,.start=idle,.stop=idle,.pause=idle,.resume=idle,.event=event};
    return zarc_native_init(&z->runtime,2,3,z,clock_ms,observe)==ZARC_OK&&
        zarc_native_register(&z->runtime,&d)==ZARC_OK&&zarc_native_register(&z->runtime,&s)==ZARC_OK&&
        zarc_native_route_add(&z->runtime,SOURCE,SINK,INPUT)==ZARC_OK&&zarc_native_compose(&z->runtime)==ZARC_OK&&
        zarc_native_queue_init(&z->queue,&z->runtime,P01_HPC_QUEUE_ITEMS,P01_HPC_QUEUE_ITEMS,&policy,&z->transitions)==ZARC_OK&&
        zarc_native_start_checked(&z->runtime,&policy,&z->transitions)==ZARC_OK&&zarc_native_ready(&z->runtime)?0:-1;
}
static int publish(struct zone *z,uint8_t value)
{
    if (z->generation==UINT32_MAX) return -1;
    /* The value is decoded from a received UDP packet (p01_decode), and that
     * transport carries no provenance, so this node cannot claim a measurement:
     * the record is stamped UNKNOWN and stays UNKNOWN on the wire. */
    struct zarc_native_observation o={.version=1,.epoch=z->runtime.epoch,.generation=++z->generation,
        .tick=clock_ms(NULL),.value=value,.quality=ZARC_OBSERVATION_GOOD,.producer="zone",
        .origin=ZARC_OBSERVATION_ORIGIN_UNKNOWN};
    uint8_t wire[ZARC_NATIVE_OBSERVATION_MAX]; size_t n=0;
    return zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK&&
        zarc_native_enqueue(&z->queue,SOURCE,SINK,INPUT,wire,n)==ZARC_OK&&
        zarc_native_run_next(&z->queue)==ZARC_OK&&z->runtime.delivered==z->generation&&
        z->value==value?0:-1;
}
static int set_address(int fd,unsigned long request,const char *address)
{
    struct ifreq r={0}; memcpy(r.ifr_name,P01_HPC_INTERFACE,sizeof(P01_HPC_INTERFACE));
    struct sockaddr_in a={.sin_family=AF_INET};
    if (inet_pton(AF_INET,address,&a.sin_addr)!=1) return -1;
    memcpy(&r.ifr_addr,&a,sizeof a);
    return ioctl(fd,request,&r);
}
static int configure(int fd)
{
    struct ifreq r={0}; memcpy(r.ifr_name,P01_HPC_INTERFACE,sizeof(P01_HPC_INTERFACE));
    for (unsigned i=0;i<100;i++) {
        if (ioctl(fd,SIOCGIFFLAGS,&r)==0) break;
        if (i==99) return -1;
        usleep(100000);
    }
    if (set_address(fd,SIOCSIFADDR,P01_HPC_LOCAL_IP)||
        set_address(fd,SIOCSIFNETMASK,P01_HPC_NETMASK)) return -1;
    r.ifr_flags|=IFF_UP;
    return ioctl(fd,SIOCSIFFLAGS,&r);
}
/* Offline inspector, before any network setup; OS file permissions and a
 * shared lock delimit access. No remote diagnostic or write interface. */
static int inspect_journal(const char *path)
{
    struct zarc_diag_file file={.fd=-1};
    struct zarc_diag_backend backend;
    struct zarc_diag_journal journal={0};
    /* Declared before the first exit jump so the single cleanup below always
     * sees it; closing an unopened session only clears its admission fields. */
    struct zarc_local_diag_session session={0};
    int status=1;
    if (!zarc_diag_file_open_readonly(&file,path,&backend)||
        zarc_diag_open(&journal,&backend)!=ZARC_DIAG_OK) goto done;
    uint8_t count[]={0x22,0xf1,0x00}, last[]={0x22,0xf1,0x01};
    uint8_t response[ZARC_P01_DIAG_RESPONSE_MAX];
    const uint32_t now=clock_ms(NULL);
    size_t n=0;
    if (clock_failed || zarc_local_diag_open(&session,1,1,now,1000,2,true)!=ZARC_OK ||
        zarc_local_diag_exchange(&session,&journal,1,1,clock_ms(NULL),true,
            count,sizeof count,response,sizeof response,&n)!=ZARC_OK ||
        clock_failed||n!=8||response[0]!=0x62) goto done;
    printf("ZARC-P01-JOURNAL count=%u\n",(unsigned)journal.next);
    if (journal.next) {
        if (zarc_local_diag_exchange(&session,&journal,1,1,clock_ms(NULL),true,
            last,sizeof last,response,sizeof response,&n)!=ZARC_OK ||
            clock_failed||n!=33||response[0]!=0x62) goto done;
        printf("ZARC-P01-JOURNAL last=");
        for (size_t i=0;i<n;++i) printf("%02x",(unsigned)response[i]);
        putchar('\n');
    }
    status=0;
done:
    zarc_local_diag_close(&session);
    zarc_diag_file_close(&file);
    if (status) fputs("ZARC-P01-JOURNAL refused\n",stderr);
    return status;
}
int main(int argc,char **argv)
{
    setvbuf(stdout,NULL,_IOLBF,0);
    if (argc==3&&!strcmp(argv[1],"--inspect-journal")) return inspect_journal(argv[2]);
    /* Optional isolated-lab persistent capture; default network campaign is
     * unchanged. Synchronous storage latency is not a real-time claim. */
    const char *reason="arguments-or-journal";
    int fd=-1;
    if (argc!=1 && (argc!=3||strcmp(argv[1],"--journal")||diagnostic_open(argv[2]))) goto fail;
    reason="clock";
    (void)clock_ms(NULL);
    if (clock_failed) goto fail;
    reason="socket";
    fd=socket(AF_INET,SOCK_DGRAM,0);
    const struct timeval receive_window={.tv_sec=1};
    if (fd<0 || setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&receive_window,sizeof receive_window)) goto fail;
    reason="fixture-interface";
    if (!network_profile() || configure(fd)) goto fail;
    reason="runtime-start";
    if (setup(&zones[0],P01_FRONT)||setup(&zones[1],P01_REAR)||clock_failed) goto fail;
    reason="bind";
    struct sockaddr_in local={.sin_family=AF_INET,.sin_port=htons(P01_PORT)};
    local.sin_addr=local_ip;
    if (bind(fd,(struct sockaddr *)&local,sizeof local)) goto fail;
    printf("ZARC-P01-HPC PROFILE interface=%s local=%s front=%s rear=%s master=%s deadline_ms=%u queue=%u\n",
        P01_HPC_INTERFACE,P01_HPC_LOCAL_IP,P01_HPC_FRONT_IP,P01_HPC_REAR_IP,P01_HPC_MASTER_IP,
        (unsigned)P01_HPC_DEADLINE_MS,(unsigned)P01_HPC_QUEUE_ITEMS);
    puts("ZARC-P01-HPC READY runtime=1 zones=2");
    for (;;) {
        uint8_t packet[P01_GRANT_SIZE+1],v; uint32_t seq;
        struct sockaddr_in peer={0}; socklen_t npeer=sizeof peer;
        reason="receive";
        ssize_t n=recvfrom(fd,packet,sizeof packet,0,(struct sockaddr *)&peer,&npeer);
        const int receive_errno=errno;
        (void)clock_ms(NULL);
        if (clock_failed) { reason="clock"; goto fail; }
        /* Idle is legal; periodically return to the owner to check clock health. */
        if (n<0) {
            if (receive_errno==EINTR||receive_errno==EAGAIN||receive_errno==EWOULDBLOCK) continue;
            goto fail;
        }
        uint32_t ip=peer.sin_addr.s_addr;
        if (npeer!=sizeof peer||peer.sin_family!=AF_INET||peer.sin_port!=htons(P01_PORT)) continue;
        if (ip==master_ip.s_addr) {
            /* The isolated lab master may advance observation time only.
             * No actuator operations are exposed here. Retry exact ACKs. */
            if (n==P01_GRANT_SIZE&&logical_step&&
                memcmp(packet,last_grant,P01_GRANT_SIZE)==0) {
                packet[2]=P01_GRANT_ACK;
                if (sendto(fd,packet,P01_GRANT_SIZE,0,(struct sockaddr *)&peer,npeer)!=P01_GRANT_SIZE) { reason="grant-ack-send"; goto fail; }
                continue;
            }
            if (!p01_grant_valid(packet,(size_t)n,logical_step,zones[0].received,zones[1].received,
                zones[0].value,zones[1].value)||p01_u32(packet+8)<=grant_front||
                p01_u32(packet+12)<=grant_rear) continue;
            logical_step=p01_u32(packet+4);
            grant_front=p01_u32(packet+8); grant_rear=p01_u32(packet+12);
            memcpy(last_grant,packet,P01_GRANT_SIZE);
            packet[2]=P01_GRANT_ACK;
            if (sendto(fd,packet,P01_GRANT_SIZE,0,(struct sockaddr *)&peer,npeer)!=P01_GRANT_SIZE) { reason="grant-ack-send"; goto fail; }
            printf("ZARC-P01-GRANT step=%u logical_ms=%u front=%u rear=%u bits=%u\n",
                logical_step,logical_step*P01_GRANT_MS,grant_front,grant_rear,packet[3]);
            continue;
        }
        if (ip!=front_ip.s_addr&&ip!=rear_ip.s_addr) continue;
        struct zone *z=&zones[ip==front_ip.s_addr?0:1];
        if (!p01_decode(packet,(size_t)n,z->role,&seq,&v)||seq<=z->received) continue;
        int old=z->value;
        reason="dispatch";
        if (publish(z,v)||clock_failed) goto fail;
        if (old!=v && diagnostic_file.fd>=0) {
            reason="diagnostic-storage";
            const uint32_t tick=clock_ms(NULL);
            if (clock_failed||diagnostic_record(z->role,v,tick)) goto fail;
            ++z->persisted; /* At most one persisted change per generation. */
        }
        z->received=seq;
        reason="ack-send";
        if (sendto(fd,packet,P01_SIZE,0,(struct sockaddr *)&peer,npeer)!=P01_SIZE) goto fail;
        ++z->acknowledged;
        if (old!=v) printf("ZARC-P01-HPC %s STATE %u seq=%u delivered=%u\n",
            z->role==P01_FRONT?"front":"rear",v,seq,z->runtime.delivered);
    }
fail:
    for (size_t i=0;i<2;++i) {
        struct zone *z=&zones[i];
        if (z->runtime.running||z->runtime.started) {
            if (zarc_native_queue_cancel(&z->queue)!=ZARC_OK)
                fprintf(stderr,"ZARC-P01-HPC CLEANUP-FAIL queue zone=%u\n",(unsigned)i);
            if (zarc_native_stop_checked(&z->runtime,&policy,&z->transitions)!=ZARC_OK)
                fprintf(stderr,"ZARC-P01-HPC CLEANUP-FAIL runtime zone=%u\n",(unsigned)i);
        }
        printf("ZARC-P01-HPC OUTCOME zone=%u attempted=%u delivered=%u persisted_changes=%u ack_sent=%u\n",
            (unsigned)i,(unsigned)z->generation,(unsigned)z->runtime.delivered,
            (unsigned)z->persisted,(unsigned)z->acknowledged);
    }
    if (fd>=0 && close(fd))
        fputs("ZARC-P01-HPC CLEANUP-FAIL socket\n",stderr);
    zarc_diag_file_close(&diagnostic_file);
    printf("ZARC-P01-HPC FAIL %s clock_fault=%u\n",reason,(unsigned)clock_failed);
    return 1;
}
