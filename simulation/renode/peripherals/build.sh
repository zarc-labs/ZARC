#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
case "${1:?scenario required}" in
  gpio) source="$GITHUB_WORKSPACE/simulation/renode/peripherals/gpio" ;;
  pwm) source="$ZEPHYR_BASE/samples/basic/blinky_pwm" ;;
  watchdog) source="$GITHUB_WORKSPACE/simulation/renode/peripherals/watchdog" ;;
  can) source="$ZEPHYR_BASE/samples/drivers/can/counter" ;;
  can-network) source="$ZEPHYR_BASE/samples/drivers/can/counter" ;;
  canfd|flash|i2c|spi|adc-voltage|pwm-duty|canfd-peer|integrated|silkit|dac|io-control) source="$GITHUB_WORKSPACE/simulation/renode/peripherals/$1" ;;
  adc) source="$ZEPHYR_BASE/tests/drivers/adc/adc_api" ;;
  ethernet-server) source="$ZEPHYR_BASE/samples/net/sockets/echo_server" ;;
  ethernet-client) source="$ZEPHYR_BASE/samples/net/sockets/echo_client" ;;
  *) echo "Unknown scenario" >&2; exit 2 ;;
esac
out="$GITHUB_WORKSPACE/build/renode-matrix/$1"
if [[ "$1" == can-network ]]; then
  west build -p always -b nucleo_h743zi "$source" -d "$out" -- -DCONFIG_LOOPBACK_MODE=n
else
  west build -p always -b nucleo_h743zi "$source" -d "$out"
fi
sha256sum "$out/zephyr/zephyr.elf" > "$out/elf.sha256"
