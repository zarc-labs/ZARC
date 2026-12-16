# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
PWM Driver Configures Period And Emits Pin Activity
    Execute Command    mach create "pwm"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/pwm/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Create LED Tester    sysbus.gpioPortB.red
    Wait For Line On Uart    Done calibrating    timeout=30
    Wait For Line On Uart    Using period
    Assert LED State    true    timeout=3
    Assert LED State    false    timeout=3
