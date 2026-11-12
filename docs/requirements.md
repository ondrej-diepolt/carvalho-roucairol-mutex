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
| R1 | Interactive **and** batch control of nodes (e.g. add/remove a process) | assignment, common reqs |
| R2 | REST API controlling the whole node: join, leave, kill, revive, read, write, status, delay | assignment, common reqs |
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
| S1 | Basic CLI on top of the REST API |
| S2 | Configurable delay of sending/receiving messages (per node, at runtime via API) – needed to provoke concurrent situations |
| S3 | Demo scenario: N nodes concurrently increment the variable K times; the final value must be N×K (proves no lost update) |

## Design decisions

| ID | Decision | Rationale |
|---|---|---|
| D1 | Single `asyncio` event loop per node; all node state mutated only from it (no threads touching state) | Removes the main source of concurrency bugs |
| D2 | HTTP for both control API and inter-node messages; separate route prefixes (`/api/...` control, `/internal/...` algorithm) | Mandatory REST API anyway; one stack |
| D3 | Shared variable **replicated on every node**. A write happens inside the CS: update local copy → broadcast UPDATE → wait for ACKs (or failure timeout) → exit CS | Survives a kill of any node; fits complete graph |
| D4 | Reads served from the local replica (no CS) | Consistent because writes are fully propagated before the CS is released; document in report |
| D5 | Demo operation `increment` = read-modify-write inside one CS | Makes lost-update prevention visible |
| D6 | Permission for a new pair on join: the **existing** node holds it, the newcomer holds none | Simple, preserves "exactly one holder per pair" invariant |
| D7 | `kill` = node stops answering internal messages and heartbeats and drops its algorithm state; the process and control API stay alive so `revive` is possible. `revive` = rejoin with a clean state | Allows kill/revive via REST |
| D8 | Failure detection by heartbeat + timeout; a node detected as dead is removed exactly as if it had left (drop its permission/deferred entries, re-evaluate a pending CS entry) | Required for recovery after kill (R6) |
