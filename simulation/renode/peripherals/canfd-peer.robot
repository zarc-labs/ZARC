# SPDX-License-Identifier: Apache-2.0
*** Keywords ***
Create Node
    [Arguments]    ${name}
    Execute Command    mach create "${name}"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/canfd-peer/zephyr/zephyr.elf
    Execute Command    connector Connect sysbus.fdcan1 canHub
*** Test Cases ***
Two Native Nodes Receive Peer FD Payload
    Execute Command    emulation CreateCANHub "canHub"
    Execute Command    emulation SetGlobalQuantum "0.000025"
    Execute Command    emulation SetGlobalSerialExecution True
    Create Node    first
    Create Node    second
    ${first}=    Create Terminal Tester    sysbus.usart3    machine=first
    ${second}=    Create Terminal Tester    sysbus.usart3    machine=second
    Wait For Line On Uart    ZARC-FDPEER RX64 OK    testerId=${first}    timeout=60
    Wait For Line On Uart    ZARC-FDPEER RX64 OK    testerId=${second}    timeout=60
