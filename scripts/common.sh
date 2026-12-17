# Shared helpers, sourced by the other scripts. Nodes are numbered 1..N as in nodes.conf.sh.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# NODES_CONF picks another address list, e.g. scripts/nodes.vm.conf.sh (relative to the project).
NODES_CONF=${NODES_CONF:-scripts/nodes.conf.sh}
[ -f "$NODES_CONF" ] || NODES_CONF="$ROOT/$NODES_CONF"
SSH_USER="" LOCAL_IP="" REMOTE_DIR=dsva
source "$NODES_CONF"
LOG_DIR="$ROOT/logs"
PID_DIR="$LOG_DIR/pids"

WINDOWS=""
case "$(uname -s)" in MINGW* | MSYS* | CYGWIN*) WINDOWS=1 ;; esac

if [ -x "$ROOT/.venv/bin/python" ]; then
    PYTHON="$ROOT/.venv/bin/python"
elif [ -x "$ROOT/.venv/Scripts/python.exe" ]; then
    PYTHON="$ROOT/.venv/Scripts/python.exe"
else
    PYTHON=python3
fi

ip_of()   { local a=(${NODES[$(($1 - 1))]}); echo "${a[0]}"; }
port_of() { local a=(${NODES[$(($1 - 1))]}); echo "${a[1]}"; }
id_of()   { echo "$(ip_of "$1"):$(port_of "$1")"; }
url_of()  { echo "http://$(id_of "$1")"; }
node_count() { echo "${#NODES[@]}"; }

# is_remote <node>: the node runs on another machine and is started over ssh.
is_remote() {
    local ip; ip=$(ip_of "$1")
    [ -n "$SSH_USER" ] && [ "$ip" != "$LOCAL_IP" ] && [[ $ip != 127.* ]]
}
ssh_of() { echo "$SSH_USER@$(ip_of "$1")"; }

# log_of <node>: print the node's log, wherever the node runs.
log_of() {
    local file; file="$(ip_of "$1")_$(port_of "$1").log"
    if is_remote "$1"; then
        ssh "$(ssh_of "$1")" "cat '$REMOTE_DIR/logs/$file'"
    else
        cat "$LOG_DIR/$file"
    fi
}

# api <node> <METHOD> <path>: call the control API, print the JSON answer and the HTTP status.
api() {
    curl -s -X "$2" -w "  [HTTP %{http_code}]\n" "$(url_of "$1")/api/$3"
}

# quiet <node> <METHOD> <path>: the same, printing nothing.
quiet() {
    curl -s -o /dev/null -X "$2" "$(url_of "$1")/api/$3"
}

# quiet_ok <node> <METHOD> <path>: the same, succeeding only if the node answered 200.
quiet_ok() {
    [ "$(curl -s -o /dev/null -w '%{http_code}' -X "$2" "$(url_of "$1")/api/$3")" = 200 ]
}

# wait_until <seconds> <command...>: retry the command until it succeeds.
wait_until() {
    local deadline=$((SECONDS + $1)); shift
    until "$@"; do
        if [ "$SECONDS" -ge "$deadline" ]; then return 1; fi
        sleep 0.2
    done
}

say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

# --- for the scenarios ---

# fresh_nodes: stop whatever runs and start all nodes again, with empty logs.
fresh_nodes() {
    "$ROOT/scripts/stop_nodes.sh" > /dev/null
    "$ROOT/scripts/start_nodes.sh"
}

# json <python expression over s>: read JSON on stdin, print the expression.
json() { "$PYTHON" -c "import json, sys; s = json.load(sys.stdin); print($1)"; }

value_of() { curl -s "$(url_of "$1")/api/read" | json 's["value"]'; }

# show <node...>: one status line per node.
show() {
    local n numbers=""  # numbers: Python dict literal "IP:port" -> node number
    for n in $(seq 1 "$(node_count)"); do numbers+="'$(id_of "$n")': $n, "; done
    for n in "$@"; do
        printf '  node %s  ' "$n"
        curl -s "$(url_of "$n")/api/status" | json "
            f'{s[\"id\"]:<20} {s[\"state\"]:<6} value={s[\"value\"]:<3} '
            f'peers={len(s[\"peers\"])} (holds {sum(s[\"peers\"].values())})  '
            f'deferred={[{$numbers}.get(d, d) for d in s[\"deferred\"]]}'
            + ('  KILLED' if s['killed'] else '')"
    done
}

# check <description> <command...>: run the command, print OK or FAILED, remember failures.
FAILURES=0
check() {
    local description=$1; shift
    if "$@"; then
        printf '  \033[32mOK\033[0m      %s\n' "$description"
    else
        printf '  \033[31mFAILED\033[0m  %s\n' "$description"
        FAILURES=$((FAILURES + 1))
    fi
}

# values_are <expected> <node...>: every listed node reads the expected value.
values_are() {
    local expected=$1 n; shift
    for n in "$@"; do
        [ "$(value_of "$n")" = "$expected" ] || return 1
    done
}

# group_is <node...>: each listed node has exactly the other listed nodes as peers.
group_is() {
    local n m expected actual
    for n in "$@"; do
        expected=$(for m in "$@"; do [ "$m" = "$n" ] || id_of "$m"; done | LC_ALL=C sort | tr '\n' ' ')
        actual=$(curl -s "$(url_of "$n")/api/status" | json '" ".join(sorted(s["peers"]))')
        [ "$(echo $actual)" = "$(echo $expected)" ] || return 1  # echo trims the spaces
    done
}

# collect_logs: copy the logs of all nodes, local and remote, to logs/<scenario>/ (replaced on
# every run). SCENARIO names the folder, by default the running script's name.
collect_logs() {
    local dir="$LOG_DIR/${SCENARIO:-$(basename "$0" .sh)}" n file
    rm -rf "$dir" && mkdir -p "$dir"
    for n in $(seq 1 "$(node_count)"); do
        file="$dir/$(ip_of "$n")_$(port_of "$n").log"
        log_of "$n" > "$file" 2> /dev/null || { echo "  no log of node $n" >&2; rm -f "$file"; }
    done
    echo "  logs of all nodes: ${dir#"$ROOT"/}"
}

# finish: collect the logs, print the overall result and exit with it.
finish() {
    say "Collect the logs"
    collect_logs
    if [ "$FAILURES" -eq 0 ]; then
        say "RESULT: OK"
    else
        say "RESULT: FAILED ($FAILURES checks)"
        exit 1
    fi
}
