# SPDX-License-Identifier: Apache-2.0
# Runtime driver, not an acceptance test or an independent verification oracle.
*** Settings ***
Library    p01_interactive_driver.py
*** Variables ***
${ROOT}    unset
${CONTROL}    unset
${LIFETIME}    60
*** Test Cases ***
Operate Native P01 Session
    Run Interactive P01    ${CONTROL}    ${ROOT}    ${LIFETIME}
