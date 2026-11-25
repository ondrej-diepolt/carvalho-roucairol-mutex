# Shared helpers, sourced by the other scripts. Nodes are numbered 1..N as in nodes.conf.sh.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/nodes.conf.sh"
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

# api <node> <METHOD> <path>: call the control API, print the JSON answer and the HTTP status.
api() {
    curl -s -X "$2" -w "  [HTTP %{http_code}]\n" "$(url_of "$1")/api/$3"
}

# quiet <node> <METHOD> <path>: the same, printing nothing.
quiet() {
    curl -s -o /dev/null -X "$2" "$(url_of "$1")/api/$3"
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
