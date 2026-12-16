/* SPDX-License-Identifier: Apache-2.0 */
ENTRY(Reset_Handler)
MEMORY {
    ROM (rx) : ORIGIN = 0x00000000, LENGTH = 4M
    RAM (rwx) : ORIGIN = 0x20000000, LENGTH = 4M
}
__stack_top = ORIGIN(RAM) + LENGTH(RAM);
SECTIONS {
    .isr_vector : { KEEP(*(.isr_vector)) } > ROM
    .text : { *(.text*) *(.rodata*) } > ROM
    .ARM.extab : { *(.ARM.extab*) } > ROM
    .ARM.exidx : { __exidx_start = .; *(.ARM.exidx*) __exidx_end = .; } > ROM
    .data : { . = ALIGN(4); __data_start = .; *(.data*) . = ALIGN(4); __data_end = .; } > RAM AT > ROM
    __data_load = LOADADDR(.data);
    .bss (NOLOAD) : { . = ALIGN(4); __bss_start = .; *(.bss*) *(COMMON) . = ALIGN(4); __bss_end = .; } > RAM
    ASSERT(__bss_end <= __stack_top - 4096, "RAM overlaps reserved main/interrupt stack")
}
