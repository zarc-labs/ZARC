# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.20)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(zarc_p01_network)
if(NOT P01_ROLE MATCHES "^[1-4]$")
  message(FATAL_ERROR "P01_ROLE must identify exactly one controller (1..4)")
endif()
target_compile_definitions(app PRIVATE P01_ROLE=${P01_ROLE})
target_include_directories(app PRIVATE ../../include .)
target_sources(app PRIVATE src/main.c ../../src/core.c ../../src/native_app.c
    ../../src/native_observation.c ../../src/native_queue.c)

if(CONFIG_ZARC_P01_PERSIST_DIAG)
  target_sources(app PRIVATE src/journal.c)
endif()
