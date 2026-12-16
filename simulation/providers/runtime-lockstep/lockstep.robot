# SPDX-License-Identifier: Apache-2.0
*** Settings ***
Library    Process
Library    OperatingSystem

*** Variables ***
${ROOT}    ${CURDIR}/../../..
${OUT}    ${ROOT}/build/runtime-lockstep-evidence

*** Test Cases ***
Common Runtime Advances Exact Native Renode Clock Under SIL Kit Grants
    Execute Command    mach create "h743"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../../renode/nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${ROOT}/build/lockstep-firmware/zephyr/zephyr.elf
    Execute Command    emulation SetGlobalQuantum "0.000025"
    Execute Command    sysbus.usart3 CreateFileBackend @${OUT}/native.uart true
    Execute Command    emulation CreateExternalControlServer "zarc-runtime-clock" 3344
    ${result}=    Run Process    ${ROOT}/build/runtime-lockstep/zarc-runtime-lockstep    timeout=90s    on_timeout=kill    stdout=${OUT}/grants.txt    stderr=${OUT}/bridge-errors.txt
    Should Be Equal As Integers    ${result.rc}    0
    Execute Command    sysbus.usart3 CloseFileBackend @${OUT}/native.uart
    ${grant}=    Get File    ${OUT}/grants.txt
    Should Contain    ${grant}    ZARC-RUNTIME-LOCKSTEP PASS
    ${uart}=    Get File    ${OUT}/native.uart
    Should Contain    ${uart}    ZARC-SIL BOOT
    Should Contain    ${uart}    ZARC-SIL CODEC ROUNDTRIP OK
    Should Contain    ${uart}    ZARC-SIL TRUNCATED REJECTED
    Should Contain    ${uart}    ZARC-SIL WAKE 3
    Should Contain    ${uart}    ZARC-SIL SMOKE DONE
