/* SPDX-License-Identifier: Apache-2.0 */
.syntax unified
.cpu cortex-m3
.thumb
.section .isr_vector,"a",%progbits
.align 7
.word __stack_top
.word Reset_Handler
.word zarc_fail /* NMI */
.word zarc_fail /* HardFault */
.word zarc_fail /* MemManage */
.word zarc_fail /* BusFault */
.word zarc_fail /* UsageFault */
.word 0, 0, 0, 0
.word vPortSVCHandler
.word zarc_fail /* DebugMon */
.word 0
.word xPortPendSVHandler
.word xPortSysTickHandler
.rept 64
.word zarc_fail
.endr
.section .text.Reset_Handler,"ax",%progbits
.global Reset_Handler
.thumb_func
Reset_Handler:
    ldr r0, =__data_load
    ldr r1, =__data_start
    ldr r2, =__data_end
1:  cmp r1, r2
    bhs 2f
    ldr r3, [r0], #4
    str r3, [r1], #4
    b 1b
2:  ldr r1, =__bss_start
    ldr r2, =__bss_end
    movs r3, #0
3:  cmp r1, r2
    bhs 4f
    str r3, [r1], #4
    b 3b
4:  bl main
    b zarc_fail
