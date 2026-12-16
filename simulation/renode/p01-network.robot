# SPDX-License-Identifier: Apache-2.0
*** Settings ***
Library    OperatingSystem
Library    p01_plant.py
Library    p01_feedback.py
*** Variables ***
${ROOT}    ${CURDIR}/../..
${TAP}    none
${PLANT_OUT}    ${ROOT}/build/p01-plant-evidence
${P01_SCENARIO}    none
*** Keywords ***
Create Node
    [Arguments]    ${role}    ${hub}    ${zone}    ${image}=default
    IF    '${image}' == 'default'
        ${image}=    Set Variable    ${role}
    END
    Execute Command    mach create "${role}"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${ROOT}/build/p01-network/${image}/zephyr/zephyr.elf
    Execute Command    connector Connect sysbus.fdcan1 ${hub}
    IF    ${zone}
        Execute Command    connector Connect sysbus.ethernet p01switch
        Execute Command    sysbus.adcM1S2 SetVoltage 0 15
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
    [Arguments]    ${zone}    ${edge}    ${hub}    ${image}=default
    ${z}=    Create Node    ${zone}    ${hub}    ${True}    ${image}
    ${e}=    Create Node    ${edge}    ${hub}    ${False}
    ${led}=    Create LED Tester    sysbus.gpioPortB.green    machine=${zone}
    Wait For Line On Uart    ZARC-P01-NET ${zone} READY runtime=1    testerId=${z}    timeout=90
    Wait For Line On Uart    ZARC-P01-NET ${edge} READY runtime=1    testerId=${e}    timeout=30
    Wait For Line On Uart    ZARC-P01-METRIC ${edge} generation=1 elapsed_ms=[0-9]+ pending=0 peak=[1-4] capacity=4 stack_free=[0-9]+ refused=[0-9]+ expired=[0-9]+ dropped=[0-9]+    testerId=${e}    treatAsRegex=true    timeout=30
    Wait For Line On Uart    ZARC-P01-METRIC ${zone} generation=1 elapsed_ms=[0-9]+ pending=0 peak=[1-4] capacity=4 stack_free=[0-9]+ refused=[0-9]+ expired=[0-9]+ dropped=[0-9]+    testerId=${z}    treatAsRegex=true    timeout=30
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
Create Plant Node
    [Arguments]    ${role}    ${hub}    ${zone}    ${directory}    ${image}=default
    IF    '${image}' == 'default'
        ${image}=    Set Variable    ${role}
    END
    Execute Command    mach create "${role}"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${ROOT}/build/p01-network/${image}/zephyr/zephyr.elf
    Execute Command    connector Connect sysbus.fdcan1 ${hub}
    IF    ${zone}
        Execute Command    connector Connect sysbus.ethernet p01switch
        Execute Command    sysbus.adcM1S2 SetVoltage 0 15
    END
    Execute Command    sysbus.usart3 CreateFileBackend @${directory}/${role}.uart true
    ${uart}=    Create Terminal Tester    sysbus.usart3    machine=${role}    defaultPauseEmulation=true
    RETURN    ${uart}
