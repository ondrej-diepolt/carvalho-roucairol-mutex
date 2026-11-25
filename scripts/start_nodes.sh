#!/usr/bin/env bash
# Start all nodes of nodes.conf.sh in the background: node 1 alone, the others joining it.
# A node on another machine (see nodes.vm.conf.sh) is started over ssh in a tmux session
# "node_<port>"; watch it with:  ssh -t dsv@<ip> tmux attach -t node_<port>   (detach: Ctrl+B, D)
# Usage: scripts/start_nodes.sh
set -euo pipefail
source "$(dirname "$0")/common.sh"

started() { curl -s -o /dev/null "$(url_of "$1")/api/status"; }

for n in $(seq 1 "$(node_count)"); do
    if started "$n"; then
        echo "node $n ($(id_of "$n")) is already running, run scripts/stop_nodes.sh first" >&2
        exit 1
    fi
done
mkdir -p "$PID_DIR"
rm -f "$PID_DIR"/*.pid  # left over from nodes that ended without stop_nodes.sh
in_group() { curl -s "$(url_of "$1")/api/status" | grep -q '"peers":{"'; }

for n in $(seq 1 "$(node_count)"); do
    ip=$(ip_of "$n"); port=$(port_of "$n")
    name="${ip}_${port}"
    args=("$ip" "$port")
    if [ "$n" -gt 1 ]; then args+=("$(ip_of 1)" "$(port_of 1)"); fi

    if is_remote "$n"; then
        # The node's output goes to the tmux window and to the .console file.
        ssh "$(ssh_of "$n")" "cd '$REMOTE_DIR' && mkdir -p logs && rm -f logs/$name.log \
            && tmux new-session -d -s node_$port \
               '.venv/bin/python -m cr_mutex ${args[*]} 2>&1 | tee logs/$name.console'"
        echo "remote $(ssh_of "$n") node_$port" > "$PID_DIR/$name.pid"
    else
        rm -f "$LOG_DIR/$name.log"  # a fresh log for every run
        cd "$ROOT"
        if [ -n "$WINDOWS" ]; then
            "$PYTHON" -m cr_mutex "${args[@]}" > "$LOG_DIR/$name.console" 2>&1 &
        else
            nohup "$PYTHON" -m cr_mutex "${args[@]}" > "$LOG_DIR/$name.console" 2>&1 &
        fi
        pid=$!
    fi

    if [ "$n" -eq 1 ]; then
        wait_until 15 started 1 || { echo "node 1 did not start" >&2; exit 1; }
    else
        wait_until 15 in_group "$n" || { echo "node $n did not join" >&2; exit 1; }
    fi
    if ! is_remote "$n"; then
        # Git Bash: stop_nodes.sh needs the Windows PID, read once the process surely runs.
        winpid=""
        if [ -n "$WINDOWS" ]; then winpid=$(cat "/proc/$pid/winpid"); fi
        echo "$pid $winpid" > "$PID_DIR/$name.pid"
    fi
    echo "node $n started: $(id_of "$n")$(is_remote "$n" && echo " (over ssh)")"
done
