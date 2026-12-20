from optimal_cache import simulate_optimal

def test_optimal_simulation():
    trace = [1, 2, 3, 1, 4, 1]
    hit_rate = simulate_optimal(trace, capacity=3)
    assert 0.0 <= hit_rate <= 1.0
