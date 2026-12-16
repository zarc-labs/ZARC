/* SPDX-License-Identifier: Apache-2.0 */
#ifndef FREERTOS_CONFIG_H
#define FREERTOS_CONFIG_H
#include <stdint.h>
void zarc_fail(void) __attribute__((noreturn));
#define configUSE_PREEMPTION 1
#define configUSE_IDLE_HOOK 0
#define configUSE_TICK_HOOK 0
#define configCPU_CLOCK_HZ 25000000UL
#define configTICK_RATE_HZ 1000U
#define configMAX_PRIORITIES 4
#define configMINIMAL_STACK_SIZE 128
#define configMAX_TASK_NAME_LEN 12
#define configUSE_16_BIT_TICKS 0
#define configTOTAL_HEAP_SIZE (16U * 1024U)
#define configSUPPORT_STATIC_ALLOCATION 0
#define configSUPPORT_DYNAMIC_ALLOCATION 1
#define configUSE_MUTEXES 0
#define configUSE_TIMERS 0
#define configUSE_CO_ROUTINES 0
#define configKERNEL_INTERRUPT_PRIORITY 255U
#define configMAX_SYSCALL_INTERRUPT_PRIORITY 4U
#define configASSERT(x) do { if (!(x)) zarc_fail(); } while (0)
#define INCLUDE_vTaskDelay 1
#define INCLUDE_vTaskSuspend 1
#endif
