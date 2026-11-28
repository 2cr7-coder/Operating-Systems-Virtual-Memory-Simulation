from traces import make_trace, simulate
from lru_cache import LRUCache
from fifo_cache import simulate_fifo
from optimal_cache import simulate_optimal

def main():
    trace = make_trace(n_unique=50, length=500, seed=42)
    cap = 10
    fifo_hr = simulate_fifo(trace, cap)
    lru_hr = simulate(LRUCache, trace, cap)
    opt_hr = simulate_optimal(trace, cap)

    print(f"Trace length: {len(trace)} | Unique pages: 50 | Frames: {cap}\n")
    for name, hr in [("FIFO", fifo_hr), ("LRU", lru_hr), ("Optimal", opt_hr)]:
        faults = round((1 - hr) * len(trace))
        print(f"{name:8s} | Hit Rate: {hr:.2%} | Fault Rate: {1-hr:.2%} | Page Faults: {faults}/{len(trace)}")

if __name__ == "__main__":
    main()
