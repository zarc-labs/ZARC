# SPDX-License-Identifier: Apache-2.0
*** Settings ***
Library    Process
Library    OperatingSystem

*** Variables ***
${ROOT}    ${CURDIR}/../../..
${OUT}    ${ROOT}/build/runtime-combined-evidence

*** Test Cases ***
SIL Kit Relays Native Renode CAN Request To QEMU Guest Through Common Runtime
    Execute Command    emulation CreateCANHub "dataHub"
    Execute Command    mach create "h743-data"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../../renode/nucleo_h743zi.repl
    Execute Command    machine LoadPlatformDescriptionFromString "external_client_bus: CAN.CANExternalControlBus @ sysbus"
    Execute Command    connector Connect sysbus.fdcan1 dataHub
    Execute Command    connector Connect external_client_bus dataHub
    Execute Command    sysbus LoadELF @${ROOT}/build/lockstep-data-firmware/zephyr/zephyr.elf
    Execute Command    emulation SetGlobalQuantum "0.000025"
    Execute Command    sysbus.usart3 CreateFileBackend @${OUT}/native.uart true
    Execute Command    emulation CreateExternalControlServer "zarc-data" 3345
    ${result}=    Run Process    ${ROOT}/build/runtime-lockstep/zarc-runtime-combined    %{QEMU_BINARY}    ${ROOT}/build/runtime-qemu-firmware/zephyr/zephyr.elf    timeout=120s    on_timeout=kill    stdout=${OUT}/grants.txt    stderr=${OUT}/errors.txt
    Should Be Equal As Integers    ${result.rc}    0
    Execute Command    sysbus.usart3 CloseFileBackend @${OUT}/native.uart
    ${grants}=    Get File    ${OUT}/grants.txt
    Should Contain    ${grants}    ZARC-COMBINED PASS
    ${uart}=    Get File    ${OUT}/native.uart
    Should Contain    ${uart}    ZARC-SILKIT ECHO MATCHED
    Should Not Contain    ${uart}    ZARC-SILKIT FAIL
