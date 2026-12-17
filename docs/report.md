# Report: Carvalho–Roucairol mutual exclusion with a shared variable

**Author:** Ondřej Diepolt (DIEPOOND) · **Specification:** mutual exclusion · Carvalho–Roucairol ·
Python, REST (HTTP: FastAPI + uvicorn, httpx) · shared variable

Each node is one Python process with one `asyncio` event loop. It is controlled through a REST API
(`/api/...`) with `curl` or with the scenario scripts in `scripts/`. Node-to-node traffic goes to
`/internal/...`. A node's ID is `IP:port`. Every log line goes to the console and to
`logs/<ip>_<port>.log` and starts with the node's Lamport time and ID.

## 1. What nodes remember

| State | Meaning | Code |
|---|---|---|
| `value`, `version` | the node's replica of the shared variable; `version` counts writes, a higher one is newer | `node.py` |
| `clock` | Lamport clock: +1 before every send, `max(own, received) + 1` on every receive | `clock.py` |
| `state` | `IDLE` / `WANTED` / `HELD` (inside the critical section, CS) | `mutex.py` |
| `has_permission[j]` | for every peer `j`: do I hold the single permission of the pair {me, j}? The keys are also the **member list** | `mutex.py` |
| `my_request` | `(timestamp, node ID)` of my current request; smaller = older = higher priority | `mutex.py` |
| `deferred` | peers whose REQUEST I answer when I leave the CS | `mutex.py` |
| `delay_ms`, killed flag | simulated slow link; communication switched off | `transport.py` |

## 2. How nodes connect

Presentation setup: the physical machines (left) and the logical overlay the algorithm uses
(right). Colours match a node to its machine.

![Topology: 5 nodes on 3 machines, complete graph](topology.svg)

- **Topology: a complete graph.** Every member knows every other member and sends them messages
  directly. There is no coordinator. One message is one HTTP `POST /internal/message`, and the
  HTTP 200 serves as the acknowledgement. `GET /internal/state` returns a node's replica and member
  list (used by probes, recovery and join).
- **Join** (`POST /api/join/{ip}/{port}`, or a peer address given at start-up): the newcomer N sends
  `JOIN` to any member C. C enters the CS, sends `ADD_PEER(N)` to all its peers and waits for every
  confirmation, then sends `WELCOME(members, value)` to N. Each new pair gets exactly one permission,
  held by the **existing** member. N starts with none and asks for them on its first request.
- **Leave** (`POST /api/leave`): the node enters the CS (so it holds all its permissions), sends
  `LEAVE` to everyone and becomes a lone node. The receivers delete the pair and its permission.
- Join and leave run **inside the CS**, so they never overlap with a write or with each other.

## 3. Topology recovery

- **Kill** (`POST /api/kill`) simulates a crash. The node sends nothing, answers `/internal` with
  503 and forgets its group, but its REST API keeps running. **Revive** (`POST /api/revive`) turns
  communication back on; the node is alone until it calls `join` again.
- **Detection** (no heartbeat): a peer P is dead when (a) a message to P fails, or (b) I am waiting
  for P's permission and a probe of P, sent every 2 s, fails or shows that P no longer lists me.
  Case (b) covers a peer that dies after receiving my REQUEST, when none of my sends would fail.
- **Repair:** the node asks the remaining peers for their replicas, keeps the newest one and then
  removes P exactly as if P had left. Only the pairs with P disappear, and every other pair still
  has its one permission. If P died in the middle of a write, it held every permission, so every
  node has to contact P before its next CS and synchronises first. No update is lost.
- Each node repairs on its own; a node that never talks to P removes it at its next contact.
  At most one node fails at a time (FAQ). Messages from non-members are rejected (403), which keeps
  both sides of a pair consistent.

## 4. When and how the algorithm runs

The algorithm runs whenever an operation needs the CS. `write` and `increment` (read-modify-write)
run in their own CS. `enter_cs` / `leave_cs` hold the CS by hand, and operations called on that
node meanwhile run inside it. `read` uses the local replica and needs no CS.

1. **Request:** `state = WANTED`, `my_request = (clock.tick(), me)`; send `REQUEST` **only to peers
   whose permission I lack**. If I already hold all of them, I enter without any message. This is
   the difference from Ricart–Agrawala.
2. **On REQUEST from j:** if I am `HELD`, or `WANTED` with an older request, I defer j. Otherwise I
   send `REPLY`, which gives j the permission. **Tricky case:** if I am `WANTED` myself, I also send a
   new `REQUEST` with my *original* timestamp. j cannot know that I need the permission back, so
   without this I would wait forever.
3. **On REPLY:** I hold that permission. The single decision point `_check()` enters the CS once
   `WANTED` and all permissions are held.
4. **Inside the CS:** the write updates my replica, sends `UPDATE` to all peers and **waits for all
   acknowledgements** before releasing the CS. Every replica is therefore up to date when the next
   node enters.
5. **Release:** `IDLE`, then `REPLY` to every deferred peer. Permissions nobody asked for stay with me.

**Synchronisation of internal state:** all state is changed only from the node's single `asyncio`
event loop, with no `await` in the middle of a change and no threads. Incoming messages are handled
synchronously (`on_message`), so they cannot interleave with each other.

## 5. FAQ recommendations for mutual exclusion

| FAQ test | Script | What it shows |
|---|---|---|
| Stop one node in the CS, let 3 more ask, check the order of entries | `scenario_cs_order.sh` | node 1 holds the CS via `enter_cs`; nodes 4, 2, 3 call `increment`. Node 1 defers all three, and after `leave_cs` they enter in `(timestamp, node ID)` order. The script checks the order and that every replica reads 3 |
| The same with a slower node | `scenario_delay.sh [ms]` | node 2 delays every message it sends by 1000 ms (`POST /api/delay/{ms}`); the order still follows the requests' timestamps |
| The tricky case of the algorithm (extra) | `scenario_tricky.sh [ms]` | node 3 takes the permission of pair {2,3} by using the CS once; while node 1 holds the CS, slow node 2 asks first (older timestamp) and node 3 after it. Node 2's late REQUEST finds node 3 WANTED: node 3 replies and requests again with its original timestamp. The script checks the log line, that node 2 enters first and that every replica reads 2 |
| Topology 5 → 1 → 5, functionality checked after each step | `scenario_topology.sh leave\|kill` | nodes leave (or are killed) one by one, then join again; after every step all members increment and the values are checked |
| Failure (kill / revive) | `scenario_kill.sh` | node 3 is killed **inside the CS** while two nodes wait for it; they detect it by probing and continue, then node 3 revives and joins |
| No lost update (extra) | `scenario_counter.sh [K]` | all N nodes increment K times at once with delays; every replica must read N·K |

**Is the order correct?** Waiting nodes enter in order of their Lamport timestamps (ties broken by
node ID). This is the order in *logical* time. It usually matches the real order, but a slow node may
hold a smaller timestamp than a request made later by wall clock. That is correct, because Lamport
time is the only order all nodes agree on.

**Where to find it in the code:** CS entry decision: `Mutex._check` (`mutex.py`); priority and the
tricky case: `Mutex.on_request`; failure handling: `Node._deliver`, `_probe_missing`, `_peer_failed`
(`node.py`); topology changes: `Mutex.add_peer` / `remove_peer`, `Node._admit`, `_on_welcome`,
`leave`; message delay and kill switch: `transport.py`.

**Running it:** see `README.md` (installation, single node) and `deploy/vm/README.md` (5 nodes on the
laptop + 2 VMs, topology sketch).