Run Thermal Plant
    [Arguments]    ${hpc}    ${directory}
    Create Directory    ${directory}
    Start Plant    ${directory}/grants.jsonl
    Setup Topology
    IF    ${hpc}
        Should Not Be Equal    ${TAP}    none
        Execute Command    emulation CreateTap "${TAP}" "tap" true
        Execute Command    connector Connect host.tap p01switch
    END
    ${front}=    Create Plant Node    front    frontbus    ${True}    ${directory}
    ${rear}=    Create Plant Node    rear    rearbus    ${True}    ${directory}
    ${body}=    Create Plant Node    body    frontbus    ${False}    ${directory}
    ${power}=    Create Plant Node    power    rearbus    ${False}    ${directory}
    ${fled}=    Create LED Tester    sysbus.gpioPortB.green    machine=front
    ${rled}=    Create LED Tester    sysbus.gpioPortB.green    machine=rear
    ${fpwm}=    Create LED Tester    sysbus.gpioPortB.red    machine=front
    ${rpwm}=    Create LED Tester    sysbus.gpioPortB.red    machine=rear
    Wait For Line On Uart    ZARC-P01-NET front READY runtime=1    testerId=${front}    timeout=90
    Wait For Line On Uart    ZARC-P01-NET rear READY runtime=1    testerId=${rear}    timeout=90
    Wait For Line On Uart    ZARC-P01-NET body READY runtime=1    testerId=${body}    timeout=30
    Wait For Line On Uart    ZARC-P01-NET power READY runtime=1    testerId=${power}    timeout=30
    Begin Grant Timing
    IF    '${P01_SCENARIO}' == 'none'
        Execute Command    mach set "body"
        Execute Command    sysbus.gpioPortC.button Press
        Execute Command    mach set "power"
        Execute Command    sysbus.gpioPortC.button Press
        # Demand remains asserted. Thermal inhibition and recovery must be
        # produced by the actual firmware as the plant changes ADC voltage.
        FOR    ${expected}    IN    1    1    1    0    0    0    1
            ${fv}=    Sensor Voltage    front
            ${rv}=    Sensor Voltage    rear
            Execute Command    mach set "front"
            Execute Command    sysbus.adcM1S2 SetVoltage ${fv} 15
            Execute Command    mach set "rear"
            Execute Command    sysbus.adcM1S2 SetVoltage ${rv} 15
            Execute Command    emulation RunFor "1.0"
            IF    ${expected} == 1
                Assert LED State    true    testerId=${fled}
                Assert LED State    true    testerId=${rled}
                Assert LED Is Blinking    testDuration=0.1    onDuration=0.01    offDuration=0.01    tolerance=0.1    pauseEmulation=true    testerId=${fpwm}
                Assert LED Is Blinking    testDuration=0.1    onDuration=0.01    offDuration=0.01    tolerance=0.1    pauseEmulation=true    testerId=${rpwm}
            ELSE
                Assert LED State    false    testerId=${fled}
                Assert LED State    false    testerId=${rled}
                Assert LED State    false    testerId=${fpwm}
                Assert LED State    false    testerId=${rpwm}
            END
            ${f}=    Observe Sample    front    ${directory}/front.uart    1    ${expected}
            ${r}=    Observe Sample    rear    ${directory}/rear.uart    1    ${expected}
            Commit Grant    ${f}    ${r}    ${hpc}
        END
        Finish Plant    7
    ELSE
        @{grants}=    Configured Grants    ${P01_SCENARIO}
        FOR    ${grant}    IN    @{grants}
            Apply Configured Zone    front    body    ${grant}[samples][front]
            Apply Configured Zone    rear    power    ${grant}[samples][rear]
            Execute Command    emulation RunFor "1.0"
            ${f}=    Verify Configured Zone    front    ${fled}    ${fpwm}    ${directory}    ${grant}[samples][front]
            ${r}=    Verify Configured Zone    rear    ${rled}    ${rpwm}    ${directory}    ${grant}[samples][rear]
            Commit Grant    ${f}    ${r}    ${hpc}
        END
        ${count}=    Get Length    ${grants}
        Finish Plant    ${count}
    END
    FOR    ${role}    IN    front    rear    body    power
        Execute Command    mach set "${role}"
        Execute Command    sysbus.usart3 CloseFileBackend @${directory}/${role}.uart
    END
Apply Configured Zone
    [Arguments]    ${role}    ${edge}    ${expected}
    ${voltage}=    Sensor Voltage    ${role}
    Should Be Equal As Integers    ${voltage}    ${expected}[voltage_uv]
    Execute Command    mach set "${role}"
    Execute Command    sysbus.adcM1S2 SetVoltage ${voltage} 15
    Execute Command    mach set "${edge}"
    IF    ${expected}[demand] == 1
        Execute Command    sysbus.gpioPortC.button Press
    ELSE
        Execute Command    sysbus.gpioPortC.button Release
    END
Verify Configured Zone
    [Arguments]    ${role}    ${led}    ${pwm}    ${directory}    ${expected}
    IF    ${expected}[output] == 1
        Assert LED State    true    testerId=${led}
        Assert LED Is Blinking    testDuration=0.1    onDuration=0.01    offDuration=0.01    tolerance=0.1    pauseEmulation=true    testerId=${pwm}
    ELSE
        Assert LED State    false    testerId=${led}
        Assert LED State    false    testerId=${pwm}
    END
    ${sample}=    Observe Sample    ${role}    ${directory}/${role}.uart    ${expected}[demand]    ${expected}[output]
    RETURN    ${sample}
Run Feedback Fixture
    [Arguments]    ${profile}    @{sequence}
    ${directory}=    Set Variable    ${PLANT_OUT}/${profile}
    Create Directory    ${directory}
    Start Feedback    ${profile}    ${directory}/feedback.jsonl
    Setup Topology
    ${z}=    Create Plant Node    front    frontbus    ${True}    ${directory}    front-${profile}
    ${e}=    Create Plant Node    body    frontbus    ${False}    ${directory}
    ${led}=    Create LED Tester    sysbus.gpioPortB.green    machine=front
    ${pwm}=    Create LED Tester    sysbus.gpioPortB.red    machine=front
    Wait For Line On Uart    ZARC-P01-NET front READY runtime=1    testerId=${z}    timeout=90
    Wait For Line On Uart    ZARC-P01-NET body READY runtime=1    testerId=${e}    timeout=30
    Execute Command    mach set "body"
    Execute Command    sysbus.gpioPortC.button Press
    FOR    ${expected}    IN    @{sequence}
        ${voltage}=    Feedback Voltage
        Execute Command    mach set "front"
        Execute Command    sysbus.adcM1S2 SetVoltage ${voltage} 15
        Execute Command    emulation RunFor "1.0"
        IF    ${expected} == 1
            Assert LED State    true    testerId=${led}
            Assert LED Is Blinking    testDuration=0.1    onDuration=0.01    offDuration=0.01    tolerance=0.1    pauseEmulation=true    testerId=${pwm}
        ELSE
            Assert LED State    false    testerId=${led}
            Assert LED State    false    testerId=${pwm}
        END
        Commit Feedback    ${directory}/front.uart    ${expected}
    END
    Finish Feedback
    FOR    ${role}    IN    front    body
        Execute Command    mach set "${role}"
        Execute Command    sysbus.usart3 CloseFileBackend @${directory}/${role}.uart
    END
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

