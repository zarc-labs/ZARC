# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20.0)
if(NOT DEFINED ZEPHYR_BASE)
  set(ZEPHYR_BASE "$ENV{ZEPHYR_BASE}")
endif()
if(NOT EXISTS "${ZEPHYR_BASE}/tests/drivers/mspi/flash/boards/native_sim.overlay")
  message(FATAL_ERROR "Set ZEPHYR_BASE to the pinned Zephyr 4.2.0 checkout")
endif()
# Reuse the exact upstream quad/octal device definitions instead of copying them.
set(DTC_OVERLAY_FILE "${ZEPHYR_BASE}/tests/drivers/mspi/flash/boards/native_sim.overlay")
find_package(Zephyr REQUIRED HINTS ${ZEPHYR_BASE})
project(zarc_mspi_native)
target_sources(app PRIVATE main.c)
