# Semester project – FAQ

*(English translation of the course FAQ.)*

This document is updated continuously based on your questions …

## Presentation

When submitting the semester project you need to:

- Understand your code (if it has been a while since you wrote it, refresh your memory).
- Have scripts ready that run prepared scenarios (at least those required for your assignment type, see below). A script should always demonstrate correct behaviour, and what happens in the system should be shown (logged) clearly.
- Have a script that demonstrates operation with a delayed node (at least 1000 ms).
- Prepare a sketch of the topology on which you will present your project.
- Be able to answer questions, find the relevant parts of the code and explain them:
  - Where a decision of the distributed algorithm is made (for ME e.g. where the node enters the critical section) and under which conditions.
  - Where and how a communication failure is handled (a node was stopped / killed).
  - Where you synchronise internal state variables (with multithreaded access).
  - How your code reacts to a topology change (where the change happens and which structures change).
- Finish the presentation within the reserved time. Think of the colleagues coming after you.

## General

For testing and submission you need a mechanism for delaying messages (to simulate a slower link).

**What we test and what must work:**

- Message delay (simulating a slow communication channel – some sleep before sending a message).

**REST API functions:**

- `setDelay` – sets the communication delay (usage: set a delay for sending, send the message to be delayed, then set the delay back to 0)

## Topology

One part is building and maintaining a consistent topology. Keep in mind that the topology required by an algorithm need not be the same one the whole system uses. It is often an overlay (virtual) topology.

You need a mechanism that repairs the topology when 1 node fails (during testing no more than one node will fail at a time).

### Common topologies

- Ring
- Complete graph
- Tree
- General graph

**What we test and what must work:**

- From a fully working system (5+ nodes), remove nodes one by one until only one is left (after the topology settles each time, check the functionality). Then add nodes one by one until you have 5 (after the topology settles each time, check the functionality).

**REST API functions:**

- `join` – connects a node to the topology
- `leave` – graceful disconnection from the topology (informs the others and correctly leaves/repairs the topology)
- `kill` – ungraceful disconnection (cutting off communication – the effect of a node dying – should be implemented as disabling the communication interface used between nodes)
- `revive` – revives communication (restores communication with the other nodes)

kill and revive are used to simulate a node failure (the API should keep running and working so that revive can be called after kill)

## Algorithms

### Mutual exclusion

The goal is a critical section with some activity in it (chat – sending a message, shared variable – accessing the variable, …).

- Lamport
- Ricart – Agrawala
- Carvalho – Roucairol
- Suzuki – Kasami

**What we test and what must work:**

- Stop one node in the critical section. Let 3 more nodes request it and check how the following entries into the critical section go. Are they ordered by when the requests were made? Is that correct?
- Make one node send messages more slowly and check the previous point again.

**REST API functions:**

- `enterCS` – enters the critical section (may be tied to the operation the project needs – change the variable's value, send a message, ...)
- `leaveCS` – leaves the critical section (see above)

### Leader Election

The goal is electing a leader and then using its services (chat – sending a message, shared variable – accessing the variable, …).

- Basic heartbeat
- Chang – Roberts
- Hirschberg – Sinclair
- Peterson / Dolev – Klawe – Rodeh

**What we test and what must work:**

- Start an election on 3 nodes at once (you will probably need to delay messages to achieve this). Check that the leader election works and is correct.

**REST API functions:**

- `startElection` – starts an election (even if not triggered by losing the leader)

### Termination Detection

To prepare for implementing the algorithm you need some function (another algorithm) whose termination you will be detecting. This algorithm should have an easily implementable part that splits the task between several nodes (optimisation problems – splitting the searched state space, …). The simplest choice is "distributed waiting" (the input is the total time the nodes will wait together). Work distribution must allow cycles (i.e. a node gives work to another node, which gives it to a third, which gives it back to the first), and there should also be a mechanism for getting more work (a node finishes and asks a neighbour whether it has another block of work).

- Dijkstra – Scholten
- Dijkstra – Feijen – Van Gasteren
- Misra
- Rana

**What we test and what must work:**

- Within the work-distribution algorithm, create a cycle (a node transitively gives work to itself).
- Check the implementation of asking for work (when a node finishes, it asks some x other nodes (its neighbours) whether they have work for it) – if it makes sense in the given situation.

**REST API functions:**

- `startWork` – the initial impulse to start the computation

### Consensus

Simple work with a shared variable is enough as the functionality.

- Raft

**What we test and what must work:**

- For Raft, try to simulate the problem from Fig. 8 of "the Raft paper" (see https://raft.github.io/). In general, check when the leader's entries get committed.

**REST API functions:**

- `get` / `set` – working with the variable

### Deadlocks

To prepare for implementing the algorithm you need functions that control requests (for resources – preliminary request, request, acquire, release; for communication – waiting for a message, receiving a message, switching active/passive). The request itself must be made inside a critical section (so implementing a critical-section algorithm of your choice is part of it). The functionality itself is deadlock detection. If you use a messaging system for communication, it can be used as the coordinator of access to the critical section (just think carefully about when a node knows it may enter the critical section).

#### Lomet – global

The dependency graph can be seen as a shared variable you modify inside the critical section.

#### Lomet – local

To simplify, each node can be the owner of the corresponding resource (you then need to handle what happens when the node fails).

#### Chandy – Misra – Haas

**What we test and what must work:**

- Gradually creating a cycle in the dependency graph (with at least 4 nodes).

**REST API functions:**

- `preliminaryRequest` / `request` / `acquire` / `release` – controlling access to a resource
- `waitForMessage` / `receiveMessage` / `setActive` / `setPassive` – controlling message dependencies
- `startDetection` – explicitly starts deadlock detection (if it is not built directly into resource access control).

### DHT

Basic hash-table operations (put/get) are enough as the functionality.

- Chord
- Kademlia

**What we test and what must work:**

- Storing values gradually and checking how they are distributed across the nodes.

**REST API functions:**

- `get` / `set` – working with the hash table – storage (key, value)
