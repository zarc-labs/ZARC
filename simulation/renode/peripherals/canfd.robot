# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Native canfd fixture completes
    Execute Command    mach create "canfd"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/canfd/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Wait For Line On Uart    ZARC-CANFD 64 BYTE ROUNDTRIP OK    timeout=60
