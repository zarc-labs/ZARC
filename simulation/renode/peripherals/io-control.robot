# SPDX-License-Identifier: Apache-2.0
*** Settings ***
Library    OperatingSystem
Library    String

*** Variables ***
${PLAN}    ${CURDIR}/../../../build/matrix-evidence/io-plan.tsv
${CAPTURE}    ${CURDIR}/../../../build/matrix-evidence/io-native.uart

*** Test Cases ***
Run Configured Native IO Steps With Independent Model Assertions
    Execute Command    mach create "io-control"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    machine LoadPlatformDescription @${CURDIR}/dac-extension.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/io-control/zephyr/zephyr.elf
    Execute Command    sysbus.usart3 CreateFileBackend @${CAPTURE} true
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    ${led}=    Create LED Tester    sysbus.gpioPortB.green
    ${pwm_led}=    Create LED Tester    sysbus.gpioPortB.red
    Wait For Line On Uart    ZARC-IO READY    timeout=30
    ${plan_text}=    Get File    ${PLAN}
    @{lines}=    Split To Lines    ${plan_text}
    FOR    ${line}    IN    @{lines}
        ${seq}    ${button}    ${uv}    ${dac}    ${pwm}    ${delay}=    Split String    ${line}
        IF    int($button) == 1
            Execute Command    sysbus.gpioPortC.button Press
        ELSE
            Execute Command    sysbus.gpioPortC.button Release
        END
        Execute Command    sysbus.adcM1S2 SetVoltage ${uv} 15
        ${adc}=    Evaluate    {0:0,1650000:32768,3300000:65535}[int($uv)]
        # Renode Write Line To Uart appends CR, but the firmware commits a command only on LF.
        # Pace bytes across the guest's 1 ms polling interval instead of injecting a burst.
        Write Char Delay    0.002
        Write To Uart    ${seq} ${dac} ${pwm} ${delay}
        Write Code On Uart    10
        Wait For Line On Uart    ZARC-IO RESULT ${seq} ${button} ${adc} ${dac} ${pwm} [0-9]+ (UNUSED [0-9]+|UNAVAILABLE -?[0-9]+)    treatAsRegex=true    timeout=30
        ${expected_led}=    Evaluate    bool(int($button))
        Assert LED State    ${expected_led}    testerId=${led}
        Memory Should Be Equal    0x4000742C    ${dac}    DoubleWord
        IF    int($pwm) == 0
            Assert LED State    false    testerId=${pwm_led}
        ELSE
            ${on_time}=    Evaluate    int($pwm) * 0.02 / 10000
            ${off_time}=    Evaluate    0.02 - $on_time
            Assert LED Is Blinking    testDuration=1    onDuration=${on_time}    offDuration=${off_time}    tolerance=0.1    pauseEmulation=true    testerId=${pwm_led}
        END
    END
    Execute Command    sysbus.usart3 CloseFileBackend @${CAPTURE}
