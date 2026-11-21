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

        self._cs_lock = asyncio.Lock()  # one CS use at a time on this node
        self._manual_cs: AsyncExitStack | None = None  # set between enter_cs and leave_cs
        self._tasks: set[asyncio.Task] = set()

    # --- messages ---

    def _send(self, peer: str, type: str, **data) -> None:
        """Stamp and log the message now, deliver it in the background.

        Called synchronously from the mutex, so the clock and the log order match the moment
        the algorithm decided to send.
        """
        message = {"type": type, "sender": self.id, "clock": self.clock.tick(), **data}
        self.log.info(f"send {type} to {peer}{_fmt(data)}")
        task = asyncio.create_task(self._deliver(peer, message))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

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
        else:
            raise NodeError(f"unknown message type {type}")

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
        if self._manual_cs is not None or self.mutex.state is not State.IDLE:
            raise NodeError("already in or waiting for the CS")
        stack = AsyncExitStack()
        self._manual_cs = stack
        try:
            await stack.enter_async_context(self.critical_section())
        except BaseException:
            self._manual_cs = None
            raise

    async def leave_cs(self) -> None:
        if self._manual_cs is None or self.mutex.state is not State.HELD:
            raise NodeError("not in the CS")
        stack, self._manual_cs = self._manual_cs, None
        await stack.aclose()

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
            "delay_ms": self.transport.delay_ms,
            "killed": not self.transport.enabled,
        }


def _fmt(data: dict) -> str:
    return "".join(f" {k}={v}" for k, v in data.items())
