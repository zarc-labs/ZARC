# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Watchdog Starvation Causes Firmware Restart
    Execute Command    mach create "watchdog"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/watchdog/zephyr/zephyr.elf
    # Retain physical flash boot vector across hardware-model reset.
    Execute Command    sysbus.cpu InitVectorTableOffset 0x08000000
    Create Log Tester    timeout=10    defaultPauseEmulation=True
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Wait For Line On Uart    ZARC-WDT BOOT    timeout=30
    FOR    ${i}    IN RANGE    5
        Wait For Line On Uart    ZARC-WDT FED ${i}
    END
    Wait For Line On Uart    ZARC-WDT STARVING
    Wait For Log Entry    Watchdog reset triggered!    timeout=10
    Wait For Line On Uart    ZARC-WDT BOOT    timeout=10
