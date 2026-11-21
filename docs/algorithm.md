# The Carvalho–Roucairol algorithm

## 1. The problem

Several nodes share one variable. Changing it is a *critical section* (CS): at most one node may
be inside at a time, otherwise updates get lost. There is no central coordinator, so the nodes
must agree among themselves who goes next, only by sending messages.

Two properties must hold:

- **Safety** – never two nodes in the CS at once.
- **Liveness** – every node that asks to enter eventually gets in.

## 2. The idea: one permission per pair

For every **pair** of nodes {i, j} there is exactly **one permission**. At any moment it is held
by i or by j (or it is travelling between them inside a message).

> A node may enter the CS when it holds the permission of **every** pair it belongs to.

Two nodes can never be inside together: they would both need the permission of their common
pair, and only one exists.

A node that lacks some permissions asks for them with `REQUEST` messages. The other node gives a
permission away by sending `REPLY`.

**Difference from Ricart–Agrawala.** In Ricart–Agrawala a node asks *all* other nodes every time
it wants to enter. In Carvalho–Roucairol a permission **stays** with the node after it leaves the
CS. If the same node wants to enter again and nobody has asked for its permissions in the
meantime, it enters **without sending any message**. It only asks for the permissions it gave
away.

## 3. Who goes first: priority

When two nodes want the same permission, the older request wins. "Older" is measured by
**Lamport logical time**, not by wall-clock time:

- every node has a counter `clock`; it increases it by one before every message it sends, and on every
  received message it sets `clock = max(clock, received) + 1`;
- a request is the pair `(timestamp, node_id)`. A **smaller** pair means a **higher** priority.
  Equal timestamps are decided by the node ID, so two requests never tie.

## 4. Node state

| Field | Meaning |
|---|---|
| `state` | `IDLE` (not interested), `WANTED` (waiting to enter) or `HELD` (inside the CS) |
| `has_permission[j]` | for every other node `j`: do I hold the permission of pair {me, j}? |
| `request` | `(timestamp, my_id)` of my current request |
| `deferred` | nodes whose REQUEST I will answer only when I leave the CS |

## 5. Pseudocode

```
request():                                  # I want to enter
    state = WANTED
    request = (clock.tick(), me)
    for each j where not has_permission[j]:
        send REQUEST(request.ts) to j       # ask only for what I miss
    check()                                 # maybe I already have everything

on REQUEST(ts) from j:
    if state == HELD or (state == WANTED and request < (ts, j)):
        deferred.add(j)                     # I am inside, or I am older: j must wait
    else:
        has_permission[j] = False
        send REPLY to j                     # j is older (or I don't care): give it away
        if state == WANTED:
            send REQUEST(request.ts) to j   # TRICKY CASE, see section 6

on REPLY from j:
    has_permission[j] = True
    check()

release():                                  # I leave the CS
    state = IDLE
    for each j in deferred:
        has_permission[j] = False
        send REPLY to j                     # now answer everybody who waited for me
    deferred.clear()

check():
    if state == WANTED and I hold all permissions:
        state = HELD                        # ENTER the critical section
```

The decision to enter the CS is made in exactly one place: `check()`.

## 6. The tricky case: give the permission away *and* ask for it back

Node A wants to enter and already holds the permission of pair {A, B}, so A did **not** send a
REQUEST to B. Now B wants to enter too, and B's request is **older** than A's.

A must give the permission to B (B has priority). But A still needs it. Nobody else will ever
give it back, because B does not know that A wants it: A never asked. So A sends `REPLY`
**and immediately** a new `REQUEST` with its **original** timestamp:

```mermaid
sequenceDiagram
    participant A
    participant B
    Note over A: WANTED (ts=6)<br/>holds {A,B}
    Note over B: WANTED (ts=5)
    B->>A: REQUEST(ts=5)
    Note over A: (5,B) is older than (6,A)<br/>B goes first
    A->>B: REPLY
    A->>B: REQUEST(ts=6)
    Note over B: receives REPLY, enters CS<br/>defers A's REQUEST
    Note over B: leaves CS
    B->>A: REPLY
    Note over A: holds {A,B} again, enters CS
```

