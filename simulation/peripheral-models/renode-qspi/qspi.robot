# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
External QSPI NOR survives adjacent sector erase
    Execute Command    mach create "qspi"
    Execute Command    machine LoadPlatformDescription @platforms/boards/stm32h7_renode_reference_platform.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-qspi/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart2    defaultPauseEmulation=true
    Wait For Line On Uart    ZARC-QSPI ERASE PROGRAM READ ISOLATION PASS    timeout=90
