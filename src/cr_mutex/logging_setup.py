"""Logging where every line carries the node's Lamport time and ID (requirement R7).

Example line:  [L=0042] [192.168.56.11:8001] recv REQUEST from 192.168.56.12:8001 ts=40
"""

import logging
import sys
from pathlib import Path

from cr_mutex.clock import LamportClock

FORMAT = "[L=%(lamport)04d] [%(node_id)s] %(message)s"


class _StampFilter(logging.Filter):
    """Adds the current Lamport time and the node ID to every record.

    The clock is read when the line is logged, not when the logger is created, so every line
    shows the time at which the event happened.
    """

    def __init__(self, node_id: str, clock: LamportClock) -> None:
        super().__init__()
        self.node_id = node_id
        self.clock = clock

    def filter(self, record: logging.LogRecord) -> bool:
        record.lamport = self.clock.value
        record.node_id = self.node_id
        return True


def setup_logging(
    node_id: str, clock: LamportClock, log_dir: str | Path = "logs"
) -> logging.Logger:
    """Return the logger of one node: console + file `<log_dir>/<ip>_<port>.log` (appended).

    Each node gets its own logger (named by its ID), so several nodes in one process – as in
    the integration tests – do not mix their lines. Calling it again for the same node replaces
    the old handlers instead of adding duplicates.
    """
    logger = logging.getLogger(f"cr_mutex.node.{node_id}")
    logger.setLevel(logging.INFO)
    logger.propagate = False  # do not print every line a second time via the root logger

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    for old_filter in list(logger.filters):
        logger.removeFilter(old_filter)

    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    # ':' is not allowed in Windows file names
    log_file = log_dir / f"{node_id.replace(':', '_')}.log"

    formatter = logging.Formatter(FORMAT)
    for handler in (
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_file, encoding="utf-8"),
    ):
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    logger.addFilter(_StampFilter(node_id, clock))
    return logger
