# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(zarc_native_media)
option(ZARC_TDM "Four-channel PCM-short functional profile" OFF)
if(ZARC_TDM)
  target_compile_definitions(app PRIVATE ZARC_TDM=1)
endif()
target_sources(app PRIVATE src/main.c)
