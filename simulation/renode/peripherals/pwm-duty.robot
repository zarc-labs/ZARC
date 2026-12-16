# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Observe Virtual PWM Duty Cycle
    Execute Command    mach create "pwm-duty"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/pwm-duty/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Create LED Tester    sysbus.gpioPortB.red
    Wait For Line On Uart    ZARC-PWM READY 20ms 50pct    timeout=30
    Assert LED Is Blinking    testDuration=1    onDuration=0.01    offDuration=0.01    tolerance=0.1    pauseEmulation=true
