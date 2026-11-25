"""Unit tests of the Carvalho–Roucairol algorithm (docs/algorithm.md), without any network.

`Net` connects Mutex objects through a list of messages in flight. A test decides when and in
which order messages are delivered, so every interleaving can be reproduced exactly.
"""

import logging
import random
from dataclasses import dataclass, field
from itertools import combinations

import pytest

from cr_mutex.clock import LamportClock
from cr_mutex.mutex import Mutex, State

A, B, C = "10.0.0.1:8001", "10.0.0.2:8001", "10.0.0.3:8001"  # A < B < C as strings

log = logging.getLogger("test_mutex")


@dataclass
class Msg:
    to: str
    sender: str
    type: str
    data: dict = field(default_factory=dict)
    stamp: int = 0  # Lamport time of the sender when sending


class Net:
    """Fully connected Mutex objects.

    By default the earlier node of every pair holds its permission (as after joining).
    `holds` lists (holder, other) pairs to choose a different distribution.
    """

    def __init__(self, *ids: str, holds: list[tuple[str, str]] | None = None) -> None:
        self.in_flight: list[Msg] = []
        self.nodes: dict[str, Mutex] = {
            i: Mutex(i, LamportClock(), self._send_from(i), log) for i in ids
        }
        for holder, other in holds if holds is not None else combinations(ids, 2):
            self.nodes[holder].add_peer(other, has_permission=True)
            self.nodes[other].add_peer(holder, has_permission=False)

    def __getitem__(self, node_id: str) -> Mutex:
        return self.nodes[node_id]

    def _send_from(self, sender: str):
        def send(to: str, type: str, **data) -> None:
            # Same as the real node: tick before sending, carry the time in the message.
            stamp = self.nodes[sender].clock.tick()
            self.in_flight.append(Msg(to, sender, type, data, stamp))

        return send

    def deliver(self, msg: Msg) -> None:
        self.in_flight.remove(msg)
        receiver = self.nodes[msg.to]
        receiver.clock.update(msg.stamp)
        if msg.type == "REQUEST":
            receiver.on_request(msg.sender, msg.data["ts"])
        elif msg.type == "REPLY":
            receiver.on_reply(msg.sender)
        else:
            raise AssertionError(f"unexpected message {msg}")

    def deliver_one(self, sender: str, to: str, type: str) -> None:
        """Deliver one specific message, possibly overtaking older ones."""
        wanted = (sender, to, type)
        self.deliver(next(m for m in self.in_flight if (m.sender, m.to, m.type) == wanted))

    def deliver_all(self) -> None:
        while self.in_flight:
            self.deliver(self.in_flight[0])

    def sent(self) -> list[tuple[str, str, str]]:
        """(sender, to, type) of the messages in flight."""
        return [(m.sender, m.to, m.type) for m in self.in_flight]


def test_lone_node_is_granted_at_once():
    net = Net(A)
    net[A].request()
    assert net[A].state is State.HELD
    assert net[A].granted.is_set()
    assert net.sent() == []


def test_node_without_permission_requests_it_and_enters():
    net = Net(A, B)  # A holds {A,B}
    net[B].request()
    assert net.sent() == [(B, A, "REQUEST")]
    assert net[B].state is State.WANTED
    assert not net[B].granted.is_set()

    net.deliver_all()  # A is IDLE -> REPLY

    assert net[B].state is State.HELD
    assert net[B].granted.is_set()
    assert net[B].has_permission[A] is True
    assert net[A].has_permission[B] is False


def test_second_entry_sends_no_messages():
    net = Net(A, B)
    net[B].request()
    net.deliver_all()
    net[B].release()

    net[B].request()  # nobody asked for the permission in the meantime

    assert net.sent() == []
    assert net[B].state is State.HELD


def test_request_received_while_held_is_deferred_and_answered_on_release():
    net = Net(A, B)
    net[A].request()  # A holds everything -> HELD at once
    net[B].request()
    net.deliver_all()

    assert net[B].state is State.WANTED
    assert net[A].deferred == {B}

    net[A].release()
    assert net.sent() == [(A, B, "REPLY")]
    net.deliver_all()

    assert net[A].state is State.IDLE
    assert net[B].state is State.HELD


def test_concurrent_requests_lower_timestamp_and_id_wins():
    net = Net(A, B, C)  # A holds AB, AC; B holds BC
    net[B].request()  # ts=1, misses AB
    net[C].request()  # ts=1, misses AC and BC
    assert net[B].my_request == (1, B)
    assert net[C].my_request == (1, C)  # same timestamp -> the node ID decides: B < C

    net.deliver_all()

    # A was IDLE and gave its permissions away; B holds BC and is older than C -> defers C
    assert net[B].state is State.HELD
    assert net[C].state is State.WANTED
    assert net[B].deferred == {C}

    net[B].release()
    net.deliver_all()

    assert net[B].state is State.IDLE
    assert net[C].state is State.HELD


# A holds AB, B holds BC, C holds AC.
TRIANGLE = [(A, B), (B, C), (C, A)]


def test_tricky_case_wanted_node_yields_permission_and_requests_it_back():
    net = Net(A, B, C, holds=TRIANGLE)
    net[A].request()  # ts=1, misses AC -> REQUEST to C
    net[C].request()  # ts=1, misses BC -> REQUEST to B; (1, A) is older than (1, C)

    net.deliver_one(A, C, "REQUEST")

    # C is WANTED and holds AC, but A is older: give it away and ask for it again.
    assert net.sent()[-2:] == [(C, A, "REPLY"), (C, A, "REQUEST")]
    assert net[C].has_permission[A] is False

    net.deliver_all()
    assert net[A].state is State.HELD
    assert net[C].state is State.WANTED
    assert net[A].deferred == {C}  # thanks to the re-request, A knows that C waits

    net[A].release()
    net.deliver_all()
    assert net[C].state is State.HELD


