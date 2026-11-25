# Requirements & specification

Derived from `assignment.md` (the binding source). If the two ever disagree, `assignment.md` wins.

## Reserved specification (MS Teams table – must stay unique)

| Parameter | Value |
|---|---|
| Problem type | Mutual exclusion – assigned |
| Algorithm | Carvalho–Roucairol – assigned |
| Topology | Complete graph |
| Language | Python |
| Message transport | REST (HTTP) |
| Functionality | Shared variable |
| CI | GitLab CI (gitlab.fel.cvut.cz) |

Changing any of these requires updating the MS Teams table first.

## Mandatory requirements (checklist)

| ID | Requirement | Source |
|---|---|---|
| R1 | Interactive **and** batch control of nodes (e.g. add/remove a process). Interactive = REST calls by hand (`curl`), batch = scenario scripts (S4) | assignment, common reqs |
| R2 | REST API controlling the whole node: join, leave, kill, revive, read, write, increment, enter_cs, leave_cs, status, delay | assignment, common reqs, FAQ |
| R3 | Shared variable: **read** and **write** | functionality |
| R4 | **Join** | functionality |
| R5 | **Leave** – graceful logout | functionality |
| R6 | **Kill** – terminate without logout; the rest of the system must recover | functionality |
| R7 | Readable logs to console **and** file(s), each line stamped with **Lamport logical time** | assignment |
| R8 | Unique node ID – `IP:port` | assignment |
| R9 | Mutual exclusion via Carvalho–Roucairol on a complete graph – correctness is the primary grading criterion | spec |
| R10 | Source code + libraries + how-to/script to run it | submission |
| R11 | Report 1–3 A4 pages: what nodes remember, how they connect, topology recovery, when/how the algorithm runs, + FAQ recommendations for mutual exclusion | submission |
| R12 | Submission archive name: `diepoond_<spec>.zip` (see Open questions) | submission |
| R13 | Demo: 5 nodes on 5 machines/VMs, or at minimum 5 nodes on 3 machines (host + 2 VMs) | presentation |

## Recommended (treat as required – needed for a convincing demo)

| ID | Requirement |
|---|---|
| S1 | ~~Basic CLI on top of the REST API~~ – **dropped**: the API is driven with `curl` and scripts. The assignment says a CLI is not mandatory when the API can be used |
| S2 | Configurable delay of sending messages (per node, at runtime via API) – needed to provoke concurrent situations |
| S3 | Demo scenario: N nodes concurrently increment the variable K times; the final value must be N×K (proves no lost update) |
| S4 | Prepared scenario scripts for every FAQ test (topology 5 → 1 → 5, CS order, kill), one of them with a node delayed by ≥ 1000 ms (FAQ) |

## Design decisions

Details and reasoning: `docs/algorithm.md`.

| ID | Decision | Rationale |
|---|---|---|
| D1 | Single `asyncio` event loop per node; all node state mutated only from it (no threads touching state), and no `await` in the middle of a state change | Removes the main source of concurrency bugs; no locks around state |
| D2 | HTTP for both control API and inter-node messages; separate route prefixes (`/api/...` control, `/internal/...` node-to-node). Node-to-node traffic is only `POST /internal/message` (all algorithm messages) and `GET /internal/state` (probe + recovery) | Mandatory REST API anyway; one stack, two routes |
| D3 | Shared variable **replicated on every node**, with a `version` counter. A write happens inside the CS: update local copy → send UPDATE to all peers → wait for all → exit CS. The HTTP 200 of the UPDATE is the ACK; there is no separate ACK message | Survives a kill of any node; fits complete graph |
| D4 | Reads served from the local replica (no CS) | Consistent because writes are fully propagated before the CS is released; known limitation after a failure mid-write, see `algorithm.md` §12 |
| D5 | Demo operation `increment` = read-modify-write inside one CS | Makes lost-update prevention visible |
| D6 | Permission for a new pair on join: the **existing** node holds it, the newcomer holds none | Simple, preserves "exactly one holder per pair" invariant |
| D7 | `kill` = cut node-to-node communication (send nothing, answer `/internal` with 503) and reset to a lone node; the process and control API stay alive. `revive` = only restore communication; re-joining is a normal `join` | Allows kill/revive via REST, as the FAQ asks |
| D8 | No heartbeat. A peer is dead when a send to it fails or when a probe fails while waiting for its permission. Recovery: fetch the newest variable from the other peers, then remove the dead peer as if it had left | Required for recovery after kill (R6); handles a failure in the middle of a write |
| D9 | One critical-section primitive in the node, used by every operation; `enter_cs` / `leave_cs` enter and leave it by hand, and operations on that node run inside it without acquiring again. `leave_cs` waits for a running operation before it releases the CS | One code path to explain and test; the CS is never released before an UPDATE is confirmed |
| D10 | Join and leave run inside the critical section (a join through a member whose CS is held by hand runs inside that CS). A node uses its own CS only before or after joining, never during it | Serialized with writes and with each other |
| D11 | Messages from non-members are rejected (403), except `JOIN` and the expected `WELCOME`; the sender treats it as a failed send. When a node (re-)joins, messages still on their way to its earlier membership are cancelled | Both sides of a pair stay consistent |
| D12 | One message = one HTTP POST; no FIFO order between two nodes is assumed | The algorithm tolerates overtaking, see `algorithm.md` §8 |
| D13 | At most one node fails at a time | Guaranteed by the course FAQ for the tests |
| D14 | `join` gives up with an error when no `WELCOME` arrives within a timeout; the user can call `join` again. Every attempt has a number: the member asks the newcomer for it (`GET /internal/state`) inside the CS before admitting it, and the newcomer accepts only a `WELCOME` with that number | The member handling the join may die during it; a late admission must not touch the permissions of a node that has joined elsewhere meanwhile |

## Open questions

| # | Question | Status |
|---|---|---|
| Q1 | Exact archive name: how to write `<specifikace_prace>` for this spec (e.g. `diepoond_ME_Ca.Ro_Python.REST_var.zip`)? | ask the teacher / check MS Teams table |
| Q2 | Does the course provide a VM image, or do we build Debian VMs ourselves? | **resolved:** the course image `Deb13_amd64_DSV_6.0i` (Debian 13, Python 3.13, host-only network included); two VMs built from it, see `deploy/vm/README.md` |
| Q3 | GitLab CI has no runner for the project yet (and students cannot change runner settings). | teachers will enable runners later; until then every commit is checked locally with `ruff check .` and `pytest` |
