"""Start one node: python -m cr_mutex <ip> <port>"""

import argparse
import asyncio

import httpx
import uvicorn

from cr_mutex.api import create_app
from cr_mutex.node import Node


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m cr_mutex", description=__doc__)
    parser.add_argument("ip", help="this node's IP address as other nodes reach it")
    parser.add_argument("port", type=int)
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    async with httpx.AsyncClient(timeout=5) as client:
        node = Node(f"{args.ip}:{args.port}", client)
        node.log.info("node started")
        # Bind to all interfaces so other machines can connect; the ID keeps the given IP.
        config = uvicorn.Config(
            create_app(node), host="0.0.0.0", port=args.port, access_log=False, log_level="warning"
        )
        await uvicorn.Server(config).serve()


if __name__ == "__main__":
    asyncio.run(main())
