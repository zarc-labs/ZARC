/* SPDX-License-Identifier: Apache-2.0 */
/* Two independent native Linux UDP loopback paths, no physical bus or
 * external peer. A trusted local fixture controls path availability. */
#define _POSIX_C_SOURCE 200809L
#include "zarc/redundant_observation.h"
#include "test_check.h"
#include <arpa/inet.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

#define WIRE_BYTES 16u
struct endpoint { int tx,rx; };
static void put32(uint8_t *p,uint32_t v)
{
    for (unsigned i=0;i<4u;++i) p[i]=(uint8_t)(v>>(i*8u));
}
static uint32_t get32(const uint8_t *p)
{
    uint32_t v=0;
    for (unsigned i=0;i<4u;++i) v|=(uint32_t)p[i]<<(i*8u);
    return v;
}

static struct endpoint open_path(void)
{
    struct endpoint path={socket(AF_INET,SOCK_DGRAM,0),socket(AF_INET,SOCK_DGRAM,0)};
    ZARC_TEST_CHECK(path.tx>=0 && path.rx>=0);
    struct sockaddr_in tx={.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    struct sockaddr_in rx=tx;
    ZARC_TEST_CHECK(bind(path.tx,(const struct sockaddr *)&tx,sizeof tx)==0);
    ZARC_TEST_CHECK(bind(path.rx,(const struct sockaddr *)&rx,sizeof rx)==0);
    socklen_t txlen=sizeof tx,rxlen=sizeof rx;
    ZARC_TEST_CHECK(getsockname(path.tx,(struct sockaddr *)&tx,&txlen)==0 && txlen==sizeof tx);
    ZARC_TEST_CHECK(getsockname(path.rx,(struct sockaddr *)&rx,&rxlen)==0 && rxlen==sizeof rx);
    ZARC_TEST_CHECK(connect(path.tx,(const struct sockaddr *)&rx,sizeof rx)==0);
    ZARC_TEST_CHECK(connect(path.rx,(const struct sockaddr *)&tx,sizeof tx)==0);
    return path;
}
static void close_path(struct endpoint *path)
{
    ZARC_TEST_CHECK(close(path->tx)==0 && close(path->rx)==0);
    path->tx=-1; path->rx=-1;
}
static void send_sample(const struct endpoint *path,const struct zarc_path_observation *o)
{
    uint8_t wire[WIRE_BYTES];
    put32(wire,o->epoch); put32(wire+4,o->sequence);
    put32(wire+8,o->timestamp_ms); put32(wire+12,o->value);
    ZARC_TEST_CHECK(send(path->tx,wire,sizeof wire,0)==(ssize_t)sizeof wire);
}
static struct zarc_path_observation receive_sample(const struct endpoint *path)
{
    struct pollfd descriptor={path->rx,POLLIN,0};
    uint8_t wire[WIRE_BYTES+1u];
    ZARC_TEST_CHECK(poll(&descriptor,1,1000)==1 && (descriptor.revents&POLLIN));
    ZARC_TEST_CHECK(recv(path->rx,wire,sizeof wire,0)==(ssize_t)WIRE_BYTES);
    return (struct zarc_path_observation){get32(wire),get32(wire+4),get32(wire+8),get32(wire+12)};
}
static void exchange(struct endpoint *path,struct zarc_redundant_receiver *receiver,
                     uint8_t id,const struct zarc_path_observation *sample,
                     bool expected_delivery)
{
    send_sample(path,sample);
    const struct zarc_path_observation observed=receive_sample(path);
    bool delivered=false;
    ZARC_TEST_CHECK(zarc_redundant_receive(receiver,id,&observed,sample->timestamp_ms,true,&delivered)==ZARC_OK);
    ZARC_TEST_CHECK(delivered==expected_delivery);
}
int main(void)
{
    struct endpoint a=open_path(),b=open_path();
    struct zarc_redundant_receiver receiver={0};
    struct zarc_path_observation sample={1,1,10,42},observed={0};
    ZARC_TEST_CHECK(zarc_redundant_open(&receiver,1,10,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_path(&receiver,0,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_path(&receiver,1,true)==ZARC_OK);
    exchange(&a,&receiver,0,&sample,true);
    exchange(&b,&receiver,1,&sample,false);
    close_path(&a);
    ZARC_TEST_CHECK(zarc_redundant_path(&receiver,0,false)==ZARC_OK);
    sample.sequence=2; sample.timestamp_ms=20; sample.value=43;
    exchange(&b,&receiver,1,&sample,true);
    ZARC_TEST_CHECK(zarc_redundant_read(&receiver,20,&observed)==ZARC_OK && observed.value==43u);
    a=open_path();
    ZARC_TEST_CHECK(zarc_redundant_path(&receiver,0,true)==ZARC_OK);
    exchange(&a,&receiver,0,&sample,false);
    close_path(&b);
    ZARC_TEST_CHECK(zarc_redundant_path(&receiver,1,false)==ZARC_OK);
    sample.sequence=3; sample.timestamp_ms=30; sample.value=44;
    exchange(&a,&receiver,0,&sample,true);
    ZARC_TEST_CHECK(zarc_redundant_read(&receiver,30,&observed)==ZARC_OK && observed.value==44u);
    close_path(&a);
    ZARC_TEST_CHECK(zarc_redundant_path(&receiver,0,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_read(&receiver,30,&observed)==ZARC_UNAVAILABLE);
    return 0;
}
