"""Integration test helpers: several real nodes in one event loop, HTTP routed in memory."""

import asyncio

import httpx
import pytest

from cr_mutex.api import create_app
from cr_mutex.node import Node


class Router(httpx.AsyncBaseTransport):
    """Sends `http://<ip>:<port>/...` to the FastAPI app of that node, without sockets."""

    def __init__(self) -> None:
        self.apps: dict[str, httpx.ASGITransport] = {}

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        app = self.apps.get(f"{request.url.host}:{request.url.port}")
        if app is None:
            raise httpx.ConnectError("no such node", request=request)
        return await app.handle_async_request(request)


class Cluster:
    def __init__(self, log_dir) -> None:
        self.router = Router()
        self.client = httpx.AsyncClient(transport=self.router, timeout=10)
        self.log_dir = log_dir
        self.nodes: dict[str, Node] = {}

    def add(self, node_id: str) -> Node:
        node = Node(node_id, self.client, log_dir=self.log_dir)
        node.probe_interval = 0.05  # a test waiting for a dead peer must not take seconds
        self.router.apps[node_id] = httpx.ASGITransport(app=create_app(node))
        self.nodes[node_id] = node
        return node

    def __getitem__(self, node_id: str) -> Node:
        return self.nodes[node_id]

    async def api(self, node_id: str, method: str, path: str) -> httpx.Response:
        """Call the control API; a request that hangs fails the test instead of blocking it."""
        async with asyncio.timeout(30):
            return await self.client.request(method, f"http://{node_id}/api/{path}")

    async def join(self, node_id: str, member: str) -> httpx.Response:
        ip, port = member.split(":")
        return await self.api(node_id, "POST", f"join/{ip}/{port}")

    def log_of(self, node_id: str) -> str:
        name = node_id.replace(":", "_") + ".log"
        return (self.log_dir / name).read_text(encoding="utf-8")

    def assert_group(self, *ids: str) -> None:
        """The nodes form one complete graph with one permission per pair and equal replicas."""
        for a in ids:
            assert self[a].mutex.peers == sorted(set(ids) - {a})
            assert self[a].read() == self[ids[0]].read()
            for b in self[a].mutex.peers:
                holders = self[a].mutex.has_permission[b] + self[b].mutex.has_permission[a]
                assert holders == 1, f"pair {a}, {b} has {holders} permission holders"


@pytest.fixture
async def cluster(tmp_path):
    """`await cluster(n)` builds a group of n nodes 10.0.0.1:8001 ... 10.0.0.n:8001.

    Everybody joins through the first node, so the earlier node of a pair holds the permission.
    """
    clusters = []

    async def build(n: int) -> Cluster:
        c = Cluster(tmp_path)
        ids = [f"10.0.0.{k}:8001" for k in range(1, n + 1)]
        for node_id in ids:
            c.add(node_id)
        clusters.append(c)
        for node_id in ids[1:]:
            response = await c.join(node_id, ids[0])
            assert response.status_code == 200, response.text
        return c

    yield build
    for c in clusters:
        await c.client.aclose()
