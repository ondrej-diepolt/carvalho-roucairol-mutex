"""Carvalho–Roucairol mutual exclusion, see docs/algorithm.md.

No network code here: the node passes in a `send` function and calls `on_request` / `on_reply`
when a message arrives.
"""

import asyncio
import logging
from collections.abc import Callable
from enum import Enum

from cr_mutex.clock import LamportClock


class State(Enum):
    IDLE = "IDLE"
    WANTED = "WANTED"
    HELD = "HELD"


class Mutex:
    def __init__(
        self,
        node_id: str,
        clock: LamportClock,
        send: Callable[..., None],
        log: logging.Logger,
    ) -> None:
        self.me = node_id
        self.clock = clock
        self.send = send
        self.log = log

        self.state = State.IDLE
        self.has_permission: dict[str, bool] = {}
        self.my_request: tuple[int, str] | None = None  # (timestamp, id), smaller = older
        self.deferred: set[str] = set()
        self.granted = asyncio.Event()

    @property
    def peers(self) -> list[str]:
        return sorted(self.has_permission)

    def add_peer(self, j: str, has_permission: bool) -> None:
        """A new pair {me, j} appears; overwrites anything left from j's earlier membership."""
        self.has_permission[j] = has_permission
        self.deferred.discard(j)
        self.log.info(f"peer {j} added, permission={'mine' if has_permission else 'theirs'}")
        self._check()  # j re-joined while I waited for its old permission: I may hold all now

    def remove_peer(self, j: str) -> None:
        """The pair {me, j} disappears together with its permission (j left or died)."""
        if self.has_permission.pop(j, None) is None:
            return
        self.deferred.discard(j)
        self.log.info(f"peer {j} removed")
        self._check()  # j may have been the last one I was waiting for

    def reset(self) -> None:
        """Forget all pairs and any CS use, without replying to anybody (the node was killed).

        Unlike removing the peers one by one, a WANTED node does not enter the CS.
        """
        self.has_permission.clear()
        self.deferred.clear()
        self.state = State.IDLE
        self.my_request = None
        self.log.info("mutex reset: no peers, IDLE")

    def request(self) -> None:
        """Start waiting for the CS; ask only for the permissions I don't hold."""
        if self.state is not State.IDLE:
            raise RuntimeError(f"request() in state {self.state.name}")
        self.state = State.WANTED
        self.my_request = (self.clock.tick(), self.me)
        self.granted.clear()
        missing = [j for j, has in self.has_permission.items() if not has]
        self.log.info(f"WANTED ts={self.my_request[0]}, asking {missing or 'nobody'}")
        for j in missing:
            self.send(j, "REQUEST", ts=self.my_request[0])
        self._check()

    def release(self) -> None:
        """Leave the CS and give the permission to everyone I deferred."""
        if self.state is not State.HELD:
            raise RuntimeError(f"release() in state {self.state.name}")
        self.state = State.IDLE
        self.my_request = None
        self.granted.clear()
        self.log.info(f"RELEASED, replying to {sorted(self.deferred) or 'nobody'}")
        for j in sorted(self.deferred):
            self.has_permission[j] = False
            self.send(j, "REPLY")
        self.deferred.clear()

    def on_request(self, j: str, ts: int) -> None:
        """Peer j asks for the permission of our pair."""
        i_am_older = self.my_request is not None and self.my_request < (ts, j)
        if self.state is State.HELD or (self.state is State.WANTED and i_am_older):
            self.deferred.add(j)
            self.log.info(f"deferred REQUEST from {j} ts={ts}")
            return
        # j has priority (or I don't need it): give the permission away.
        self.has_permission[j] = False
        self.send(j, "REPLY")
        if self.state is State.WANTED:
            # Tricky case: I held it without asking, so j doesn't know I need it back.
            # Ask again with my original timestamp to keep my place in the order.
            assert self.my_request is not None  # always set while WANTED
            self.log.info(f"yielded to older {j} ts={ts}, requesting again")
            self.send(j, "REQUEST", ts=self.my_request[0])

    def on_reply(self, j: str) -> None:
        """Peer j gives me the permission of our pair."""
        self.has_permission[j] = True
        self._check()

    def _check(self) -> None:
        """Enter the CS once I hold every permission – the only place that decides it."""
        if self.state is State.WANTED and all(self.has_permission.values()):
            assert self.my_request is not None  # always set while WANTED
            self.state = State.HELD
            self.granted.set()
            self.log.info(f"HELD - entering CS (ts={self.my_request[0]})")