/* SPDX-License-Identifier: Apache-2.0 */
/* Two isolated virtual ECUs. Console UART is also the serial test link. */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>
#include "zarc/core.h"
#include "zarc/someip_service.h"
#include <string.h>

static const struct device *const uart = DEVICE_DT_GET(DT_CHOSEN(zephyr_console));
static const struct device *const can = DEVICE_DT_GET(DT_CHOSEN(zephyr_canbus));
CAN_MSGQ_DEFINE(rx, 32);
static struct zarc_runtime runtime;
static struct zarc_link links[4];
static struct zarc_someip someip;
static const struct zarc_service services[] = {{.mandatory=true,.hardware_ready=true}};
static bool seen[4][4];
static unsigned int observations;
static int eth, sip;
static const uint32_t base_ip = 0xc000020au;
static const char *const names[] = {"UART","CAN","ETHERNET","SOMEIP"};

static void event(unsigned int bus, unsigned int action, unsigned int src, unsigned int dst, unsigned int value)
{
    if (seen[bus][action]) return;
    seen[bus][action]=true;
    printk("\nZARC-BUS EVENT %s %s %u %u %u\n",names[bus],
        action==0?"SEND":action==1?"RECEIVE":action==2?"REPLY_RECEIVE":"REPLY_SEND",src,dst,value);
    if (++observations==10)
        printk("\nZARC-BUS COMPLETE %u\n",(unsigned int)SELF);
}

static void make_wire(unsigned int src, unsigned int dst, uint8_t *wire)
{
    struct zarc_request r={.major=1,.method=1,.value=(uint8_t)(17u+src),
        .session=src+1,.id=dst+1,.valid_until_ms=1000,.principal=src+1};
    (void)zarc_encode(&r,wire,ZARC_WIRE_SIZE);
}

static bool admit(unsigned int bus,const uint8_t *wire,unsigned int *value)
{
    struct zarc_request r;
    bool repeat=false;
    unsigned int peer=1u-SELF;
    if (zarc_decode(wire,ZARC_WIRE_SIZE,&r)!=ZARC_OK ||
        r.session!=peer+1 || r.principal!=peer+1 || r.id!=SELF+1 || r.value!=17u+peer)
        return false;
    if (!links[bus].available) zarc_link_open(&links[bus],r.session);
    if (zarc_admit(&links[bus],&r,peer+1,true,0,&repeat)!=ZARC_OK) return false;
    *value=r.value;
    return true;
}

static void send_uart(const uint8_t *wire)
{
    const char hex[]="0123456789abcdef";
    const char prefix[]="\n!ZARC:";
    for (size_t i=0;i<sizeof prefix-1;i++) uart_poll_out(uart,prefix[i]);
    for (size_t i=0;i<ZARC_WIRE_SIZE;i++) {
        uart_poll_out(uart,hex[wire[i]>>4]);
        uart_poll_out(uart,hex[wire[i]&15]);
    }
    uart_poll_out(uart,'\n');
}

static int nibble(unsigned char c)
{
    if (c>='0' && c<='9') return c-'0';
    if (c>='a' && c<='f') return c-'a'+10;
    return -1;
}

static void receive_uart(void)
{
    static char line[48];
    static size_t count;
    static bool overflow;
    unsigned char c;
    while (uart_poll_in(uart,&c)==0) {
        if (c!='\n') {
            if (count<sizeof line) line[count++]=(char)c;
            else overflow=true;
            continue;
        }
        if (!overflow && count==46 && !memcmp(line,"!ZARC:",6)) {
            uint8_t wire[ZARC_WIRE_SIZE]; bool valid=true;
            for (size_t i=0;i<ZARC_WIRE_SIZE;i++) {
                int a=nibble(line[6+2*i]), b=nibble(line[7+2*i]);
                if (a<0 || b<0) {valid=false;break;}
                wire[i]=(uint8_t)((a<<4)|b);
            }
            unsigned int value;
            if (valid && admit(0,wire,&value)) event(0,1,1u-SELF,SELF,value);
        }
        count=0;overflow=false;
    }
}

static int socket_open(int port)
{
    int fd=zsock_socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);
    struct sockaddr_in a={0};
    a.sin_family=AF_INET;a.sin_port=htons(port);a.sin_addr.s_addr=htonl(base_ip+SELF);
    if (fd<0 || zsock_bind(fd,(struct sockaddr *)&a,sizeof a)<0) return -1;
    return fd;
}

static bool udp_send(int fd,int port,const uint8_t *data,size_t size)
{
    struct sockaddr_in a={0};
    a.sin_family=AF_INET;a.sin_port=htons(port);a.sin_addr.s_addr=htonl(base_ip+1u-SELF);
    return zsock_sendto(fd,data,size,0,(struct sockaddr *)&a,sizeof a)==(int)size;
}

