# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(zarc_con_023)
target_include_directories(app PRIVATE ../../include ../../tests)
target_sources(app PRIVATE src/main.c ../../src/cbor_schema.c)
