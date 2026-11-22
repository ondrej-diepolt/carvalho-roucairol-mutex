"""A node: glues the mutex, Lamport clock, logging and transport together."""

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

import httpx

from cr_mutex.clock import LamportClock
from cr_mutex.logging_setup import setup_logging
from cr_mutex.mutex import Mutex, State
from cr_mutex.transport import Transport


class NodeError(Exception):
    """An operation that is not allowed in the node's current state."""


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
        self._tasks: set[asyncio.Task] = set()

    # --- messages ---

    def _send(self, peer: str, type: str, **data) -> asyncio.Task:
        """Stamp and log the message now, deliver it in the background.

        Called synchronously from the mutex, so the clock and the log order match the moment
        the algorithm decided to send.
        """
        message = {"type": type, "sender": self.id, "clock": self.clock.tick(), **data}
        self.log.info(f"send {type} to {peer}{_fmt(data)}")
        task = asyncio.create_task(self._deliver(peer, message))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _broadcast(self, type: str, **data) -> None:
        """Send to all peers and wait until each one has processed the message."""
        await asyncio.gather(*[self._send(peer, type, **data) for peer in self.mutex.peers])

    async def _deliver(self, peer: str, message: dict) -> None:
        if not await self.transport.send(peer, message):
            self.log.warning(f"send {message['type']} to {peer} failed")

    def on_message(self, message: dict) -> None:
        """Handle one incoming message. Runs without awaiting, so it is never interrupted."""
        self.clock.update(message["clock"])
        type, sender = message["type"], message["sender"]
        data = {k: v for k, v in message.items() if k not in ("type", "sender", "clock")}
        self.log.info(f"recv {type} from {sender}{_fmt(data)}")
        if type == "REQUEST":
            self.mutex.on_request(sender, data["ts"])
        elif type == "REPLY":
            self.mutex.on_reply(sender)
        elif type == "UPDATE":
            self._on_update(data["value"], data["version"])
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
        async with self._cs_lock:
            self.mutex.request()
            await self.mutex.granted.wait()
            try:
                yield
            finally:
                self.mutex.release()

    async def enter_cs(self) -> None:
        if self.mutex.state is not State.IDLE:
            raise NodeError("already in or waiting for the CS")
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
                yield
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
            "killed": not self.transport.enabled,
        }


def _fmt(data: dict) -> str:
    return "".join(f" {k}={v}" for k, v in data.items())
