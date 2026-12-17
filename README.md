# DSVA – Carvalho–Roucairol: shared variable

Semester project: distributed mutual exclusion using the **Carvalho–Roucairol** algorithm on a complete graph,
with a **shared variable** as the functionality, implemented in Python + REST (HTTP).

Author: Ondřej Diepolt (DIEPOOND)

## Status

Nodes join and leave a group over REST, exclude each other from the critical section and
replicate the shared variable. A killed node is detected by the others (failed send, or a
probe while waiting for the CS) and can come back with revive + join. Demo scenarios for the
FAQ tests run on localhost or on 5 nodes spread over the laptop and 2 VMs.

## Documentation

- [`docs/assignment.md`](docs/assignment.md) – original assignment
- [`docs/faq.md`](docs/faq.md) – semester project FAQ
- [`docs/requirements.md`](docs/requirements.md) – specification, requirements checklist, design decisions
- [`docs/algorithm.md`](docs/algorithm.md) – algorithm description and pseudocode
- [`docs/report.md`](docs/report.md) – short report for the submission


## Running

Requires Python ≥ 3.11.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

pytest                             # run the tests
ruff check .                       # lint
```

### Start a node

```bash
python -m cr_mutex <ip> <port>                          # e.g. 127.0.0.1 8001
python -m cr_mutex <ip> <port> <peer_ip> <peer_port>    # and join the group of that node
```

The node ID is `<ip>:<port>`, so use the address other nodes reach it at (not `localhost`
when running across machines). The server listens on all interfaces. Logs go to the console
and to `logs/<ip>_<port>.log`; every line starts with the Lamport time and the node ID.

### Control a node

```bash
curl http://127.0.0.1:8001/api/status
curl http://127.0.0.1:8001/api/read
curl -X POST http://127.0.0.1:8001/api/write/42
curl -X POST http://127.0.0.1:8001/api/increment
curl -X POST http://127.0.0.1:8002/api/join/127.0.0.1/8001    # 8002 joins through 8001
curl -X POST http://127.0.0.1:8002/api/leave
curl -X POST http://127.0.0.1:8001/api/enter_cs
curl -X POST http://127.0.0.1:8001/api/leave_cs
curl -X POST http://127.0.0.1:8001/api/delay/1000    # delay every sent message by 1000 ms
curl -X POST http://127.0.0.1:8003/api/kill
curl -X POST http://127.0.0.1:8003/api/revive
```

| Call | Effect |
|---|---|
| `GET /api/status` | ID, Lamport clock, state, peers with permissions, deferred requests, variable, delay, killed |
| `GET /api/read` | the node's copy of the shared variable and its version |
| `POST /api/write/{value}` | write the shared variable; answers once every node has the new value |
| `POST /api/increment` | add one; reads and writes in one critical section, so no update is lost |
| `POST /api/enter_cs` | enter the critical section; answers once the node is inside |
| `POST /api/leave_cs` | leave the critical section, after an operation running inside it has finished |
| `POST /api/join/{ip}/{port}` | join the group of that node; the node must be alone and outside its CS |
| `POST /api/leave` | leave the group; the node stays running, alone |
| `POST /api/delay/{ms}` | delay before every message this node sends |
| `POST /api/kill` | simulate a crash: cut node-to-node communication, forget the group; the API keeps working |
| `POST /api/revive` | restore communication; the node is alone until it joins again |

Calls that need the critical section answer only when the operation is done. To make several
nodes ask at the same time, run the calls in the background (`curl ... &`).

## Scripts and demo scenarios

Bash scripts in `scripts/`, for bash on Linux or Git Bash on Windows. They use the Python of
`.venv` if it exists. The node addresses are in `scripts/nodes.conf.sh` (5 nodes on
`127.0.0.1:8001`–`8005`).

```bash
scripts/start_nodes.sh     # node 1 alone, nodes 2-5 join through it; fresh logs
scripts/stop_nodes.sh

source scripts/common.sh   # helpers for typing by hand, nodes numbered 1-5:
api 1 GET status           #   api <node> <METHOD> <path>
api 2 POST increment
show 1 2 3                 #   one status line per node
```

Every scenario starts 5 fresh nodes, prints each step with the nodes' state, checks the result
and ends with `RESULT: OK` or `RESULT: FAILED`. The nodes keep running afterwards, so they can
be inspected; stop them with `scripts/stop_nodes.sh`.

| Scenario | What it shows |
|---|---|
| `scenario_topology.sh [leave\|kill]` | the group shrinks 5 → 1 and grows back to 5 (by leave + join, or kill + revive + join); after every step all members increment and the group and value are checked |
| `scenario_cs_order.sh` | node 1 holds the CS while nodes 4, 2, 3 ask for it; shows the deferred requests and that the nodes enter in (Lamport timestamp, node ID) order |
| `scenario_delay.sh [ms]` | the same with every message of node 2 delayed by 1000 ms |
| `scenario_tricky.sh [ms]` | the tricky case: WANTED node 3 holds the permission of pair {2,3}, gets the older (delayed) request of node 2, replies and requests the permission again; node 2 enters first |
| `scenario_kill.sh` | node 3 is killed inside the CS while two nodes wait; they notice it by probing, the others on their next send; node 3 returns with revive + join |
| `scenario_counter.sh [K]` | all 5 nodes increment K times at once with message delays; every node ends at 5·K |

### On 3 machines (laptop + 2 VMs)

```bash
export NODES_CONF=scripts/nodes.vm.conf.sh    # all scripts now use the VM addresses
scripts/deploy.sh dsv@192.168.56.101          # copy + install the project (after code changes)
scripts/scenario_kill.sh                      # the scenarios work the same way
```

Nodes on the VMs are started over ssh in tmux. Topology, the checklist for the presentation
and how the VMs were built: [`deploy/vm/README.md`](deploy/vm/README.md).

### Logs

Each node writes `logs/<ip>_<port>.log`. Every line starts with the Lamport time and the node
ID, followed by the event: messages sent and received, mutex state changes (`WANTED`, `HELD`,
`RELEASED`, deferred requests), membership changes, failures and value changes. Python errors
of a node started by the scripts go to `logs/<ip>_<port>.console`.

```bash
tail -f logs/127.0.0.1_8001.log
grep -E "probe|failed|removed" logs/127.0.0.1_8001.log    # how node 1 noticed a dead peer
```

