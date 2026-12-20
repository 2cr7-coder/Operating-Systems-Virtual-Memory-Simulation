def simulate_fifo(trace, capacity):
    cache = []
    hits = 0
    for k in trace:
        if k in cache:
            hits += 1
        else:
            if len(cache) < capacity:
                cache.append(k)
            else:
                cache.pop(0)  # شيل أقدم عنصر دخل (First In)
                cache.append(k)
    return hits / len(trace)