**Without the re-request**, B would enter and leave and keep the permission. A would wait
forever, because it is `WANTED` but has nobody to ask. This is the deadlock the extra REQUEST
prevents. The original timestamp is kept so A does not lose its place in the queue.

## 7. Order of entries

Waiting nodes enter in the order of their `(timestamp, node_id)`. This is the order in
*logical* time. It usually matches the real order in which the requests were made, but not
always: a node whose messages are slow may have a smaller timestamp than a request made later
by wall clock somewhere else. That is correct behaviour – nodes cannot see a global wall clock,
Lamport time is the only order they all agree on.

## 8. Messages may overtake each other

Every message is a separate HTTP request, so two messages from the same sender can arrive in the
opposite order. The algorithm stays correct. There are two possible overtakes:

1. **B's REQUEST arrives at A before B's earlier REPLY to A.**
   B only sent that REPLY because A had asked, so A is still `WANTED` and B has already seen
   A's timestamp. B's clock is therefore larger, so B's new request is *younger* than A's. A
   defers it, receives the REPLY, enters, and answers B on release.
2. **In the tricky case, A's REQUEST arrives at B before A's REPLY.**
   B is still `WANTED` with the older request, so B defers A. Then the REPLY arrives, B enters,
   and answers A on release.

Both arguments show one rule that the pseudocode relies on: **a node only answers REPLY with a
permission it really holds.** The `else` branch never needs to check `has_permission[j]` –
whenever it runs, the permission is there.

## 9. Why it is correct

**Safety.** Each pair has exactly one permission: it is created once (when the second node of
the pair appears) and only moves with a `REPLY`, which is sent only by its holder (section 8).
A node in the CS holds all its permissions. If i and j were both inside, both would hold the
permission of {i, j} – impossible.

**Liveness.**
- Take the oldest waiting request. A node defers a REQUEST only if it is inside the CS (it will
  leave and answer) or if its own request is older (impossible – this one is the oldest). So the
  oldest node gets every permission it asks for, and keeps the ones it holds, because it gives a
  permission away only to an older request. It enters.
- New requests get larger and larger timestamps (every received message pushes the clock
  forward), so every waiting request becomes the oldest one after finitely many others.

## 10. Worked example with three nodes

Starting point: A, B, C are connected; A holds {A,B} and {A,C}, B holds {B,C}, C holds nothing.
(This is what joining produces: B joined through A, then C joined; a newcomer starts with no
permissions – see the membership section.)

| # | What happens | A holds | B holds | C holds |
|---|---|---|---|---|
| 0 | start | AB, AC | BC | – |
| 1 | A wants: holds all → enters at once, **no messages**. Leaves. Enters again, still no messages. | AB, AC | BC | – |
| 2 | C wants (ts=3): sends REQUEST to A and B. Both are `IDLE` → both REPLY. C enters. | AB | – | AC, BC |
| 3 | C leaves. Nobody waited, nothing is sent. | AB | – | AC, BC |
| 4 | B wants (ts=5): misses AB, BC → REQUEST to A and C. A wants (ts=6): misses AC → REQUEST to C. | AB | – | AC, BC |
| 5 | C (`IDLE`) receives both REQUESTs → REPLY to B (gives BC) and REPLY to A (gives AC). | AB, AC | BC | – |
| 6 | A receives B's REQUEST(5). A is `WANTED` with (6,A), B is older → **tricky case**: REPLY to B, REQUEST(6) to B. | AC | AB, BC | – |
| 7 | B holds everything → **B enters**. B receives A's REQUEST(6) while inside → deferred. | AC | AB, BC | – |
| 8 | B leaves → REPLY to A. A holds everything → **A enters**. | AB, AC | BC | – |

Order of entries in steps 4–8: B (ts=5) before A (ts=6), as section 7 says.
