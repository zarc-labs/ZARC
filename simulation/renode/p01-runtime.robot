# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Native P01 Controller Drives Physical Pin Mapping Through Runtime
    Execute Command    mach create "p01"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../build/p01/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    ${green}=    Create LED Tester    sysbus.gpioPortB.green
    ${red}=    Create LED Tester    sysbus.gpioPortB.red
    Wait For Line On Uart    ZARC-P01 READY runtime=1 services=2    timeout=30
    Wait For Line On Uart    ZARC-P01 STATE 1 input=0 delivered=1
    Assert LED State    false    testerId=${green}
    Assert LED State    false    testerId=${red}
    Execute Command    sysbus.gpioPortC.button Press
    Wait For Line On Uart    ZARC-P01 STATE 2 input=1 delivered=2
    Assert LED State    true    testerId=${green}
    Assert LED Is Blinking    testDuration=1    onDuration=0.01    offDuration=0.01    tolerance=0.1    pauseEmulation=true    testerId=${red}
    Execute Command    sysbus.gpioPortC.button Release
    Wait For Line On Uart    ZARC-P01 STATE 3 input=0 delivered=3
    Assert LED State    false    testerId=${green}
    Assert LED State    false    testerId=${red}
    Execute Command    sysbus.gpioPortC.button Press
    Wait For Line On Uart    ZARC-P01 STATE 4 input=1 delivered=4
    Assert LED State    true    testerId=${green}
    Execute Command    sysbus.gpioPortC.button Release
    Wait For Line On Uart    ZARC-P01 STATE 5 input=0 delivered=5
    Assert LED State    false    testerId=${green}
    Assert LED State    false    testerId=${red}
