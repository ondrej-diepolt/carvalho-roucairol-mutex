#!/usr/bin/env bash
# Stop all nodes started by start_nodes.sh.
# Usage: scripts/stop_nodes.sh
set -uo pipefail
source "$(dirname "$0")/common.sh"

for file in "$PID_DIR"/*.pid; do
    [ -e "$file" ] || continue
    read -r pid winpid < "$file"
    if [ -n "${winpid:-}" ]; then
        # Windows: the venv python.exe starts the real interpreter as a child, kill the tree.
        taskkill //F //T //PID "$winpid" > /dev/null 2>&1
    else
        kill "$pid" 2> /dev/null
    fi
    echo "stopped $(basename "$file" .pid)"
    rm -f "$file"
done
