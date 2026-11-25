#!/usr/bin/env bash
# Every node increments K times, all at the same time, with message delays. The result must be
# N*K on every node: increment is a read-modify-write in one CS, so no update is lost.
# Usage: scripts/scenario_counter.sh [K]      (default K=10)
set -uo pipefail
source "$(dirname "$0")/common.sh"
K=${1:-10}
ALL=$(seq 1 "$(node_count)")
N=$(node_count)

say "Start $N fresh nodes"
fresh_nodes

say "Give every node a different message delay (0, 20, 40, ... ms)"
for n in $ALL; do quiet "$n" POST "delay/$(((n - 1) * 20))"; done

say "Every node increments $K times, all nodes at once"
start=$SECONDS
for n in $ALL; do
    (for _ in $(seq 1 "$K"); do quiet "$n" POST increment; done) &
done
wait
echo "  took $((SECONDS - start)) s"
show $ALL

check "every node reads $((N * K))" values_are $((N * K)) $ALL
finish
