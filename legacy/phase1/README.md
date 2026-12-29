# The earlier cache-only version

The first version of this project compared three page-replacement algorithms over a Zipfian
trace of bare page numbers. It could not say what a page was, where it lived, or what an
address cost, which is why the full simulator exists. The files here are kept unchanged.

| file | contents |
| --- | --- |
| `fifo_cache.py` | `simulate_fifo(trace, capacity)` |
| `lru_cache.py` | `LRUCache` on `collections.OrderedDict` |
| `optimal_cache.py` | `simulate_optimal(trace, capacity)` (Belady) |
| `traces.py` | `make_trace(n_unique, length, seed)` and `simulate(...)` |
| `compare.py` | runs the three policies on one trace |
| `test_*.py` | the original unit tests |

`python3 main.py parity` runs these files and checks the current engine against them. The
current engine reproduces every number here exactly.