/* Selected SOME/IP request/response profile, 20-byte ZARC payload. */
static void sip_header(uint8_t *p,unsigned int client,bool response)
{
    const uint8_t h[16]={0x12,0x34,0,1,0,0,0,28,0,(uint8_t)client,0,1,1,1,
                         response?0x80:0,0};
    memcpy(p,h,sizeof h);
}

static void receive_udp(int fd,unsigned int bus)
{
    uint8_t p[37]; struct sockaddr_in peer={0}; socklen_t len=sizeof peer;
    int n=zsock_recvfrom(fd,p,sizeof p,0,(struct sockaddr *)&peer,&len);
    if (ntohl(peer.sin_addr.s_addr)!=base_ip+1u-SELF ||
        ntohs(peer.sin_port)!=(bus==2?4242:4243)) return;
    if (bus==2 && n==ZARC_WIRE_SIZE) {
        unsigned int value;
        if (admit(2,p,&value)) event(2,1,1u-SELF,SELF,value);
    } else if (bus==3 && n==36) {
        uint8_t header[16]; unsigned int value;
        sip_header(header,2u-SELF,false);
        if (!memcmp(p,header,16) && admit(3,p+16,&value)) {
            event(3,1,1u-SELF,SELF,value);
            sip_header(p,2u-SELF,true);
            if (udp_send(fd,4243,p,36)) event(3,3,SELF,1u-SELF,value);
        } else {
            sip_header(header,SELF+1,true);
            /* Response echoes this ECU's request. */
            uint8_t own[ZARC_WIRE_SIZE];make_wire(SELF,1u-SELF,own);
            if (!memcmp(p,header,16) && !memcmp(p+16,own,ZARC_WIRE_SIZE))
                event(3,2,1u-SELF,SELF,17u+SELF);
        }
    }
}

int main(void)
{
    const struct device *const bus=DEVICE_DT_GET(DT_CHOSEN(zephyr_canbus));
    const struct zarc_someip_config config={.max_ttl_ms=5000};
    struct can_filter filter={.id=0x320,.mask=0x7fe};
    if (!device_is_ready(uart) || !device_is_ready(bus) ||
        zarc_compose(&runtime,services,1)!=ZARC_OK || zarc_start(&runtime)!=ZARC_OK ||
        zarc_someip_init(&someip,&config)!=ZARC_OK ||
        can_set_mode(bus,CAN_MODE_FD)!=0 ||
        can_add_rx_filter_msgq(bus,&rx,&filter)<0 || can_start(bus)!=0 ||
        (eth=socket_open(4242))<0 || (sip=socket_open(4243))<0) {
        printk("\nZARC-BUS FAILED %u\n",(unsigned int)SELF);return 1;
    }
    printk("\nZARC-BUS READY %u\n",(unsigned int)SELF);
    uint8_t wire[ZARC_WIRE_SIZE];make_wire(SELF,1u-SELF,wire);
    int64_t next=k_uptime_get();
    for (;;) {
        int64_t now=k_uptime_get();
        if (now>=next) {
            if (zarc_someip_offer(&someip,0x1234,1,1,2,5000,k_uptime_get_32())!=ZARC_OK)
                return 2;
            send_uart(wire);event(0,0,SELF,1u-SELF,17u+SELF);
            struct can_frame frame={.id=0x320+SELF,.flags=CAN_FRAME_FDF,
                .dlc=can_bytes_to_dlc(ZARC_WIRE_SIZE)};
            memcpy(frame.data,wire,ZARC_WIRE_SIZE);
            if (can_send(bus,&frame,K_MSEC(100),NULL,NULL)==0)
                event(1,0,SELF,1u-SELF,17u+SELF);
            if (udp_send(eth,4242,wire,sizeof wire)) event(2,0,SELF,1u-SELF,17u+SELF);
            uint8_t packet[36];sip_header(packet,SELF+1,false);memcpy(packet+16,wire,sizeof wire);
            if (udp_send(sip,4243,packet,sizeof packet)) event(3,0,SELF,1u-SELF,17u+SELF);
            next=now+1000;
        }
        receive_uart();
        struct can_frame frame;
        while (k_msgq_get(&rx,&frame,K_NO_WAIT)==0) {
            unsigned int value;
            if (frame.id==0x320+1u-SELF && can_dlc_to_bytes(frame.dlc)==ZARC_WIRE_SIZE &&
                admit(1,frame.data,&value)) event(1,1,1u-SELF,SELF,value);
        }
        struct zsock_pollfd fds[2]={{.fd=eth,.events=ZSOCK_POLLIN},{.fd=sip,.events=ZSOCK_POLLIN}};
        if (zsock_poll(fds,2,20)>0) {
            if (fds[0].revents&ZSOCK_POLLIN) receive_udp(eth,2);
            if (fds[1].revents&ZSOCK_POLLIN) receive_udp(sip,3);
        }
    }
}
