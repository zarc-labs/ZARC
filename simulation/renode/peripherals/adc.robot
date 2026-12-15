# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Native ADC API Suite Completes
    Execute Command    mach create "adc"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../../build/renode-matrix/adc/zephyr/zephyr.elf
    Create Terminal Tester    sysbus.usart3    defaultPauseEmulation=true
    Wait For Line On Uart    PROJECT EXECUTION SUCCESSFUL    timeout=120
