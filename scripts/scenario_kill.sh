#!/usr/bin/env bash
# Node 3 is killed while it holds the CS and two nodes wait for it. The others notice it on
# their own (by probing or a failed send), continue without it, and node 3 comes back with
# revive + join.
# Usage: scripts/scenario_kill.sh
set -uo pipefail
source "$(dirname "$0")/common.sh"
ALL=$(seq 1 "$(node_count)")

say "Start $(node_count) fresh nodes"
fresh_nodes

say "Node 3 enters the CS, nodes 1 and 2 want it too (increment)"
quiet 3 POST enter_cs
quiet 1 POST increment &
quiet 2 POST increment &
both_deferred() { [ "$(curl -s "$(url_of 3)/api/status" | json 'len(s["deferred"])')" = 2 ]; }
wait_until 10 both_deferred
show 1 2 3

say "Kill node 3 while it holds the CS"
quiet 3 POST kill
show 3

say "Nodes 1 and 2 notice it by probing (every 2 s) and get in"
start=$SECONDS
wait
echo "  took $((SECONDS - start)) s"
show $ALL
check "nodes 1, 2, 4, 5 read 2" values_are 2 1 2 4 5

say "Nodes 4 and 5 still list node 3 – they notice when they next talk to it"
quiet 4 POST increment
quiet 5 POST increment
show $ALL
check "nodes 1, 2, 4, 5 form the group" group_is 1 2 4 5
check "nodes 1, 2, 4, 5 read 4" values_are 4 1 2 4 5

say "How node 1 noticed (its log)"
grep -E "probe of|failed|removed" "$LOG_DIR/$(ip_of 1)_$(port_of 1).log" | sed 's/^/  /'

say "Revive node 3: it is alone until it joins again, here through node 5"
quiet 3 POST revive
show 3
check "node 3 joins through node 5" quiet_ok 3 POST "join/$(ip_of 5)/$(port_of 5)"

say "Everybody increments once more"
for n in $ALL; do quiet "$n" POST increment & done
wait
show $ALL
check "all five nodes form the group" group_is $ALL
check "every node reads 9" values_are 9 $ALL
finish
