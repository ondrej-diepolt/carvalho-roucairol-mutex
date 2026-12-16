#!/usr/bin/env bash
# The CS order scenario with node 2 slowed down: every message it sends waits 1000 ms.
# Its requests arrive late, but the order still follows the requests' (timestamp, node ID).
# Usage: scripts/scenario_delay.sh [ms]       (default 1000)
SCENARIO=scenario_delay DELAY_NODE=2 DELAY_MS=${1:-1000} exec "$(dirname "$0")/scenario_cs_order.sh"
