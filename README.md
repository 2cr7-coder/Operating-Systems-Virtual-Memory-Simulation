# Virtual Memory Simulation (Operating Systems)

A Python simulation comparing three classic **Page Replacement Algorithms** (**FIFO**, **LRU**, and **Optimal**) under a realistic Zipfian page-access workload.

## Team Members
- **Ahmed Nader Ahmed** (250103993) — LRU (OrderedDict), Trace Simulation, Integration & Testing
- **Mohamed Amr Abdeltawab** (250103899) — Core Concepts & FIFO Algorithm
- **Ahmed Mohamed Refaat** (230103897) — Optimal Algorithm & Testing

## Project Structure
- `fifo_cache.py`: FIFO replacement simulation (`simulate_fifo`)
- `lru_cache.py`: O(1) LRU cache using `collections.OrderedDict` (`LRUCache`)
- `optimal_cache.py`: Belady's Optimal replacement simulation (`simulate_optimal`)
- `traces.py`: Zipfian workload generator (`make_trace`) and simulation helper
- `compare.py`: Runs FIFO, LRU, and Optimal on the same trace and prints a comparison table
- `test_fifo.py`, `test_lru.py`, `test_optimal.py`: Unit tests (`pytest`)

## How to Run

Run the comparison script:

    python3 compare.py

Run the unit tests:

    pytest -v

## Sample Results (`length=500`, `n_unique=50`, `capacity=10`, `seed=42`)
| Algorithm | Hit Rate | Fault Rate | Page Faults |
| :--- | :---: | :---: | :---: |
| FIFO | 45.00% | 55.00% | 275 / 500 |
| LRU | 50.60% | 49.40% | 247 / 500 |
| Optimal | 69.60% | 30.40% | 152 / 500 |
