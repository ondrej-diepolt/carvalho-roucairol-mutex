# Manual REST API demo – presentation guide

The nodes are driven by hand, one command at a time, from Git Bash on the laptop. Useful for
"what if…?" questions. The full API is also described in [README.md](../README.md#control-a-node).

## 1. Setup

```bash
cd ~/school/dsva-carvalho-roucairol
export NODES_CONF=scripts/nodes.vm.conf.sh   # ALWAYS first, otherwise everything targets 127.0.0.1
scripts/start_nodes.sh                       # 5 nodes, all in the group
source scripts/common.sh                     # loads the helper functions into this terminal
```

`source` applies only to the current window. In a new Git Bash window, repeat both `export` and `source`.

Nodes: 1 = `192.168.56.1:8001` (laptop), 2 = `192.168.56.101:8001`, 3 = `192.168.56.101:8002`
(DSV_1), 4 = `192.168.56.103:8001`, 5 = `192.168.56.103:8002` (DSV_2).

## 2. Helper functions

| function | what it does |
|---|---|
| `api <n> <METHOD> <path>` | calls REST on node n, prints the JSON response and the HTTP code |
| `show 1 2 3 4 5` | one line per node: state, value, peers, held permissions, deferred |
| `log_of <n>` | the node's log, local or from a VM (over ssh) |
| `value_of <n>` | just the variable's value |

`api 1 POST enter_cs` is shorthand for
`curl -X POST http://192.168.56.1:8001/api/enter_cs`; you can also show plain `curl` to the examiners.

## 3. REST API

**Critical section and variable**

| call | what it does |
|---|---|
| `POST enter_cs` | enters the CS and **holds it**; responds only after entering |
| `POST leave_cs` | leaves the manual CS, sends REPLY to deferred nodes |
| `POST increment` | CS → value + 1 → replication to all → leave CS; inside a held CS it just runs |
| `POST write/<v>` | the same, writes value v |
| `GET read` | local copy of the value, no CS |
| `GET status` | full state: `state`, `peers` (who holds the permission), `deferred`, `value`, `killed` |

**Group and failures**

| call | what it does |
|---|---|
| `POST leave` | graceful leave from the group (runs in the CS) |
| `POST join/<ip>/<port>` | join via any member |
| `POST kill` | simulated crash: communication off, group forgotten, API keeps running |
| `POST revive` | restores communication; the node is alone until it joins again |
| `POST delay/<ms>` | delays every outgoing message of the node; `delay/0` turns it off |

**Error states** return HTTP **409** with a message:

| call | response |
|---|---|
| `leave_cs` outside the CS | `not in the CS` |
| a second `enter_cs` | `already in the CS` |
| `join` of a node already in a group | `already in a group` |

Calls that need the CS respond only once they finish. To have several nodes request at once, run
them in the background with `&` and wait with `wait` at the end.

## 4. Demos

**A) enterCS / leaveCS tied to work** (assignment requirement)
```bash
api 1 POST enter_cs
api 1 POST write/42        # runs inside the held CS, no new request
api 1 POST increment       # 43
api 1 POST leave_cs
show 1 2 3 4 5             # all value=43
```

**B) Waiting for the CS holder**
```bash
api 1 POST enter_cs
api 2 POST enter_cs &      # hangs – node 2 is WANTED
show 1 2                   # 1 HELD deferred=[2], 2 WANTED
api 1 POST leave_cs        # only now does node 2 get in
wait; show 1 2             # 2 HELD
api 2 POST leave_cs
```

**C) Carvalho–Roucairol saving: repeated entry without messages**
```bash
api 3 POST increment
api 3 POST increment
log_of 3 | grep WANTED     # on the second entry: "asking nobody"
```

**D) Custom order and a slow node**
```bash
api 3 POST delay/2000
api 1 POST enter_cs
api 5 POST increment & sleep 0.5
api 3 POST increment & sleep 0.5
api 2 POST increment &
show 1 2 3 5
api 1 POST leave_cs; wait; show 1 2 3 4 5
api 3 POST delay/0
```

**E) Crash of the CS holder**
```bash
api 4 POST enter_cs
api 1 POST increment &
api 4 POST kill            # node 1 detects it within ~2 s by a probe and enters
wait; show 1 2 3 4 5
api 4 POST revive
api 4 POST join/192.168.56.1/8001
show 1 2 3 4 5
```

**F) Error states**
```bash
api 2 POST leave_cs        # 409 not in the CS
api 2 POST join/192.168.56.1/8001   # 409 already in a group
```

## 5. What to look for in the log

```bash
log_of 1 | grep -E "WANTED|deferred|HELD|RELEASED"   # CS progress
log_of 2 | grep yielded                               # tricky case (yield + request again)
log_of 1 | grep -E "probe of|failed|removed"          # failure detection
```

## 6. At the end

```bash
scripts/stop_nodes.sh
```
