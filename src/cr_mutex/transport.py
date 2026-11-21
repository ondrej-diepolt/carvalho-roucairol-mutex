"""Outgoing node-to-node HTTP: message delay, the kill switch, and "did it arrive"."""

import asyncio

import httpx


class Transport:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.delay_ms = 0  # slept before every outgoing message (simulates a slow link)
        self.enabled = True  # False while the node is killed: nothing leaves the node

    async def send(self, peer: str, message: dict) -> bool:
        """POST a message to a peer; True only if the peer answered 200 (= processed it)."""
        response = await self._call("POST", peer, "/internal/message", json=message)
        return response is not None

    async def get_state(self, peer: str) -> dict | None:
        """The peer's copy of the variable, or None if it is unreachable."""
        response = await self._call("GET", peer, "/internal/state")
        return response.json() if response is not None else None

    async def _call(self, method: str, peer: str, path: str, **kwargs) -> httpx.Response | None:
        if self.delay_ms:
            await asyncio.sleep(self.delay_ms / 1000)
        if not self.enabled:  # checked after the delay: the node may have been killed meanwhile
            return None
        try:
            response = await self.client.request(method, f"http://{peer}{path}", **kwargs)
        except httpx.HTTPError:
            return None
        return response if response.status_code == 200 else None
