# SPDX-License-Identifier: Apache-2.0
*** Settings ***
Library    Process
Library    OperatingSystem

*** Variables ***
${ROOT}    ${CURDIR}/../../..
${OUT}    ${ROOT}/build/lockstep-evidence

*** Test Cases ***
Coordinated SIL Kit Peer Exchanges Actual Native CAN Request And Response
    Execute Command    emulation CreateCANHub "dataHub"
    Execute Command    mach create "h743-data"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../../renode/nucleo_h743zi.repl
    Execute Command    machine LoadPlatformDescriptionFromString "external_client_bus: CAN.CANExternalControlBus @ sysbus"
    Execute Command    connector Connect sysbus.fdcan1 dataHub
    Execute Command    connector Connect external_client_bus dataHub
    Execute Command    sysbus LoadELF @${ROOT}/build/lockstep-data-firmware/zephyr/zephyr.elf
    Execute Command    emulation SetGlobalQuantum "0.000025"
    Execute Command    sysbus.usart3 CreateFileBackend @${OUT}/data-native.uart true
    Execute Command    emulation CreateExternalControlServer "zarc-data" 3345
    ${result}=    Run Process    ${ROOT}/build/lockstep/zarc-data-exchange    timeout=90s    on_timeout=kill    stdout=${OUT}/data-grants.txt    stderr=${OUT}/data-errors.txt
    Should Be Equal As Integers    ${result.rc}    0
    Execute Command    sysbus.usart3 CloseFileBackend @${OUT}/data-native.uart
    ${grants}=    Get File    ${OUT}/data-grants.txt
    Should Contain    ${grants}    ZARC-DATA EXCHANGE PASS
    ${uart}=    Get File    ${OUT}/data-native.uart
    Should Contain    ${uart}    ZARC-SILKIT ECHO MATCHED
    Should Not Contain    ${uart}    ZARC-SILKIT FAIL
