"""HTTP routes: /api/... controls the node, /internal/... is node-to-node traffic."""

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from cr_mutex.node import Node, NodeError, Rejected


def create_app(node: Node) -> FastAPI:
    app = FastAPI(title=f"cr_mutex node {node.id}")

    @app.exception_handler(NodeError)
    async def node_error(request: Request, exc: NodeError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(Rejected)
    async def rejected(request: Request, exc: Rejected) -> JSONResponse:
        node.log.warning(str(exc))
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    # A killed node answers node-to-node traffic with 503, as if it were not there.

    @app.post("/internal/message")
    async def message(body: dict) -> Response:
        if node.killed:
            return Response(status_code=503)
        node.on_message(body)
        return Response(status_code=200)  # 200 = processed, the sender's ACK

    @app.get("/internal/state", response_model=None)
    async def state() -> dict | Response:
        if node.killed:
            return Response(status_code=503)
        return node.internal_state()

    @app.get("/api/status")
    async def status() -> dict:
        return node.status()

    @app.get("/api/read")
    async def read() -> dict:
        return node.read()

    @app.post("/api/write/{value}")
    async def write(value: int) -> dict:
        return await node.write(value)

    @app.post("/api/increment")
    async def increment() -> dict:
        return await node.increment()

    @app.post("/api/enter_cs")
    async def enter_cs() -> dict:
        await node.enter_cs()
        return node.status()

    @app.post("/api/leave_cs")
    async def leave_cs() -> dict:
        await node.leave_cs()
        return node.status()

    @app.post("/api/join/{ip}/{port}")
    async def join(ip: str, port: int) -> dict:
        await node.join(f"{ip}:{port}")
        return node.status()

    @app.post("/api/leave")
    async def leave() -> dict:
        await node.leave()
        return node.status()

    @app.post("/api/kill")
    async def kill() -> dict:
        await node.kill()
        return node.status()

    @app.post("/api/revive")
    async def revive() -> dict:
        node.revive()
        return node.status()

    @app.post("/api/delay/{ms}")
    async def delay(ms: int) -> dict:
        node.set_delay(ms)
        return node.status()

    return app
