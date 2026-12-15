# SPDX-License-Identifier: Apache-2.0
*** Test Cases ***
Generated ECU composition matches local expected result
    Execute Command    mach create "generated-ecu"
    Execute Command    machine LoadPlatformDescription @${BOARD}
    Execute Command    sysbus LoadELF @${ELF}
    Create Terminal Tester    sysbus.usart3
    Wait For Line On Uart    ${EXPECTED}    timeout=30
