# SPDX-License-Identifier: Apache-2.0
*** Keywords ***
Create Node
    [Arguments]    ${role}
    Execute Command    mach create "${role}"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../../../../../simulation/renode/nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../../../build/core-binding/${role}/zephyr/zephyr.elf
    Execute Command    connector Connect sysbus.fdcan1 canHub
    Execute Command    sysbus.usart3 CreateFileBackend @${CURDIR}/../../../../../build/binding-evidence/${role}.uart true
    ${tester}=    Create Terminal Tester    sysbus.usart3    machine=${role}
    RETURN    ${tester}

*** Test Cases ***
Native Contract Request And Response Over Isolated CAN FD
    Execute Command    emulation CreateCANHub "canHub"
    Execute Command    emulation SetGlobalQuantum "0.000025"
    Execute Command    emulation SetGlobalSerialExecution True
    ${rx}=    Create Node    receiver
    ${tx}=    Create Node    client
    Wait For Line On Uart    ZARC-BIND RECEIVER PASS    testerId=${rx}    timeout=30
    Wait For Line On Uart    ZARC-BIND CLIENT PASS    testerId=${tx}    timeout=30
    Execute Command    mach set "receiver"
    Execute Command    sysbus.usart3 CloseFileBackend @${CURDIR}/../../../../../build/binding-evidence/receiver.uart
    Execute Command    mach set "client"
    Execute Command    sysbus.usart3 CloseFileBackend @${CURDIR}/../../../../../build/binding-evidence/client.uart
