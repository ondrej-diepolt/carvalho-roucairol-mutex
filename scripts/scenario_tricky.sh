#!/usr/bin/env bash
# The tricky case of Carvalho–Roucairol (docs/algorithm.md): a WANTED node holds a permission it
# did not ask for, receives an older REQUEST for it, gives it away (REPLY) and asks for it back
# (REQUEST with its original timestamp).
#   Node 3 takes the permission of pair {2,3} by using the CS once.
#   Node 1 holds the CS, so nobody can enter.
#   Node 2 (slow link) asks first -> smaller timestamp; node 3 asks after it -> larger timestamp.
#   Node 2's delayed REQUEST reaches node 3 while node 3 is WANTED: node 3 must yield.
# Usage: scripts/scenario_tricky.sh [ms]   (delay of node 2, default 1500)
set -uo pipefail
source "$(dirname "$0")/common.sh"
SLOW=2 HOLDER=3 DELAY_MS=${1:-1500}
TMP=$(mktemp -d)

say "Start $(node_count) fresh nodes"
fresh_nodes

say "Node $HOLDER uses the CS once (no write): it now holds the permission of pair {$SLOW,$HOLDER}"
quiet "$HOLDER" POST enter_cs
quiet "$HOLDER" POST leave_cs
# Node 2 sent its REPLY to node 3 and has been quiet since; node 3 received it, so its clock
# is ahead. This makes node 3's later request younger than node 2's.

say "Node 1 enters the CS and stays inside"
quiet 1 POST enter_cs
show 1 "$SLOW" "$HOLDER"

say "Node $SLOW: every message it sends is delayed by ${DELAY_MS} ms"
quiet "$SLOW" POST "delay/$DELAY_MS"

say "Node $SLOW asks for the CS (older request), node $HOLDER 0.5 s later (younger request)"
for n in "$SLOW" "$HOLDER"; do
    curl -s -X POST -o "$TMP/$n" "$(url_of "$n")/api/increment" &
    sleep 0.5
done

# Done once node 3 yielded and its re-request is deferred by node 2, and node 1 has both.
deferred_has() {  # deferred_has <node> <count>
    [ "$(curl -s "$(url_of "$1")/api/status" | json 'len(s["deferred"])')" = "$2" ]
}
wait_until 15 deferred_has "$SLOW" 1 && wait_until 15 deferred_has 1 2
show 1 "$SLOW" "$HOLDER"

say "Node $HOLDER's log: the tricky case"
log_of "$HOLDER" | grep -E "WANTED|recv REQUEST from $(id_of "$SLOW")|send (REPLY|REQUEST) to $(id_of "$SLOW")|yielded" \
    | sed 's/^/  /'

say "Node 1 leaves the CS: it replies to both"
quiet 1 POST leave_cs
wait

ts_of() { log_of "$1" | grep -o "WANTED ts=[0-9]*" | tail -1 | cut -d= -f2; }
ts_slow=$(ts_of "$SLOW") ts_holder=$(ts_of "$HOLDER")
entry_slow=$(json 's["value"]' < "$TMP/$SLOW")
entry_holder=$(json 's["value"]' < "$TMP/$HOLDER")
printf '  node %s: request ts=%s, entered as %s.\n' "$SLOW" "$ts_slow" "$entry_slow"
printf '  node %s: request ts=%s, entered as %s.\n' "$HOLDER" "$ts_holder" "$entry_holder"

check "node $SLOW's request is older (ts $ts_slow < $ts_holder)" [ "$ts_slow" -lt "$ts_holder" ]
check "node $HOLDER yielded to node $SLOW and requested again" \
    eval 'log_of "$HOLDER" | grep -q "yielded to older $(id_of "$SLOW")"'
check "node $SLOW entered first, node $HOLDER second" \
    [ "$entry_slow $entry_holder" = "1 2" ]
check "every node reads 2" values_are 2 $(seq 1 "$(node_count)")
rm -rf "$TMP"
finish
