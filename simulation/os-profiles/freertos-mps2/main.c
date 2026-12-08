/* SPDX-License-Identifier: MIT */
#include <stdint.h>
#include "FreeRTOS.h"
#include "task.h"
#include "queue.h"
#define UART_DATA (*(volatile uint32_t *)0x40004000UL)
#define UART_STATE (*(volatile uint32_t *)0x40004004UL)
#define UART_CTRL (*(volatile uint32_t *)0x40004008UL)
#define UART_DIV (*(volatile uint32_t *)0x40004010UL)
static QueueHandle_t q;

static void line(const char *s)
{
    while (*s) {
        while (UART_STATE & 1U) {}
        UART_DATA = (uint32_t)*s++;
    }
    while (UART_STATE & 1U) {}
    UART_DATA = '\n';
    while (UART_STATE & 1U) {}
}

void zarc_fail(void)
{
    __asm volatile("cpsid i" ::: "memory");
    UART_DIV = 217U;
    UART_CTRL = 1U;
    line("ZARC-FREERTOS FAIL");
    for (;;) { __asm volatile("wfi"); }
}

static void producer(void *arg)
{
    (void)arg;
    for (uint32_t i = 1; i <= 3; ++i) {
        vTaskDelay(pdMS_TO_TICKS(10));
        configASSERT(xQueueSend(q, &i, 0) == pdPASS);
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
        configASSERT(xQueueReceive(q, &value, pdMS_TO_TICKS(100)) == pdPASS);
        configASSERT(value == i);
    }
    configASSERT(xTaskGetTickCount() - start >= pdMS_TO_TICKS(20));
    line("ZARC-FREERTOS SCHEDULED FIFO");
    start = xTaskGetTickCount();
    configASSERT(xQueueReceive(q, &value, pdMS_TO_TICKS(3)) != pdPASS);
    configASSERT(xTaskGetTickCount() - start >= pdMS_TO_TICKS(3));
    line("ZARC-FREERTOS TIMEOUT");
    line("ZARC-FREERTOS PASS");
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
    configASSERT(xQueueSend(q, &a, 0) == pdPASS);
    configASSERT(xQueueSend(q, &b, 0) == pdPASS);
    configASSERT(xQueueSend(q, &a, 0) != pdPASS);
    configASSERT(xQueueReceive(q, &v, 0) == pdPASS && v == a);
    configASSERT(xQueueReceive(q, &v, 0) == pdPASS && v == b);
    configASSERT(xQueueReceive(q, &v, 0) != pdPASS);
    line("ZARC-FREERTOS BOUNDED FIFO");
    configASSERT(xTaskCreate(producer, "producer", 256, NULL, 1, NULL) == pdPASS);
    configASSERT(xTaskCreate(consumer, "consumer", 256, NULL, 2, NULL) == pdPASS);
    vTaskStartScheduler();
    zarc_fail();
}
