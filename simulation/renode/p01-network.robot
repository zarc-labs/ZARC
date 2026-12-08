# SPDX-License-Identifier: MIT
*** Variables ***
${ROOT}    ${CURDIR}/../..
${TAP}    none
*** Keywords ***
Create Node
    [Arguments]    ${role}    ${hub}    ${zone}
    Execute Command    mach create "${role}"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${ROOT}/build/p01-network/${role}/zephyr/zephyr.elf
    Execute Command    connector Connect sysbus.fdcan1 ${hub}
    IF    ${zone}
        Execute Command    connector Connect sysbus.ethernet p01switch
    END
    ${uart}=    Create Terminal Tester    sysbus.usart3    machine=${role}    defaultPauseEmulation=true
    RETURN    ${uart}
Setup Topology
    Execute Command    emulation CreateCANHub "frontbus"
    Execute Command    emulation CreateCANHub "rearbus"
    Execute Command    emulation CreateSwitch "p01switch"
    Execute Command    emulation SetGlobalQuantum "0.000025"
    Execute Command    emulation SetGlobalSerialExecution True
Create Pair
    [Arguments]    ${zone}    ${edge}    ${hub}
    ${z}=    Create Node    ${zone}    ${hub}    ${True}
    ${e}=    Create Node    ${edge}    ${hub}    ${False}
    ${led}=    Create LED Tester    sysbus.gpioPortB.green    machine=${zone}
    Wait For Line On Uart    ZARC-P01-NET ${zone} READY runtime=1    testerId=${z}    timeout=90
    Wait For Line On Uart    ZARC-P01-NET ${edge} READY runtime=1    testerId=${e}    timeout=30
    Wait For Line On Uart    ZARC-P01-NET ${zone} STATE 0 seq=[0-9]+ delivered=[0-9]+    testerId=${z}    treatAsRegex=true    timeout=30
    Assert LED State    false    testerId=${led}
    RETURN    ${z}    ${e}    ${led}
Check Ack
    [Arguments]    ${zone}    ${uart}    ${value}
    Wait For Line On Uart    ZARC-P01-NET ${zone} HPC ACK ${value} seq=[0-9]+    testerId=${uart}    treatAsRegex=true    timeout=60
Check Peer
    [Arguments]    ${zone}    ${uart}    ${value}
    Wait For Line On Uart    ZARC-P01-NET ${zone} PEER ${value} seq=[0-9]+ delivered=[0-9]+    testerId=${uart}    treatAsRegex=true    timeout=60
Set Switch
    [Arguments]    ${zone}    ${edge}    ${uart}    ${led}    ${value}    ${hpc}
    Execute Command    mach set "${edge}"
    IF    ${value} == 1
        Execute Command    sysbus.gpioPortC.button Press
    ELSE
        Execute Command    sysbus.gpioPortC.button Release
    END
    Wait For Line On Uart    ZARC-P01-NET ${zone} STATE ${value} seq=[0-9]+ delivered=[0-9]+    testerId=${uart}    treatAsRegex=true    timeout=30
    IF    ${value} == 1
        Assert LED State    true    testerId=${led}
    ELSE
        Assert LED State    false    testerId=${led}
    END
    IF    ${hpc}
        Check Ack    ${zone}    ${uart}    ${value}
    END
Run Four
    [Arguments]    ${hpc}
    Setup Topology
    IF    ${hpc}
        Should Not Be Equal    ${TAP}    none
        Execute Command    emulation CreateTap "${TAP}" "tap" true
        Execute Command    connector Connect host.tap p01switch
    END
    ${front}    ${body}    ${fled}=    Create Pair    front    body    frontbus
    ${rear}    ${power}    ${rled}=    Create Pair    rear    power    rearbus
    IF    ${hpc}
        Check Ack    front    ${front}    0
        Check Ack    rear    ${rear}    0
    END
    Set Switch    front    body    ${front}    ${fled}    1    ${hpc}
    Check Peer    rear    ${rear}    1
    Assert LED State    false    testerId=${rled}
    Set Switch    rear    power    ${rear}    ${rled}    1    ${hpc}
    Check Peer    front    ${front}    1
    Assert LED State    true    testerId=${fled}
    Set Switch    front    body    ${front}    ${fled}    0    ${hpc}
    Check Peer    rear    ${rear}    0
    Assert LED State    true    testerId=${rled}
    Set Switch    rear    power    ${rear}    ${rled}    0    ${hpc}
    Check Peer    front    ${front}    0
    Assert LED State    false    testerId=${fled}
*** Test Cases ***
Two Actual Runtime Applications Communicate Over CAN FD
    [Tags]    embedded
    Setup Topology
    ${z}    ${e}    ${led}=    Create Pair    front    body    frontbus
    Set Switch    front    body    ${z}    ${led}    1    ${False}
    Set Switch    front    body    ${z}    ${led}    0    ${False}
Four Actual Runtime Applications On Independent CAN FD Segments
    [Tags]    embedded
    Run Four    ${False}
Four Native ECUs And Linux HPC Exchange Actual Ethernet Telemetry
    [Tags]    hpc
    Run Four    ${True}
