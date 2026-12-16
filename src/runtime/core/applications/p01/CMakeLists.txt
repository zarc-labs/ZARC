# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(zarc_p01_controller)
target_include_directories(app PRIVATE ../../include)
target_sources(app PRIVATE src/main.c ../../src/core.c
    ../../src/native_app.c ../../src/native_observation.c ../../src/native_queue.c)
