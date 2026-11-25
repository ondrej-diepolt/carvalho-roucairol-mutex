#!/usr/bin/env bash
# The FAQ topology test: the group shrinks from 5 nodes to 1 and grows back to 5. After every
# step all members increment at once, and the group and the value are checked.
# Usage: scripts/scenario_topology.sh [leave|kill]   (default leave)
#   leave – nodes leave gracefully, then join again
#   kill  – nodes are killed (one at a time), then revived and joined again
set -uo pipefail
source "$(dirname "$0")/common.sh"
MODE=${1:-leave}
case "$MODE" in leave | kill) ;; *) echo "usage: $0 [leave|kill]" >&2; exit 2 ;; esac
MEMBERS=(1 2 3 4 5)
EXPECTED=0

everybody_increments() {
    local n
    for n in "${MEMBERS[@]}"; do quiet "$n" POST increment & done
    wait
    EXPECTED=$((EXPECTED + ${#MEMBERS[@]}))
    show "${MEMBERS[@]}"
    check "group of ${#MEMBERS[@]}: nodes ${MEMBERS[*]}" group_is "${MEMBERS[@]}"
    check "they all read $EXPECTED" values_are "$EXPECTED" "${MEMBERS[@]}"
}

say "Start 5 fresh nodes, everybody increments"
fresh_nodes
everybody_increments

for victim in 3 1 5 2; do
    if [ "$MODE" = leave ]; then
        say "Node $victim leaves"
        quiet "$victim" POST leave
    else
        say "Node $victim is killed (the others notice when they increment)"
        quiet "$victim" POST kill
    fi
    remaining=()
    for n in "${MEMBERS[@]}"; do [ "$n" = "$victim" ] || remaining+=("$n"); done
    MEMBERS=("${remaining[@]}")
    everybody_increments
done

for pair in "1 4" "2 1" "3 2" "5 3"; do
    read -r newcomer member <<< "$pair"
    say "Node $newcomer joins through node $member"
    if [ "$MODE" = kill ]; then quiet "$newcomer" POST revive; fi
    check "join answered" quiet_ok "$newcomer" POST "join/$(ip_of "$member")/$(port_of "$member")"
    MEMBERS+=("$newcomer")
    everybody_increments
done
finish
