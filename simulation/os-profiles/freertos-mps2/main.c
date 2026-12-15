/* SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include "FreeRTOS.h"
#include "task.h"
#include "queue.h"
#define UART_DATA (*(volatile uint32_t *)0x40004000UL)
#define UART_STATE (*(volatile uint32_t *)0x40004004UL)
#define UART_CTRL (*(volatile uint32_t *)0x40004008UL)
#define UART_DIV (*(volatile uint32_t *)0x40004010UL)
static QueueHandle_t q;

/* Bounded virtual UART polling, not a physical elapsed-time allocation. */
static int uart_ready(void)
{
    for (uint32_t attempts=0;attempts<1000000u;++attempts)
        if (!(UART_STATE&1U)) return 1;
    return 0;
}
static int line(const char *s)
{
    while (*s) {
        if (!uart_ready()) return 0;
        UART_DATA=(uint32_t)*s++;
    }
    if (!uart_ready()) return 0;
    UART_DATA='\n';
    return uart_ready();
}

_Noreturn void zarc_fail(void)
{
    __asm volatile("cpsid i" ::: "memory");
    UART_DIV = 217U;
    UART_CTRL = 1U;
    (void)line("ZARC-FREERTOS FAIL");
    for (;;) { __asm volatile("wfi"); }
}

/* configASSERT may compile to nothing, so an operation with an observable
 * effect is never an assert argument: the call runs first and only its result
 * is checked. The (void) uses keep the results referenced in that build. */
static void producer(void *arg)
{
    (void)arg;
    for (uint32_t i = 1; i <= 3; ++i) {
        vTaskDelay(pdMS_TO_TICKS(10));
        const BaseType_t sent = xQueueSend(q, &i, 0);
        (void) sent;
        configASSERT(sent == pdPASS);
    }
    vTaskSuspend(NULL);
    zarc_fail();
}

static void consumer(void *arg)
{
    (void)arg;
    TickType_t start = xTaskGetTickCount();
    uint32_t value = 0;
    for (uint32_t i = 1; i <= 3; ++i) {
        const BaseType_t received = xQueueReceive(q, &value, pdMS_TO_TICKS(100));
        (void) received;
        configASSERT(received == pdPASS);
        configASSERT(value == i);
    }
    const TickType_t elapsed = xTaskGetTickCount() - start;
    (void) elapsed;
    configASSERT(elapsed >= pdMS_TO_TICKS(20));
    if (!line("ZARC-FREERTOS SCHEDULED FIFO")) zarc_fail();
    start = xTaskGetTickCount();
    const BaseType_t drained = xQueueReceive(q, &value, pdMS_TO_TICKS(3));
    (void) drained;
    configASSERT(drained != pdPASS);
    const TickType_t waited = xTaskGetTickCount() - start;
    (void) waited;
    configASSERT(waited >= pdMS_TO_TICKS(3));
    if (!line("ZARC-FREERTOS TIMEOUT")) zarc_fail();
    if (!line("ZARC-FREERTOS PASS")) zarc_fail();
    vTaskSuspend(NULL);
    zarc_fail();
}

int main(void)
{
    UART_DIV = 217U;
    UART_CTRL = 1U;
    q = xQueueCreate(2, sizeof(uint32_t));
    configASSERT(q != NULL);
    uint32_t a = 41, b = 42, v = 0;
    const BaseType_t queued_a = xQueueSend(q, &a, 0);
    const BaseType_t queued_b = xQueueSend(q, &b, 0);
    const BaseType_t queued_full = xQueueSend(q, &a, 0);
    const BaseType_t read_a = xQueueReceive(q, &v, 0);
    (void) queued_a; (void) queued_b; (void) queued_full; (void) read_a;
    configASSERT(queued_a == pdPASS);
    configASSERT(queued_b == pdPASS);
    configASSERT(queued_full != pdPASS);
    configASSERT(read_a == pdPASS && v == a);
    const BaseType_t read_b = xQueueReceive(q, &v, 0);
    (void) read_b;
    configASSERT(read_b == pdPASS && v == b);
    const BaseType_t read_empty = xQueueReceive(q, &v, 0);
    (void) read_empty;
    configASSERT(read_empty != pdPASS);
    if (!line("ZARC-FREERTOS BOUNDED FIFO")) zarc_fail();
    const BaseType_t started_producer =
        xTaskCreate(producer, "producer", 256, NULL, 1, NULL);
    const BaseType_t started_consumer =
        xTaskCreate(consumer, "consumer", 256, NULL, 2, NULL);
    (void) started_producer; (void) started_consumer;
    configASSERT(started_producer == pdPASS);
    configASSERT(started_consumer == pdPASS);
    vTaskStartScheduler();
    zarc_fail();
}
