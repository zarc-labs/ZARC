# SPDX-License-Identifier: Apache-2.0
*** Keywords ***
Create Connected Node
    [Arguments]    ${name}    ${image}
    Execute Command    mach create "${name}"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/${image}/zephyr/zephyr.elf
    Execute Command    connector Connect sysbus.ethernet switch

*** Test Cases ***
Two Native Network Stacks Exchange Echo Payload
    Execute Command    emulation CreateSwitch "switch"
    Create Connected Node    server    ethernet-server
    ${server}=    Create Terminal Tester    sysbus.usart3    machine=server    defaultPauseEmulation=true
    Wait For Line On Uart    Run echo server    testerId=${server}    timeout=90
    Wait For Line On Uart    Waiting for TCP connection    testerId=${server}    timeout=90
    # Second native listener must be ready before starting the peer.
    Wait For Line On Uart    Waiting for TCP connection    testerId=${server}    timeout=90
    Create Connected Node    client    ethernet-client
    ${client}=    Create Terminal Tester    sysbus.usart3    machine=client    defaultPauseEmulation=true
    # Zephyr v4.2.0 increments this counter only after comparing the complete
    # returned payload. The per-response debug marker is conditional on
    # PRINT_PROGRESS and was absent in the otherwise successful exchange.
    Wait For Line On Uart    IPv4 TCP: Exchanged [1-9][0-9]*000 packets    testerId=${client}    treatAsRegex=true    timeout=30
    Wait For Line On Uart    IPv6 TCP: Exchanged [1-9][0-9]*000 packets    testerId=${client}    treatAsRegex=true    timeout=30
