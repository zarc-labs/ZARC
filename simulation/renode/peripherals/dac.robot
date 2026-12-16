# SPDX-License-Identifier: Apache-2.0
*** Settings ***
Library    OperatingSystem

*** Variables ***
${OBSERVED}    ${CURDIR}/../../../build/matrix-evidence/dac-observed.tsv

*** Test Cases ***
Native DAC Driver Updates Independent Output Register
    Execute Command    mach create "dac"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    machine LoadPlatformDescription @${CURDIR}/dac-extension.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/dac/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Wait For Line On Uart    ZARC-DAC READY    timeout=30
    Wait For Line On Uart    ZARC-DAC 0 0
    Memory Should Be Equal    0x4000742C    0    DoubleWord
    Create File    ${OBSERVED}    0\t0\n
    Wait For Line On Uart    ZARC-DAC 1 2048
    Memory Should Be Equal    0x4000742C    2048    DoubleWord
    Append To File    ${OBSERVED}    1\t2048\n
    Wait For Line On Uart    ZARC-DAC 2 4095
    Memory Should Be Equal    0x4000742C    4095    DoubleWord
    Append To File    ${OBSERVED}    2\t4095\n
    Wait For Line On Uart    ZARC-DAC RANGE REJECTED
    Memory Should Be Equal    0x4000742C    4095    DoubleWord
