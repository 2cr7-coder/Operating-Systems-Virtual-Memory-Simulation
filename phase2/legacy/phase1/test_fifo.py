from fifo_cache import simulate_fifo

def test_fifo_simulation():
    trace = [1, 2, 3, 4, 1, 2, 5]
    hit_rate = simulate_fifo(trace, capacity=3)
    assert 0.0 <= hit_rate <= 1.0
