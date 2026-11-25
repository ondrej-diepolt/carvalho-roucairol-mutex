#!/usr/bin/env bash
# Node 1 holds the CS while nodes 4, 2 and 3 ask for it, in this order. Shows the deferred
# requests and that the nodes enter in the order of their requests' (Lamport timestamp,
# node ID) – logical time, which may differ from the order in which they really asked.
# Usage: scripts/scenario_cs_order.sh
#   DELAY_NODE=<n> DELAY_MS=<ms> delays every message of one node (used by scenario_delay.sh).
set -uo pipefail
source "$(dirname "$0")/common.sh"
ASKING=(4 2 3)
TMP=$(mktemp -d)

say "Start $(node_count) fresh nodes"
fresh_nodes

if [ -n "${DELAY_NODE:-}" ]; then
    say "Node $DELAY_NODE: every message it sends is delayed by ${DELAY_MS} ms"
    quiet "$DELAY_NODE" POST "delay/$DELAY_MS"
fi

say "Node 1 enters the CS and stays inside"
quiet 1 POST enter_cs
show 1

say "Nodes ${ASKING[*]} ask for the CS (increment), in this order, 0.5 s apart"
for n in "${ASKING[@]}"; do
    curl -s -X POST -o "$TMP/$n" -w '%{time_total}' "$(url_of "$n")/api/increment" \
        > "$TMP/$n.time" &
    sleep 0.5
done
deferred_all() {
    [ "$(curl -s "$(url_of 1)/api/status" | json 'len(s["deferred"])')" = "${#ASKING[@]}" ]
}
wait_until 15 deferred_all
show 1 "${ASKING[@]}"

say "Node 1 leaves the CS: it replies to everybody it deferred"
quiet 1 POST leave_cs
wait

say "Order of the entries (the value an increment got tells when it entered)"
for n in "${ASKING[@]}"; do
    ts=$(grep -o "WANTED ts=[0-9]*" "$LOG_DIR/$(ip_of "$n")_$(port_of "$n").log" | tail -1 | cut -d= -f2)
    value=$(json 's["value"]' < "$TMP/$n")
    echo "$value $n $ts $(id_of "$n") $(cat "$TMP/$n.time")"
done | sort -n > "$TMP/entries"
while read -r value n ts id seconds; do
    printf '  entry %s: node %s (%s), request timestamp %s, answered after %.1f s\n' \
        "$value" "$n" "$id" "$ts" "$seconds"
done < "$TMP/entries"

by_entry=$(cut -d' ' -f2 "$TMP/entries" | tr '\n' ' ')
by_request=$(sort -k3,3n -k4,4 "$TMP/entries" | cut -d' ' -f2 | tr '\n' ' ')
check "entered in (timestamp, node ID) order: $by_request" [ "$by_entry" = "$by_request" ]
check "every node reads ${#ASKING[@]}" values_are "${#ASKING[@]}" $(seq 1 "$(node_count)")
rm -rf "$TMP"
finish
