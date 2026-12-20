def simulate_optimal(trace, capacity):
    cache = set()
    hits = 0
    for i, k in enumerate(trace):
        if k in cache:
            hits += 1
        else:
            if len(cache) < capacity:
                cache.add(k)
            else:
                farthest = -1
                victim = None
                for item in cache:
                    try:
                        next_use = trace[i+1:].index(item)
                    except ValueError:
                        next_use = float('inf')
                    if next_use > farthest:
                        farthest = next_use
                        victim = item
                cache.remove(victim)
                cache.add(k)
    return hits / len(trace)
