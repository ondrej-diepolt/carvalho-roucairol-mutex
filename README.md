# DSVA – Carvalho–Roucairol: shared variable

Semester project: distributed mutual exclusion using the **Carvalho–Roucairol** algorithm on a complete graph,
with a **shared variable** as the functionality, implemented in Python + REST (HTTP).

Author: Ondřej Diepolt (DIEPOOND)

## Status

Project skeleton – the algorithm is not implemented yet.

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

