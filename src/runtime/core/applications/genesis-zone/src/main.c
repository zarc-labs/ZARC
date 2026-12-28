/* SPDX-License-Identifier: Apache-2.0 */
/* Executable virtual lab fixture: button acquisition and harmless LED indication.
 * No vehicle actuator, physical deployment, authenticated peer, or deadline claim. */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>
#include <errno.h>
#include <stdint.h>
#include "protocol.h"

static const struct gpio_dt_spec button=GPIO_DT_SPEC_GET(DT_ALIAS(sw0),gpios);
static const struct gpio_dt_spec led=GPIO_DT_SPEC_GET(DT_ALIAS(led0),gpios);
static const char *const roles[]={"invalid","front-left","front-right","rear-left","rear-right","cabin"};
BUILD_ASSERT(GENESIS_ROLE>=1 && GENESIS_ROLE<=GENESIS_ZONES);

static int reply(int fd,const struct sockaddr_in *peer,const struct genesis_frame *f)
{
    uint8_t frame[GENESIS_BYTES];
    if (!genesis_encode(frame,f)) return -1;
    return zsock_sendto(fd,frame,sizeof frame,0,(const struct sockaddr *)peer,sizeof *peer)
        ==sizeof frame ? 0 : -1;
}

int main(void)
{
    if (!gpio_is_ready_dt(&button)||!gpio_is_ready_dt(&led)||
        gpio_pin_configure_dt(&button,GPIO_INPUT)||
        gpio_pin_configure_dt(&led,GPIO_OUTPUT_INACTIVE)) return 1;
    int fd=zsock_socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);
    if (fd<0) return 1;
    struct sockaddr_in local={.sin_family=AF_INET,.sin_port=htons(GENESIS_ZONE_PORT)};
    struct in_addr master;
    const struct timeval timeout={.tv_sec=0,.tv_usec=100000};
    if (zsock_inet_pton(AF_INET,"192.0.2.10",&master)!=1||
        zsock_setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof timeout)||
        zsock_bind(fd,(struct sockaddr *)&local,sizeof local)) goto fail;
    uint32_t sequence=0,applied=0;
    int sample=0,output=0;
    int64_t last_command=k_uptime_get();
    printk("ZARC-GENESIS %s READY\n",roles[GENESIS_ROLE]);
    for (;;) {
        if (output && k_uptime_get()-last_command>=1000) {
            if (gpio_pin_set_dt(&led,0)) goto fail;
            output=0;
            printk("ZARC-GENESIS %s TIMEOUT LED=0\n",roles[GENESIS_ROLE]);
        }
        struct sockaddr_in peer={0};
        socklen_t length=sizeof peer;
        uint8_t raw[GENESIS_BYTES+1];
        ssize_t n=zsock_recvfrom(fd,raw,sizeof raw,0,(struct sockaddr *)&peer,&length);
        if (n<0) {
            if (errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR) continue;
            goto fail;
        }
        struct genesis_frame f;
        if (length!=sizeof peer||peer.sin_addr.s_addr!=master.s_addr||
            peer.sin_port!=htons(GENESIS_HPC_PORT)||
            !genesis_decode(raw,(size_t)n,&f)||f.zone!=GENESIS_ROLE) continue;
        if (f.kind==GENESIS_SAMPLE && f.value==0 && f.sequence>=sequence) {
            if (f.sequence>sequence) {
                sample=gpio_pin_get_dt(&button);
                if (sample<0) goto fail;
                sequence=f.sequence;
            }
            f.kind=GENESIS_VALUE; f.value=(uint8_t)sample;
            if (reply(fd,&peer,&f)) goto fail;
            printk("ZARC-GENESIS %s SAMPLE seq=%u value=%d\n",roles[GENESIS_ROLE],sequence,sample);
        } else if (f.kind==GENESIS_LED && f.sequence==sequence && sequence>applied) {
            if (gpio_pin_set_dt(&led,f.value)) goto fail;
            output=f.value; applied=sequence; last_command=k_uptime_get();
            f.kind=GENESIS_ACK;
            if (reply(fd,&peer,&f)) goto fail;
            printk("ZARC-GENESIS %s LED seq=%u value=%d\n",roles[GENESIS_ROLE],sequence,output);
        }
    }
fail:
    (void)gpio_pin_set_dt(&led,0);
    (void)zsock_close(fd);
    printk("ZARC-GENESIS %s FAILED\n",roles[GENESIS_ROLE]);
    return 1;
}
