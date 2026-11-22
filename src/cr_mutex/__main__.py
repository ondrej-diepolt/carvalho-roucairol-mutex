"""Start one node: python -m cr_mutex <ip> <port> [<peer_ip> <peer_port>]"""

import argparse
import asyncio

import httpx
import uvicorn

from cr_mutex.api import create_app
from cr_mutex.node import Node, NodeError


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m cr_mutex", description=__doc__)
    parser.add_argument("ip", help="this node's IP address as other nodes reach it")
    parser.add_argument("port", type=int)
    parser.add_argument("peer_ip", nargs="?", help="any member of the group to join")
    parser.add_argument("peer_port", nargs="?", type=int)
    args = parser.parse_args()
    if args.peer_ip and args.peer_port is None:
        parser.error("peer_ip needs peer_port")
    return args


async def main() -> None:
    args = parse_args()
    async with httpx.AsyncClient(timeout=5) as client:
        node = Node(f"{args.ip}:{args.port}", client)
        node.log.info("node started")
        # Bind to all interfaces so other machines can connect; the ID keeps the given IP.
        config = uvicorn.Config(
            create_app(node), host="0.0.0.0", port=args.port, access_log=False, log_level="warning"
        )
        server = uvicorn.Server(config)
        serving = asyncio.create_task(server.serve())
        if args.peer_ip:
            while not server.started and not serving.done():  # must be able to receive WELCOME
                await asyncio.sleep(0.05)
            try:
                await node.join(f"{args.peer_ip}:{args.peer_port}")
            except NodeError as error:
                node.log.error(f"join failed: {error}")
        await serving


if __name__ == "__main__":
    asyncio.run(main())
