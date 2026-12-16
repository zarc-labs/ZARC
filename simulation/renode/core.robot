# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Native Portable Core Executes Bounded Conformance Fixtures
    Execute Command    mach create "core"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../build/native-core/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3
    Wait For Line On Uart    ZARC-CORE PASS    timeout=30
    Wait For Line On Uart    ZARC-RT-017 native ISR coalescing and overflow PASS    timeout=10
    Wait For Line On Uart    ZARC-CORE EXIT 0    timeout=10
