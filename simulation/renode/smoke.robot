# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Same Target ELF Boots And Executes Fixture
    Execute Command          mach create "zarc-h743"
    Execute Command          machine LoadPlatformDescription @${CURDIR}/nucleo_h743zi.repl
    Execute Command          sysbus LoadELF @${CURDIR}/../../build/renode/zephyr/zephyr.elf
    Create Terminal Tester   sysbus.usart3
    Start Emulation
    Wait For Line On Uart    ZARC-SIL BOOT    timeout=30
    Wait For Line On Uart    ZARC-SIL CODEC ROUNDTRIP OK
    Wait For Line On Uart    ZARC-SIL TRUNCATED REJECTED
    Wait For Line On Uart    ZARC-SIL WAKE 1
    Wait For Line On Uart    ZARC-SIL WAKE 2
    Wait For Line On Uart    ZARC-SIL WAKE 3
    Wait For Line On Uart    ZARC-SIL SMOKE DONE
