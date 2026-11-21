# DSVA – Carvalho–Roucairol: shared variable

Semester project: distributed mutual exclusion using the **Carvalho–Roucairol** algorithm on a complete graph,
with a **shared variable** as the functionality, implemented in Python + REST (HTTP).

Author: Ondřej Diepolt (DIEPOOND)

## Status

A single node runs and enters the critical section over REST. Shared variable, join/leave and
failure handling are not implemented yet.

## Documentation

- [`docs/assignment.md`](docs/assignment.md) – original assignment
- [`docs/faq.md`](docs/faq.md) – semester project FAQ
- [`docs/requirements.md`](docs/requirements.md) – specification, requirements checklist, design decisions
- [`docs/algorithm.md`](docs/algorithm.md) – algorithm description and pseudocode


## Running

Requires Python ≥ 3.11.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

pytest                             # run the tests
ruff check .                       # lint
```

### Start a node

```bash
python -m cr_mutex <ip> <port>     # e.g. python -m cr_mutex 127.0.0.1 8001
```

The node ID is `<ip>:<port>`, so use the address other nodes reach it at (not `localhost`
when running across machines). The server listens on all interfaces. Logs go to the console
and to `logs/<ip>_<port>.log`; every line starts with the Lamport time and the node ID.

### Control a node

```bash
curl http://127.0.0.1:8001/api/status
curl -X POST http://127.0.0.1:8001/api/enter_cs
curl -X POST http://127.0.0.1:8001/api/leave_cs
curl -X POST http://127.0.0.1:8001/api/delay/1000    # delay every sent message by 1000 ms
```

| Call | Effect |
|---|---|
| `GET /api/status` | ID, Lamport clock, state, peers with permissions, deferred requests, delay |
| `POST /api/enter_cs` | enter the critical section; answers once the node is inside |
| `POST /api/leave_cs` | leave the critical section |
| `POST /api/delay/{ms}` | delay before every message this node sends |