def test_request_overtakes_earlier_reply():
    """docs/algorithm.md section 8, case 1."""
    net = Net(A, B, holds=[(B, A)])
    net[A].request()
    net.deliver_all()  # B is IDLE -> REPLY to A is now in flight
    net[B].request()  # B gave AB away -> REQUEST to A

    net.deliver_one(B, A, "REQUEST")  # arrives before the REPLY

    # B has seen A's timestamp, so B's request is younger: A defers it
    assert net[B].my_request > net[A].my_request
    assert net[A].deferred == {B}

    net.deliver_all()
    assert net[A].state is State.HELD
    assert net[B].state is State.WANTED

    net[A].release()
    net.deliver_all()
    assert net[B].state is State.HELD
    assert net[A].has_permission[B] is False


def test_rerequest_overtakes_the_reply_of_the_tricky_case():
    """docs/algorithm.md section 8, case 2."""
    net = Net(A, B, C, holds=TRIANGLE)
    net[A].request()
    net[C].request()
    net.deliver_one(A, C, "REQUEST")  # tricky case at C: REPLY + REQUEST to A

    net.deliver_one(C, A, "REQUEST")  # the re-request arrives first

    assert net[A].state is State.WANTED
    assert net[A].deferred == {C}

    net.deliver_all()
    assert net[A].state is State.HELD
    assert net[C].state is State.WANTED

    net[A].release()
    net.deliver_all()
    assert net[C].state is State.HELD


def test_add_peer_with_permission_needs_no_messages():
    net = Net(A, B)
    assert net[A].peers == [B]

    net[A].request()

    assert net.sent() == []
    assert net[A].state is State.HELD


def test_add_peer_without_permission_requests_it():
    net = Net(A, B)
    net[B].request()
    assert net.sent() == [(B, A, "REQUEST")]


def test_add_peer_overwrites_a_stale_entry():
    net = Net(A, B)
    net[A].request()
    net[B].request()
    net.deliver_all()
    assert net[A].deferred == {B}

    net[A].add_peer(B, has_permission=True)  # B re-joined after a failure

    assert net[A].deferred == set()
    assert net[A].has_permission[B] is True


def test_add_peer_that_completes_my_permissions_grants_the_cs():
    net = Net(A, B)
    net[B].request()  # B waits for A's permission
    net.in_flight.clear()  # A died and B's REQUEST is lost with it

    net[B].add_peer(A, has_permission=True)  # A re-joined, B holds the new pair

    assert net[B].state is State.HELD


def test_remove_peer_we_wait_for_grants_the_cs():
    net = Net(A, B)
    net[A].request()
    net[B].request()
    net.deliver_all()  # A is HELD and defers B

    net[B].remove_peer(A)  # A left or died

    assert net[B].peers == []
    assert net[B].state is State.HELD


def test_remove_peer_drops_its_deferred_request():
    net = Net(A, B)
    net[A].request()
    net[B].request()
    net.deliver_all()

    net[A].remove_peer(B)
    net[A].release()

    assert net.sent() == []
    assert net[A].peers == []


def test_remove_unknown_peer_is_ignored():
    net = Net(A)
    net[A].remove_peer(B)
    assert net[A].peers == []


@pytest.mark.parametrize("state", [State.WANTED, State.HELD])
def test_reset_forgets_everything_without_sending_or_entering(state):
    net = Net(A, B)
    if state is State.HELD:
        net[A].request()
        net[B].request()
        net.deliver_all()  # A is HELD and defers B
    else:
        net[B].request()  # B waits for A's permission
    node = A if state is State.HELD else B
    assert net[node].state is state
    net.in_flight.clear()

    net[node].reset()  # the node was killed

    assert net[node].peers == []
    assert net[node].deferred == set()
    assert net[node].state is State.IDLE  # a WANTED node must not enter just because it is alone
    assert net.sent() == []
    net[node].request()
    assert net[node].state is State.HELD  # a lone node again


@pytest.mark.parametrize("seed", range(50))
def test_random_interleavings_keep_mutual_exclusion(seed):
    """Random requests, releases and delivery order; checked after every single step."""
    rng = random.Random(seed)
    ids = [f"10.0.0.{n}:8001" for n in range(1, 6)]
    net = Net(*ids, holds=_random_holders(ids, rng))
    requests_left = 40
    entries = 0

    for _ in range(10_000):
        idle = [i for i in ids if net[i].state is State.IDLE]
        held = [i for i in ids if net[i].state is State.HELD]
        actions = []
        if net.in_flight:
            actions += ["deliver"] * 3
        if idle and requests_left:
            actions.append("request")
        if held:
            actions.append("release")
        if not actions:
            break

        action = rng.choice(actions)
        if action == "deliver":
            net.deliver(rng.choice(net.in_flight))
        elif action == "request":
            net[rng.choice(idle)].request()
            requests_left -= 1
        else:
            net[held[0]].release()
            entries += 1

        assert len([i for i in ids if net[i].state is State.HELD]) <= 1

    # Nothing left to do: nobody may still be waiting (that would be a deadlock).
    assert requests_left == 0
    assert all(net[i].state is State.IDLE for i in ids)
    assert entries == 40
    for i, j in combinations(ids, 2):
        assert net[i].has_permission[j] != net[j].has_permission[i]


def _random_holders(ids, rng):
    return [(i, j) if rng.random() < 0.5 else (j, i) for i, j in combinations(ids, 2)]
