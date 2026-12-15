# SPDX-License-Identifier: Apache-2.0
*** Keywords ***
Capture Scenario
    [Arguments]    ${name}
    Execute Command    mach create "${name}"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/integrated/zephyr/zephyr.elf
    Execute Command    sysbus.usart3 CreateFileBackend @${CURDIR}/../../../build/matrix-evidence/${name}.uart true
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Create LED Tester    sysbus.gpioPortB.green
    Wait For Line On Uart    ZARC-TWIN READY    timeout=30
    Execute Command    sysbus.adcM1S2 SetVoltage 1650000 15
    Wait For Line On Uart    ZARC-TWIN 0 [0-9]+ 0 0 32768 0    treatAsRegex=true
    Assert LED State    false
    Execute Command    sysbus.gpioPortC.button Press
    Wait For Line On Uart    ZARC-TWIN 1 [0-9]+ 1 1 32768 50    treatAsRegex=true
    Assert LED State    true
    Execute Command    sysbus.gpioPortC.button Release
    Wait For Line On Uart    ZARC-TWIN 2 [0-9]+ 0 0 32768 0    treatAsRegex=true
    Assert LED State    false
    Execute Command    sysbus.usart3 CloseFileBackend @${CURDIR}/../../../build/matrix-evidence/${name}.uart
*** Test Cases ***
Integrated Native Firmware Scenario A
    Capture Scenario    integrated-a
Integrated Native Firmware Scenario B
    Capture Scenario    integrated-b


Integrated Analog Stimulus Tracks Native GPIO And PWM Command
    Execute Command    mach create "integrated-sweep"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/integrated/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Create LED Tester    sysbus.gpioPortB.green
    Wait For Line On Uart    ZARC-TWIN READY    timeout=30
    Execute Command    sysbus.adcM1S2 SetVoltage 0 15
    Wait For Line On Uart    ZARC-TWIN 0 [0-9]+ 0 0 0 0    treatAsRegex=true
    Assert LED State    false
    Execute Command    sysbus.adcM1S2 SetVoltage 3300000 15
    Execute Command    sysbus.gpioPortC.button Press
    Wait For Line On Uart    ZARC-TWIN 1 [0-9]+ 1 1 65535 50    treatAsRegex=true
    Assert LED State    true
    Execute Command    sysbus.adcM1S2 SetVoltage 1650000 15
    Execute Command    sysbus.gpioPortC.button Release
    Wait For Line On Uart    ZARC-TWIN 2 [0-9]+ 0 0 32768 0    treatAsRegex=true
    Assert LED State    false
