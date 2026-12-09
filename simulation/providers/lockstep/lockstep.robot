# SPDX-License-Identifier: MIT
*** Settings ***
Library    Process
Library    OperatingSystem

*** Variables ***
${ROOT}    ${CURDIR}/../../..
${OUT}    ${ROOT}/build/lockstep-evidence

*** Test Cases ***
SIL Kit Grants Advance Exact Native Renode Clock
    Execute Command    mach create "h743"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/../../renode/nucleo_h743zi.repl
    Execute Command    sysbus LoadELF @${ROOT}/build/lockstep-firmware/zephyr/zephyr.elf
    Execute Command    emulation SetGlobalQuantum "0.000025"
    Execute Command    sysbus.usart3 CreateFileBackend @${OUT}/native.uart true
    Execute Command    emulation CreateExternalControlServer "zarc-clock" 3344
    ${result}=    Run Process    ${ROOT}/build/lockstep/zarc-lockstep    timeout=90s    on_timeout=kill    stdout=${OUT}/grants.txt    stderr=${OUT}/bridge-errors.txt
    Should Be Equal As Integers    ${result.rc}    0
    Execute Command    sysbus.usart3 CloseFileBackend @${OUT}/native.uart
    ${grant}=    Get File Lines    ${OUT}/grants.txt
    Should Contain    ${grant}    ZARC-LOCKSTEP CLOCK PASS
    ${uart}=    Get File Lines    ${OUT}/native.uart
    Should Contain    ${uart}    ZARC-SIL BOOT
    Should Contain    ${uart}    ZARC-SIL CODEC ROUNDTRIP OK
    Should Contain    ${uart}    ZARC-SIL TRUNCATED REJECTED
    Should Contain    ${uart}    ZARC-SIL WAKE 3
    Should Contain    ${uart}    ZARC-SIL SMOKE DONE
    Should Not Contain    ${uart}    ZARC-SIL CODEC FAIL
    Should Not Contain    ${uart}    ZARC-SIL LENGTH FAIL
