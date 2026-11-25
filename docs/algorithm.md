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
permissions – see [section 11](#11-join-and-leave).)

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

## 11. Join and leave

The group of nodes can change at run time. The algorithm needs only two extra operations:

```
add_peer(j, has_permission):    # a new pair {me, j} appears
    has_permission[j] = has_permission
    deferred.discard(j)

remove_peer(j):                 # the pair {me, j} disappears, with its permission
    delete has_permission[j]
    deferred.discard(j)
    check()                     # maybe j was the last one I was waiting for
```

A node starts **alone**: it has no pairs, so `check()` lets it into the CS at once.

**Membership changes happen inside the critical section.** While a node is inside, nobody else
is, so a join or leave cannot collide with a write or with another join/leave.

**Join.** New node N joins through any member C:

1. N sends `JOIN(attempt)` to C. Until it has joined, N does not use its own CS.
2. C enters the CS and asks N whether it still waits for this attempt. If not, it stops here.
3. C sends `ADD_PEER(N)` to all its peers and waits until each one has processed it. Each
   does `add_peer(N, True)`: **the existing node holds the new permission**.
4. C does `add_peer(N, True)` itself and sends `WELCOME(attempt, list of members, value)` to N.
5. N checks that it is its current attempt, stores the value and does `add_peer(p, False)` for every member: **N holds nothing**.
6. C leaves the CS.

So every new pair gets exactly one permission, on the side of the old member. Existing nodes
are not slowed down by the newcomer (they already hold its permission); the newcomer asks for
what it needs on its first request. C waits for all `ADD_PEER` confirmations in step 3, so
when N sends its first REQUEST, every member already knows N.

The attempt number matters when C could not enter the CS for so long that N gave up and joined
through somebody else. Admitting N a second time would give the old members permissions that N
may already hold – two holders for one pair. With the number, the old JOIN is simply ignored.
N must not be inside its own CS while it joins either: it would be in the CS without the
permissions of the new pairs.

**Leave.** Node L enters the CS, sends `LEAVE` to all peers, and becomes a lone node again.
Each receiver calls `remove_peer(L)`. L was inside, so it held all its permissions; they
disappear together with the pairs, and no other pair is touched. A node that was waiting for L
(L had deferred it) gets unblocked by the `check()` in `remove_peer`.

## 12. Kill, revive and failures

**Kill** simulates a crash without stopping the process: the node stops all node-to-node
communication (it sends nothing and answers node messages with an error) and forgets its
state, becoming a lone node. Its control API keeps working. **Revive** only turns
communication back on; the node is still alone until it joins again with a normal `join`.
Because `add_peer` overwrites old entries, re-joining needs no special handling.

A kill abandons everything the node was doing in the group, as a crash would: operations
waiting for the CS or running inside it fail, a CS held by `enter_cs` is left, a running join
fails and a running admission of a newcomer stops. Messages still waiting out their delay are
dropped, even if `revive` comes before the delay ends – otherwise the revived node could send
e.g. a REPLY that belongs to its old membership. The node implements this with a "life"
counter that every kill increases; work started in an earlier life does not touch the new one.

**Detection.** There is no heartbeat. A node X considers peer P dead when:

- a message to P fails (no connection, timeout, error answer), or
- X is waiting for P's permission and a periodic probe of P (every 2 s) fails. The probe is
  needed because P may die *after* receiving X's REQUEST – then no send of X ever fails, and X
  would wait forever. The probe also fails when P answers but no longer lists X as a peer: P
  was killed and revived in between, forgot the pair and X's REQUEST, and will never reply.

A node nobody talks to stays in the member lists until somebody tries to talk to it. Each node
detects and recovers on its own; failures are not announced.

**Recovery.** When X finds P dead:

1. X asks all its other peers for their copy of the variable and keeps the newest one.
2. X calls `remove_peer(P)`, exactly as if P had left.

Step 2 keeps safety: only the pairs with P disappear, every other pair still has its one
permission. The permissions P held are lost with it, which is fine – nobody needs them any more.

Step 1 handles one case: **P died in the middle of a write**, after updating only some
replicas. P was inside the CS, so it held *every* permission. Therefore every other node must
ask P before it can enter the CS again, finds P dead, and synchronizes before entering. No
update is lost.

**Messages from non-members** are rejected (except `JOIN` and the expected `WELCOME`), and the
sender treats the rejection like a failure and removes that peer. This keeps both sides of a
pair consistent: if one side has dropped the pair, the other soon drops it too. Example: C dies
during a join, after some members already added N. N never got `WELCOME`, so it is alone; the
first message those members send to N is rejected, and they remove N.

A message may also be older than the membership it arrives in: D sends REQUEST to N slowly, N
restarts and joins again, and only then the REQUEST arrives. N would answer REPLY although the
permission of the new pair is with D. Therefore a member that adds N cancels everything it is
still sending to N.

**Assumption.** At most one node fails at a time (the course guarantees this for the tests).
Two simultaneous failures, e.g. P dying while X is still recovering from another failure, are
not handled.

**Known limitation.** After P dies in the middle of a write, `read` on a node that has not yet
noticed the failure may return the previous value. Writes are always correct; only this read
can be stale until that node next enters the CS.
