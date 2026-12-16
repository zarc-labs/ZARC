# SPDX-License-Identifier: Apache-2.0
*** Settings ***
Library    OperatingSystem

*** Variables ***
${VARIANT}    baseline
${DUTY}    50
${ROOT}    ${CURDIR}/../..
${EVIDENCE}    ${ROOT}/build/vehicle-evidence

*** Keywords ***
Create Node
    [Arguments]    ${role}    ${run}
    Execute Command    mach create "${role}"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../renode/nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${ROOT}/build/vehicle/${role}/zephyr/zephyr.elf
    Execute Command    connector Connect sysbus.fdcan1 canHub
    Execute Command    sysbus.usart3 CreateFileBackend @${EVIDENCE}/${run}/${role}.uart true
    ${tester}=    Create Terminal Tester    sysbus.usart3    machine=${role}    defaultPauseEmulation=true
    RETURN    ${tester}

Capture Vehicle
    [Arguments]    ${run}
    Create Directory    ${EVIDENCE}/${run}
    Execute Command    emulation CreateCANHub "canHub"
    Execute Command    emulation SetGlobalQuantum "0.000025"
    Execute Command    emulation SetGlobalSerialExecution True
    ${gateway}=    Create Node    gateway    ${run}
    ${body}=    Create Node    body    ${run}
    ${observer}=    Create Node    observer    ${run}
    ${sensor}=    Create Node    sensor    ${run}
    ${led}=    Create LED Tester    sysbus.gpioPortB.green    machine=body
    Wait For Line On Uart    ZARC-VEH READY gateway    testerId=${gateway}    timeout=30
    Wait For Line On Uart    ZARC-VEH READY body    testerId=${body}    timeout=30
    Wait For Line On Uart    ZARC-VEH READY observer    testerId=${observer}    timeout=30
    Wait For Line On Uart    ZARC-VEH READY sensor    testerId=${sensor}    timeout=30
    Wait For Line On Uart    ZARC-VEH REJECT gateway malformed    testerId=${gateway}    timeout=15
    Wait For Line On Uart    ZARC-VEH body 0 [0-9]+ 0 0    testerId=${body}    treatAsRegex=true
    Assert LED State    false    testerId=${led}
    Execute Command    mach set "sensor"
    Execute Command    sysbus.gpioPortC.button Press
    Wait For Line On Uart    ZARC-VEH body 1 [0-9]+ 1 ${DUTY}    testerId=${body}    treatAsRegex=true
    Assert LED State    true    testerId=${led}
    Execute Command    mach set "sensor"
    Execute Command    sysbus.gpioPortC.button Release
    Wait For Line On Uart    ZARC-VEH body 2 [0-9]+ 0 0    testerId=${body}    treatAsRegex=true
    Assert LED State    false    testerId=${led}
    Wait For Line On Uart    ZARC-VEH DONE sensor    testerId=${sensor}
    Wait For Line On Uart    ZARC-VEH DONE gateway    testerId=${gateway}
    Wait For Line On Uart    ZARC-VEH DONE observer    testerId=${observer}
    Wait For Line On Uart    ZARC-VEH DONE body    testerId=${body}
    FOR    ${role}    IN    sensor    gateway    body    observer
        Execute Command    mach set "${role}"
        Execute Command    sysbus.usart3 CloseFileBackend @${EVIDENCE}/${run}/${role}.uart
    END

*** Test Cases ***
Run A Native Four Node Scenario
    Capture Vehicle    a
Run B Native Four Node Scenario
    Capture Vehicle    b
