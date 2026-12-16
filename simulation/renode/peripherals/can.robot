# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Native FDCAN Controller Receives Ordered Classic CAN Loopback
    Execute Command    mach create "can"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/can/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Wait For Line On Uart    Counter received: 0    timeout=30
    Wait For Line On Uart    Counter received: 1
    Wait For Line On Uart    Counter received: 2
