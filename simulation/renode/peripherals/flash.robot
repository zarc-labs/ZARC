# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Native flash fixture completes
    Execute Command    mach create "flash"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/flash/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Wait For Line On Uart    ZARC-FLASH ERASE WRITE READ ERASE OK    timeout=60
