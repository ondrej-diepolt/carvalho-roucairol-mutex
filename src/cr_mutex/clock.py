"""Lamport logical clock.

Rules (docs/algorithm.md, section 3):
- before every message a node sends (and before creating a request) it calls tick();
- on every received message it calls update(received_clock), i.e. max(mine, received) + 1.

So if event a can influence event b, a has a smaller clock value than b. Only touched from the
node's single event loop (D1), so no lock is needed.
"""


class LamportClock:
    def __init__(self) -> None:
        self.value = 0

    def tick(self) -> int:
        """Local event or send: advance by one and return the new value."""
        self.value += 1
        return self.value

    def update(self, received: int) -> int:
        """Message received: jump past the sender's time and return the new value."""
        self.value = max(self.value, received) + 1
        return self.value
