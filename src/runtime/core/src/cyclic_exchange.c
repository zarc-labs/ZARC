/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/cyclic_exchange.h"

/* The half-range boundary itself is ambiguous. */
#define ZARC_CYCLIC_AMBIGUOUS 0x80000000u

static bool elapsed(uint32_t now, uint32_t then, uint32_t *out)
{
    const uint32_t delta = now - then;
    if (delta >= ZARC_CYCLIC_AMBIGUOUS) return false;
    if (out) *out = delta;
    return true;
}

/* Deadline windows crossed by an age strictly greater than the deadline. */
static uint32_t windows(uint32_t age, uint32_t deadline, uint32_t period)
{
    return (age - deadline - 1u) / period + 1u;
}

static void add_saturated(uint32_t *counter, uint32_t value)
{
    *counter = (value > UINT32_MAX - *counter) ? UINT32_MAX : *counter + value;
}

enum zarc_result zarc_cyclic_init(struct zarc_cyclic_exchange *exchange,
    uint32_t period_ms, uint32_t deadline_ms, enum zarc_cyclic_miss_policy on_miss)
{
    if (!exchange || !period_ms || period_ms >= ZARC_CYCLIC_AMBIGUOUS ||
        !deadline_ms || deadline_ms > period_ms ||
        (on_miss != ZARC_CYCLIC_HOLD && on_miss != ZARC_CYCLIC_UNAVAILABLE))
        return ZARC_INVALID;
    if (exchange->configured) return ZARC_CONFLICT;
    struct zarc_cyclic_exchange configured = {0};
    configured.period_ms = period_ms;
    configured.deadline_ms = deadline_ms;
    configured.on_miss = on_miss;
    configured.configured = true;
    *exchange = configured;
    return ZARC_OK;
}

enum zarc_result zarc_cyclic_transmit(struct zarc_cyclic_exchange *exchange,
    uint32_t now_ms, bool *late)
{
    if (!exchange || !late || !exchange->configured) return ZARC_INVALID;
    *late = false;
    if (!exchange->tx_started) {
        exchange->tx_started = true;
        exchange->tx_last_ms = now_ms;
        add_saturated(&exchange->tx_count, 1u);
        return ZARC_OK;
    }
    uint32_t delta = 0;
    if (!elapsed(now_ms, exchange->tx_last_ms, &delta)) return ZARC_UNAVAILABLE;
    /* A transmission inside the allocated period is refused, not clamped. */
    if (delta < exchange->period_ms) return ZARC_CONFLICT;
    if (delta - exchange->period_ms > exchange->deadline_ms) {
        *late = true;
        add_saturated(&exchange->late, 1u);
    }
    exchange->tx_last_ms = now_ms;
    add_saturated(&exchange->tx_count, 1u);
    return ZARC_OK;
}

static void account_outage(struct zarc_cyclic_exchange *exchange, uint32_t age)
{
    if (age <= exchange->deadline_ms) return;
    const uint32_t crossed = windows(age, exchange->deadline_ms, exchange->period_ms);
    if (crossed > exchange->outage) {
        add_saturated(&exchange->missed, crossed - exchange->outage);
        exchange->outage = crossed;
    }
}

enum zarc_result zarc_cyclic_receive(struct zarc_cyclic_exchange *exchange,
    uint32_t now_ms, bool *accepted)
{
    if (!exchange || !accepted || !exchange->configured) return ZARC_INVALID;
    *accepted = false;
    if (!exchange->rx_started) {
        exchange->rx_started = true;
        exchange->rx_last_ms = now_ms;
        exchange->rx_baseline_ms = now_ms;
        add_saturated(&exchange->rx_count, 1u);
        *accepted = true;
        return ZARC_OK;
    }
    uint32_t age = 0;
    if (!elapsed(now_ms, exchange->rx_baseline_ms, &age)) return ZARC_UNAVAILABLE;
    if (!age) return ZARC_CONFLICT;
    if (age <= exchange->deadline_ms) {
        exchange->rx_last_ms = now_ms;
        exchange->rx_baseline_ms = now_ms;
        exchange->outage = 0;
        add_saturated(&exchange->rx_count, 1u);
        *accepted = true;
        return ZARC_OK;
    }
    /* The observation is older than the allocated deadline. It is refused,
     * every crossed deadline window is accounted, and the baseline moves to
     * the refused observation so one outage is not counted repeatedly. */
    account_outage(exchange, age);
    exchange->rx_baseline_ms = now_ms;
    exchange->outage = 0;
    return ZARC_EXPIRED;
}

static enum zarc_cyclic_availability classify(
    const struct zarc_cyclic_exchange *exchange, uint32_t now_ms, uint32_t *age)
{
    if (!exchange->configured || !exchange->rx_started) return ZARC_CYCLIC_STATE_ABSENT;
    uint32_t current = 0;
    if (!elapsed(now_ms, exchange->rx_last_ms, &current)) return ZARC_CYCLIC_STATE_ABSENT;
    if (age) *age = current;
    if (current <= exchange->deadline_ms) return ZARC_CYCLIC_STATE_VALID;
    return exchange->on_miss == ZARC_CYCLIC_HOLD ? ZARC_CYCLIC_STATE_STALE
                                                 : ZARC_CYCLIC_STATE_ABSENT;
}

enum zarc_cyclic_availability zarc_cyclic_availability(
    const struct zarc_cyclic_exchange *exchange, uint32_t now_ms, uint32_t *age_ms)
{
    if (!exchange) return ZARC_CYCLIC_STATE_ABSENT;
    return classify(exchange, now_ms, age_ms);
}

enum zarc_result zarc_cyclic_poll(struct zarc_cyclic_exchange *exchange,
    uint32_t now_ms)
{
    if (!exchange || !exchange->configured) return ZARC_INVALID;
    if (!exchange->rx_started) return ZARC_OK;
    uint32_t age = 0;
    if (!elapsed(now_ms, exchange->rx_baseline_ms, &age)) return ZARC_UNAVAILABLE;
    account_outage(exchange, age);
    return ZARC_OK;
}