Four Native ECUs Close Thermal Feedback Through ADC And PWM
    [Tags]    embedded    plant-replay
    Run Thermal Plant    ${False}    ${PLANT_OUT}/embedded
Five Node Thermal Plant With Native HPC Logical Grant Barrier
    [Tags]    plant-hpc
    Run Thermal Plant    ${True}    ${PLANT_OUT}/hpc

Native Maintenance Hold Requires Fresh Zero Demand Before Recovery
    [Tags]    embedded
    Setup Topology
    ${z}    ${e}    ${led}=    Create Pair    front    body    frontbus
    Set Switch    front    body    ${z}    ${led}    1    ${False}
    Execute Command    mach set "front"
    Execute Command    sysbus.gpioPortC.button Press
    Wait For Line On Uart    ZARC-P01-LIFE front HOLD reason=1    testerId=${z}    timeout=10
    Wait For Line On Uart    ZARC-P01-DIAG front kind=0 code=100 value=1 tick=[0-9]+ epoch=[0-9]+    testerId=${z}    treatAsRegex=true
    Assert LED State    false    testerId=${led}
    Execute Command    mach set "front"
    Execute Command    sysbus.gpioPortC.button Release
    Execute Command    emulation RunFor "1.0"
    Assert LED State    false    testerId=${led}
    Execute Command    mach set "body"
    Execute Command    sysbus.gpioPortC.button Release
    Wait For Line On Uart    ZARC-P01-LIFE front REARM seq=[0-9]+    testerId=${z}    treatAsRegex=true    timeout=10
    Assert LED State    false    testerId=${led}
    Set Switch    front    body    ${z}    ${led}    1    ${False}
    Set Switch    front    body    ${z}    ${led}    0    ${False}

Native Configuration Variant Changes PWM Without Changing Domain Source
    [Tags]    embedded
    Setup Topology
    ${z}    ${e}    ${led}=    Create Pair    front    body    frontbus    front-variant
    ${pwm}=    Create LED Tester    sysbus.gpioPortB.red    machine=front
    Set Switch    front    body    ${z}    ${led}    1    ${False}
    Assert LED Is Blinking    testDuration=0.1    onDuration=0.005    offDuration=0.015    tolerance=0.1    pauseEmulation=true    testerId=${pwm}
    Set Switch    front    body    ${z}    ${led}    0    ${False}
    Assert LED State    false    testerId=${pwm}

Native Supply Voltage Feedback Inhibits And Recovers Selected Load
    [Tags]    embedded
    Run Feedback Fixture    supply    1    0    1    0    1    0
Native Position Feedback Closes Spring Return Actuator Loop
    [Tags]    embedded
    Run Feedback Fixture    position    1    1    1    1    0    0    0    0    1

Native CAN Loss Requires Fresh Zero Demand Before Recovery
    [Tags]    embedded
    Setup Topology
    ${z}    ${e}    ${led}=    Create Pair    front    body    frontbus
    Set Switch    front    body    ${z}    ${led}    1    ${False}
    Execute Command    mach set "front"
    Execute Command    connector Disconnect sysbus.fdcan1 frontbus
    Wait For Line On Uart    ZARC-P01-LIFE front HOLD reason=2    testerId=${z}    timeout=10
    Wait For Line On Uart    ZARC-P01-DIAG front kind=0 code=100 value=2 tick=[0-9]+ epoch=[0-9]+    testerId=${z}    treatAsRegex=true
    Assert LED State    false    testerId=${led}
    Execute Command    mach set "front"
    Execute Command    connector Connect sysbus.fdcan1 frontbus
    Execute Command    emulation RunFor "1.0"
    Assert LED State    false    testerId=${led}
    Execute Command    mach set "body"
    Execute Command    sysbus.gpioPortC.button Release
    Wait For Line On Uart    ZARC-P01-LIFE front REARM seq=[0-9]+    testerId=${z}    treatAsRegex=true    timeout=10
    Assert LED State    false    testerId=${led}
    Set Switch    front    body    ${z}    ${led}    1    ${False}
    Set Switch    front    body    ${z}    ${led}    0    ${False}
