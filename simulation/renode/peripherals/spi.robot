# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Native SPI1 Receives Ordered Mock Bytes
    Execute Command    mach create "spi"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    machine LoadPlatformDescription @${CURDIR}/spi-extension.repl
    Execute Command    sysbus.spi1.fixture EnqueueValue 0xa1
    Execute Command    sysbus.spi1.fixture EnqueueValue 0xb2
    Execute Command    sysbus.spi1.fixture EnqueueValue 0xc3
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/spi/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Wait For Line On Uart    ZARC-SPI RESPONSE MATCHED    timeout=30
