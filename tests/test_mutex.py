"""Unit tests of the Carvalho–Roucairol algorithm (docs/algorithm.md), without any network.

`Net` connects Mutex objects through a list of messages in flight. A test decides when and in
which order messages are delivered, so every interleaving can be reproduced exactly.
"""

import logging
from dataclasses import dataclass, field
from itertools import combinations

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
    """Nodes in the order they joined: for every pair, the earlier node holds the permission
    (this is what joining produces, docs/algorithm.md section 11)."""

    def __init__(self, *ids: str) -> None:
        self.in_flight: list[Msg] = []
        self.nodes: dict[str, Mutex] = {
            i: Mutex(i, LamportClock(), self._send_from(i), log) for i in ids
        }
        for older, newer in combinations(ids, 2):
            self.nodes[older].has_permission[newer] = True
            self.nodes[newer].has_permission[older] = False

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
