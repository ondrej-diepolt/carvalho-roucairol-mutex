#!/usr/bin/env bash
# Stop all nodes started by start_nodes.sh, local and remote.
# Usage: scripts/stop_nodes.sh
set -uo pipefail
source "$(dirname "$0")/common.sh"

for file in "$PID_DIR"/*.pid; do
    [ -e "$file" ] || continue
    read -r first second third < "$file"
    if [ "$first" = remote ]; then
        # "remote <user@host> <tmux session>": ending the session ends the node in it.
        ssh "$second" "tmux kill-session -t $third" 2> /dev/null
    elif [ -n "${second:-}" ]; then
        # "<pid> <Windows pid>": the venv python.exe starts the real interpreter as a child,
        # so kill the whole process tree.
        taskkill //F //T //PID "$second" > /dev/null 2>&1
    else
        kill "$first" 2> /dev/null
    fi
    echo "stopped $(basename "$file" .pid)"
    rm -f "$file"
done
