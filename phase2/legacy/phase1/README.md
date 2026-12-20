# Phase 1 (kept as submitted)

The phase 1 submission compared three page replacement algorithms over a
Zipfian page-number trace. Nothing in this folder was changed for phase 2.

| file | contents |
| --- | --- |
| `fifo_cache.py` | `simulate_fifo(trace, capacity)` |
| `lru_cache.py` | `LRUCache` on `collections.OrderedDict` |
| `optimal_cache.py` | `simulate_optimal(trace, capacity)` (Belady) |
| `traces.py` | `make_trace(n_unique, length, seed)` and `simulate(...)` |
| `compare.py` | runs the three policies on one trace |
| `test_*.py` | the original unit tests |

`python3 main.py parity` runs these files and checks the phase 2 engine against
them. The phase 2 engine reproduces every phase 1 number exactly.
