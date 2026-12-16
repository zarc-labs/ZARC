# SPDX-License-Identifier: Apache-2.0
*** Settings ***
Library    OperatingSystem

*** Variables ***
${OBSERVED}    ${CURDIR}/../../../build/matrix-evidence/adc-observed.tsv

*** Test Cases ***
Controlled ADC1 Channel15 Voltage Produces Expected Counts
    Execute Command    mach create "adc-voltage"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/adc-voltage/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Wait For Line On Uart    ZARC-ADC READY    timeout=30
    Execute Command    sysbus.adcM1S2 SetVoltage 0 15
    Wait For Line On Uart    ZARC-ADC 0 0
    Create File    ${OBSERVED}    0\t0\n
    Execute Command    sysbus.adcM1S2 SetVoltage 1650000 15
    Wait For Line On Uart    ZARC-ADC 1 32768
    Append To File    ${OBSERVED}    1\t32768\n
    Execute Command    sysbus.adcM1S2 SetVoltage 3300000 15
    Wait For Line On Uart    ZARC-ADC 2 65535
    Append To File    ${OBSERVED}    2\t65535\n
