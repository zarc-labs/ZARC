# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Board I2C1 Receives Known Mock Peripheral Bytes
    Execute Command    mach create "i2c"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    machine LoadPlatformDescriptionFromString "fixture: Mocks.DummyI2CSlave @ i2c1 0x42"
    Execute Command    sysbus.i2c1.fixture EnqueueResponseByte 0x2a
    Execute Command    sysbus.i2c1.fixture EnqueueResponseByte 0x95
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/i2c/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Wait For Line On Uart    ZARC-I2C READY    timeout=30
    Wait For Line On Uart    ZARC-I2C RESPONSE MATCHED
