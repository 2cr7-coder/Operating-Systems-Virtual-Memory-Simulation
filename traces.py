import random

def make_trace(n_unique=2000, length=20000, seed=42):
    """Zipf: قلة من الإيميلات بتتكرر كتير."""
    random.seed(seed)
    weights = [1 / (i + 1) for i in range(n_unique)]
    return random.choices(range(n_unique), weights, k=length)

def simulate(cache_cls, trace, capacity):
    cache, hits = cache_cls(capacity), 0
    for k in trace:
        if cache.get(k) is not None:
            hits += 1
        else:
            cache.put(k, 1)
    return hits / len(trace)
