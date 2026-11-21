"""Integration test helpers: several real nodes in one event loop, HTTP routed in memory."""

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
        self.router.apps[node_id] = httpx.ASGITransport(app=create_app(node))
        self.nodes[node_id] = node
        return node

    def __getitem__(self, node_id: str) -> Node:
        return self.nodes[node_id]

    async def api(self, node_id: str, method: str, path: str) -> httpx.Response:
        return await self.client.request(method, f"http://{node_id}/api/{path}")


@pytest.fixture
async def cluster(tmp_path):
    """`cluster(n)` builds n fully connected nodes 10.0.0.1:8001 ... 10.0.0.n:8001."""
    clusters = []

    def build(n: int) -> Cluster:
        c = Cluster(tmp_path)
        ids = [f"10.0.0.{k}:8001" for k in range(1, n + 1)]
        for node_id in ids:
            c.add(node_id)
        # Until join exists: wire the pairs directly, the earlier node holds the permission.
        for a, older in enumerate(ids):
            for newer in ids[a + 1 :]:
                c[older].mutex.add_peer(newer, has_permission=True)
                c[newer].mutex.add_peer(older, has_permission=False)
        clusters.append(c)
        return c

    yield build
    for c in clusters:
        await c.client.aclose()
