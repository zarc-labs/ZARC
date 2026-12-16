# SPDX-License-Identifier: Apache-2.0
*** Settings ***
Library    Collections
Library    Process
Library    OperatingSystem
Library    String

*** Variables ***
${ROOT}    ${CURDIR}/../../..
${OUT}    ${ROOT}/build/lockstep-evidence
${FAIL_TOKEN}    (?<![A-Za-z0-9])FAIL(?![A-Za-z0-9])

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
    ${grant_text}=    Get File    ${OUT}/grants.txt
    ${uart_text}=    Get File    ${OUT}/native.uart
    ${grant_lines}=    Split To Lines    ${grant_text}
    ${uart_lines}=    Split To Lines    ${uart_text}
    # Each marker is one complete line of its own in simulation/renode/firmware/src/main.c
    # and simulation/providers/lockstep/main.cpp, so it is counted as a whole line
    # exactly once. A marker quoted inside another message cannot satisfy the run.
    # Count Values In List returns a count; a third argument is the start index, so
    # the result must be bound and compared for the check to assert anything.
    ${count}=    Count Values In List    ${grant_lines}    ZARC-LOCKSTEP CLOCK PASS
    Should Be Equal As Integers    ${count}    1
    FOR    ${marker}    IN    ZARC-SIL BOOT    ZARC-SIL CODEC ROUNDTRIP OK
    ...    ZARC-SIL TRUNCATED REJECTED    ZARC-SIL WAKE 3    ZARC-SIL SMOKE DONE
        ${count}=    Count Values In List    ${uart_lines}    ${marker}
        Should Be Equal As Integers    ${count}    1
    END
    # A standalone FAIL token in either retained record contradicts the passing
    # run, which is what the Python capture oracles already require.
    FOR    ${line}    IN    @{grant_lines}    @{uart_lines}
        Should Not Match Regexp    ${line}    ${FAIL_TOKEN}
    END
