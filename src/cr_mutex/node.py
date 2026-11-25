"""A node: glues the mutex, Lamport clock, logging and transport together."""

import asyncio
from collections.abc import Coroutine
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from pathlib import Path

import httpx

from cr_mutex.clock import LamportClock
from cr_mutex.logging_setup import setup_logging
from cr_mutex.mutex import Mutex
from cr_mutex.transport import Transport


class NodeError(Exception):
    """An operation that is not allowed in the node's current state."""


class Rejected(NodeError):
    """A message from a node that is not a member of this node's group."""


class Killed(NodeError):
    """The node was killed while the operation was waiting or running."""


class Node:
    def __init__(self, node_id: str, client: httpx.AsyncClient, log_dir: str | Path = "logs"):
        self.id = node_id
        self.clock = LamportClock()
        self.log = setup_logging(node_id, self.clock, log_dir)
        self.transport = Transport(client)
        self.mutex = Mutex(node_id, self.clock, self._send, self.log)
        self.value = 0  # this node's copy of the shared variable
        self.version = 0  # number of writes so far, a higher version is newer

        self._cs_lock = asyncio.Lock()  # one CS use at a time on this node
        self._manual_cs: AsyncExitStack | None = None  # set between enter_cs and leave_cs
        self._manual_lock = asyncio.Lock()  # enter_cs, leave_cs and operations inside take turns
        self.join_timeout = 30  # seconds
        self.probe_interval = 2.0  # seconds between probes while waiting for the CS
        self._joining: int | None = None  # number of the running join attempt
        self._welcomed = asyncio.Event()
        self._tasks: set[asyncio.Task] = set()
        self._sending: dict[str, set[asyncio.Task]] = {}  # messages on their way, by peer
        self._admissions: set[asyncio.Task] = set()  # running _admit() tasks
        # Every kill starts a new life. Work started in an earlier life must not change the
        # state of the new one, so it compares the life it started in with the current one.
        self._life = 0

    # --- messages ---

    def _send(self, peer: str, type: str, /, **data) -> asyncio.Task:
        """Stamp and log the message now, deliver it in the background.

        Called synchronously from the mutex, so the clock and the log order match the moment
        the algorithm decided to send.
        """
        message = {"type": type, "sender": self.id, "clock": self.clock.tick(), **data}
        self.log.info(f"send {type} to {peer}{_fmt(data)}")
        task = self._start(self._deliver(peer, message, self._life))
        sending = self._sending.setdefault(peer, set())
        sending.add(task)
        task.add_done_callback(sending.discard)
        return task

    def _start(self, coroutine: Coroutine) -> asyncio.Task:
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)  # asyncio keeps only weak references to tasks
        task.add_done_callback(self._tasks.discard)
        return task

    async def _broadcast(self, type: str, /, **data) -> None:
        """Send to all peers and wait until each one has processed the message."""
        await asyncio.gather(*[self._send(peer, type, **data) for peer in self.mutex.peers])

    async def _deliver(self, peer: str, message: dict, life: int) -> bool:
        delivered = await self.transport.send(peer, message)
        if delivered:
            return True
        if life != self._life:
            self.log.info(f"send {message['type']} to {peer} dropped, the node was killed")
        else:
            self.log.warning(f"send {message['type']} to {peer} failed")
            await self._peer_failed(peer)
        return False

    async def _peer_failed(self, peer: str) -> None:
        """Drop a dead peer, after taking the newest copy of the variable from the others.

        The peer may have died in the middle of a write, having updated only some replicas.
        It was in the CS then, so it held every permission: every node must contact it before
        entering the CS again, finds it dead here, and synchronizes before it can enter.
        """
        if peer not in self.mutex.peers:
            return
        life = self._life
        others = [p for p in self.mutex.peers if p != peer]
        states = await asyncio.gather(*(self.transport.get_state(p) for p in others))
        if life != self._life:
            return  # killed meanwhile, the group is gone
        for other, state in zip(others, states, strict=True):
            if state is not None and state["version"] > self.version:
                self.log.info(f"synchronized from {other}")
                self._set_value(state["value"], state["version"])
        self.mutex.remove_peer(peer)

    def on_message(self, message: dict) -> None:
        """Handle one incoming message. Runs without awaiting, so it is never interrupted."""
        self.clock.update(message["clock"])
        type, sender = message["type"], message["sender"]
        data = {k: v for k, v in message.items() if k not in ("type", "sender", "clock")}
        self.log.info(f"recv {type} from {sender}{_fmt(data)}")
        if sender not in self.mutex.peers and type not in ("JOIN", "WELCOME"):
            raise Rejected(f"rejected {type} from {sender}, not a member")
        if type == "REQUEST":
            self.mutex.on_request(sender, data["ts"])
        elif type == "REPLY":
            self.mutex.on_reply(sender)
        elif type == "UPDATE":
            self._on_update(data["value"], data["version"])
        elif type == "JOIN":
            task = self._start(self._admit(sender, data["attempt"]))
            self._admissions.add(task)
            task.add_done_callback(self._admissions.discard)
        elif type == "ADD_PEER":
            self._add_newcomer(data["peer"])
        elif type == "WELCOME":
            self._on_welcome(**data)
        elif type == "LEAVE":
            self.mutex.remove_peer(sender)
        else:
            raise NodeError(f"unknown message type {type}")

    def _on_update(self, value: int, version: int) -> None:
        if version > self.version:
            self._set_value(value, version)
        else:
            self.log.info(f"ignored UPDATE version {version}, mine is {self.version}")

    # --- critical section ---

    @asynccontextmanager
    async def critical_section(self):
        life = self._life
        async with self._cs_lock:
            self._check_alive(life)  # killed while waiting for the lock
            self.mutex.request()
            await self._wait_for_permissions(life)
            self._check_alive(life)  # woken up by the kill, not granted
            try:
                yield
            finally:
                if life == self._life:  # after a kill the mutex was reset, nothing to release
                    self.mutex.release()
            self._check_alive(life)  # killed inside the CS: the operation did not complete

    async def _wait_for_permissions(self, life: int) -> None:
        """Wait until the mutex grants the CS, probing the peers I wait for meanwhile (D8).

        A peer that dies after receiving my REQUEST makes no send of mine fail, I have
        nothing more to send it. Without the probe I would wait for its REPLY forever.
        """
        while not self.mutex.granted.is_set():
            with suppress(TimeoutError):
                await asyncio.wait_for(self.mutex.granted.wait(), self.probe_interval)
                return
            await self._probe_missing(life)

    async def _probe_missing(self, life: int) -> None:
        missing = [j for j, has in self.mutex.has_permission.items() if not has]
        self.log.info(f"probing {missing}")
        states = await asyncio.gather(*(self.transport.get_state(j) for j in missing))
        if life != self._life:
            return  # killed meanwhile: the probes failed because of me
        for j, state in zip(missing, states, strict=True):
            if j not in self.mutex.peers:  # it left meanwhile
                continue
            if state is None:
                self.log.warning(f"probe of {j} failed")
                await self._peer_failed(j)
            elif self.id not in state["peers"]:
                # j was killed and revived since: alive, but it forgot our pair and my
                # REQUEST, so it will never reply. For me the old j is dead.
                self.log.warning(f"probe of {j}: it no longer lists me as a peer")
                await self._peer_failed(j)

    def _check_alive(self, life: int) -> None:
        if life != self._life:
            raise Killed("the node was killed")

    async def enter_cs(self) -> None:
        async with self._manual_lock:
            if self._manual_cs is not None:
                raise NodeError("already in the CS")
            stack = AsyncExitStack()
            await stack.enter_async_context(self.critical_section())
            self._manual_cs = stack

    async def leave_cs(self) -> None:
        """Leave the manually held CS, after the operation running inside it has finished."""
        if self._manual_cs is None:
            raise NodeError("not in the CS")
        stack, self._manual_cs = self._manual_cs, None
        async with self._manual_lock:
            await stack.aclose()

    @asynccontextmanager
    async def _operation(self):
        """The CS for one operation: the manually held one if there is one, else its own."""
        async with self._manual_lock:
            if self._manual_cs is not None:
                life = self._life
                yield
                self._check_alive(life)
                return
        async with self.critical_section():
            yield

    def read(self) -> dict:
        """The local copy, no CS needed (D4)."""
        return {"value": self.value, "version": self.version}

    async def write(self, value: int) -> dict:
        """Set the variable on all nodes; the CS is released once every peer has it."""
        async with self._operation():
            return await self._replicate(value)

    async def increment(self) -> dict:
        """Read and write in one CS, so no other write can come in between (D5)."""
        async with self._operation():
            return await self._replicate(self.value + 1)

    async def _replicate(self, value: int) -> dict:
        self._set_value(value, self.version + 1)
        await self._broadcast("UPDATE", **self.read())
        return self.read()

    def _set_value(self, value: int, version: int) -> None:
        self.value, self.version = value, version
        self.log.info(f"value = {value} (version {version})")

    async def join(self, member: str) -> None:
        """Become a member of the group `member` is in."""
        if member == self.id:
            raise NodeError("a node cannot join itself")
        if self._cs_lock.locked():
            raise NodeError("the node is using its CS or already joining")
        async with self._cs_lock:  # operations called meanwhile wait and run in the group
            if self.mutex.peers:
                raise NodeError("already in a group")
            self._welcomed.clear()
            self._joining = attempt = self.clock.tick()
            life = self._life
            try:
                with suppress(TimeoutError):
                    async with asyncio.timeout(self.join_timeout):
                        if await self._send(member, "JOIN", attempt=attempt):
                            await self._welcomed.wait()
            finally:
                self._joining = None
            self._check_alive(life)
            if not self._welcomed.is_set():
                raise NodeError(f"{member} did not admit this node")
        self.log.info(f"joined the group through {member}")

    async def _admit(self, newcomer: str, attempt: int) -> None:
        async with self._operation():
            # The CS may have taken long: the newcomer may have given up or joined elsewhere.
            state = await self.transport.get_state(newcomer)
            if state is None or state["joining"] != attempt:
                self.log.info(f"{newcomer} no longer waits for this join")
                return
            self.mutex.remove_peer(newcomer)  # an entry from its earlier membership
            await self._broadcast("ADD_PEER", peer=newcomer)
            members = [*self.mutex.peers, self.id]
            self._add_newcomer(newcomer)
            await self._send(newcomer, "WELCOME", attempt=attempt, peers=members, **self.read())

    def _add_newcomer(self, newcomer: str) -> None:
        # Messages still on their way belong to its earlier membership, the new one must not
        # receive them.
        for task in list(self._sending.get(newcomer, ())):
            task.cancel()
        self.mutex.add_peer(newcomer, has_permission=True)

    def _on_welcome(self, attempt: int, peers: list[str], value: int, version: int) -> None:
        if attempt != self._joining:
            raise Rejected(f"rejected WELCOME for join attempt {attempt}")
        self._joining = None
        self._set_value(value, version)
        for peer in peers:
            self.mutex.add_peer(peer, has_permission=False)
        self._welcomed.set()

    async def leave(self) -> None:
        """Leave the group; inside the CS, so the pairs disappear with permissions held here."""
        async with self._operation():
            if not self.mutex.peers:
                raise NodeError("not in a group")
            await self._broadcast("LEAVE")
            self._reset()
        self.log.info("left the group")

    def _reset(self) -> None:
        """Become a lone node."""
        for peer in self.mutex.peers:
            self.mutex.remove_peer(peer)

    def internal_state(self) -> dict:
        return {**self.read(), "joining": self._joining, "peers": self.mutex.peers}

    # --- kill and revive ---

    @property
    def killed(self) -> bool:
        return not self.transport.enabled

    async def kill(self) -> None:
        """Simulate a crash: cut node-to-node communication and forget the group.

        The process and the control API keep running. Everything the node was doing in the
        group is abandoned: operations waiting for or inside the CS and a running join fail,
        an admission stops, messages still on their way are dropped.
        """
        self.transport.kill()
        self._life += 1
        for task in list(self._admissions):
            task.cancel()
        self.mutex.reset()
        self.mutex.granted.set()  # wakes operations waiting for the CS, they see the kill
        self._joining = None
        self._welcomed.set()  # wakes a join waiting for WELCOME, it sees the kill
        self.log.warning("killed: node-to-node communication cut, group forgotten")
        if self._manual_cs is not None:  # leave the CS held by enter_cs, freeing its lock
            stack, self._manual_cs = self._manual_cs, None
            with suppress(Killed):
                await stack.aclose()

    def revive(self) -> None:
        """Restore communication only; the node stays alone until it joins again."""
        self.transport.revive()
        self.log.warning("revived: communication restored, alone until join")

    # --- control ---

    def set_delay(self, ms: int) -> None:
        self.transport.delay_ms = ms
        self.log.info(f"delay set to {ms} ms")

    def status(self) -> dict:
        return {
            "id": self.id,
            "clock": self.clock.value,
            "state": self.mutex.state.name,
            "peers": {p: self.mutex.has_permission[p] for p in self.mutex.peers},
            "deferred": sorted(self.mutex.deferred),
            **self.read(),
            "delay_ms": self.transport.delay_ms,
            "killed": self.killed,
        }


def _fmt(data: dict) -> str:
    return "".join(f" {k}={v}" for k, v in data.items())
