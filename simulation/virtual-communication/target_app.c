/* SPDX-License-Identifier: Apache-2.0 */
/* Virtual-only ZARC ECU. The socket address is confined to the Renode fabric. */
#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>
#include "zarc/core.h"
#include "topology_services.h"
#include "target_config.h"

static struct zarc_runtime runtime;
static struct zarc_link links[NODES][NODES];
static bool reported[NODES][NODES];
static unsigned int observations;
static const uint32_t base_ip = 0xc000020au; /* 192.0.2.10, documentation subnet */

static uint8_t signal_value(unsigned int src, unsigned int dst)
{
    return (uint8_t)((src * 17u + dst * 7u) % 101u);
}

static void observed(const char *action, unsigned int src, unsigned int dst, uint8_t value)
{
    if (reported[src][dst]) return;
    reported[src][dst] = true;
    ++observations;
    printk("ZARC-TOPOLOGY %s %u %u %u\n", action, src, dst, (unsigned int)value);
    if (observations == EXPECTED_OBSERVATIONS)
        printk("ZARC-TOPOLOGY COMPLETE %u\n", (unsigned int)SELF);
}

static bool transmit(int fd, unsigned int next, const uint8_t *wire)
{
    struct sockaddr_in address = {0};
    address.sin_family = AF_INET;
    address.sin_port = htons(4242);
    address.sin_addr.s_addr = htonl(base_ip + next);
    return zsock_sendto(fd, wire, ZARC_WIRE_SIZE, 0,
                        (struct sockaddr *)&address, sizeof address) == ZARC_WIRE_SIZE;
}

static void receive_frame(int fd)
{
    uint8_t wire[ZARC_WIRE_SIZE + 1];
    struct sockaddr_in peer = {0};
    socklen_t size = sizeof peer;
    struct zarc_request request;
    bool repeat = false;
    int n = zsock_recvfrom(fd, wire, sizeof wire, 0, (struct sockaddr *)&peer, &size);
    if (n != ZARC_WIRE_SIZE || zarc_decode(wire, ZARC_WIRE_SIZE, &request) != ZARC_OK) return;
    if (!request.session || request.session > NODES || !request.id || request.id > NODES) return;
    unsigned int src = request.session - 1u, dst = request.id - 1u;
    if (src == dst || request.principal != src + 1u || request.value != signal_value(src, dst)) return;
    uint8_t previous = previous_hop[src][dst];
    if (previous == NO_HOP || ntohl(peer.sin_addr.s_addr) != base_ip + previous ||
        ntohs(peer.sin_port) != 4242) return;
    struct zarc_link *link = &links[src][dst];
    if (!link->available) zarc_link_open(link, request.session);
    if (zarc_admit(link, &request, src + 1u, true, 0, &repeat) != ZARC_OK) return;
    if (dst == SELF) {
        observed("RECEIVE", src, dst, request.value);
    } else {
        uint8_t next = next_hop[SELF][dst];
        if (next != NO_HOP && transmit(fd, next, wire))
            observed("FORWARD", src, dst, request.value);
    }
}

int main(void)
{
    if (zarc_compose(&runtime, topology_services,
                     sizeof topology_services / sizeof topology_services[0]) != ZARC_OK ||
        zarc_start(&runtime) != ZARC_OK || !zarc_ready(&runtime)) {
        printk("ZARC-TOPOLOGY FAILED %u\n", (unsigned int)SELF);
        return 1;
    }
    int fd = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    struct sockaddr_in local = {0};
    local.sin_family = AF_INET;
    local.sin_port = htons(4242);
    local.sin_addr.s_addr = htonl(base_ip + SELF);
    if (fd < 0 || zsock_bind(fd, (struct sockaddr *)&local, sizeof local) < 0) {
        printk("ZARC-TOPOLOGY FAILED %u\n", (unsigned int)SELF);
        return 2;
    }
    printk("ZARC-TOPOLOGY READY %u\n", (unsigned int)SELF);
    int64_t next_send = k_uptime_get();
    for (;;) {
        int64_t now = k_uptime_get();
        if (now >= next_send) {
            for (unsigned int dst = 0; dst < NODES; ++dst) {
                if (dst == SELF || next_hop[SELF][dst] == NO_HOP) continue;
                struct zarc_request request = {
                    .major = 1, .method = 1, .value = signal_value(SELF, dst),
                    .session = SELF + 1u, .id = dst + 1u,
                    .valid_until_ms = 1000, .principal = SELF + 1u
                };
                uint8_t wire[ZARC_WIRE_SIZE];
                if (zarc_encode(&request, wire, sizeof wire) == ZARC_OK &&
                    transmit(fd, next_hop[SELF][dst], wire))
                    observed("SEND", SELF, dst, request.value);
            }
            next_send = now + 500;
        }
        struct zsock_pollfd p = {.fd = fd, .events = ZSOCK_POLLIN};
        if (zsock_poll(&p, 1, 50) > 0 && (p.revents & ZSOCK_POLLIN)) receive_frame(fd);
    }
}
