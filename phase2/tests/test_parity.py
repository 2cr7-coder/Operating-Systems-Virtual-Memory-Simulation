"""The phase 1 files must keep producing their own numbers, and the engine must agree."""

import pytest

from legacy.phase1 import fifo_cache, lru_cache, optimal_cache
from legacy.phase1 import traces as phase1_traces
from vm import AddressConfig, Simulator
from vm.traces import PAGE_SIZE

PAGES = phase1_traces.make_trace(n_unique=50, length=500, seed=42)
TRACE = [page * PAGE_SIZE for page in PAGES]


def engine_hits(policy, frames=10):
    sim = Simulator(AddressConfig(), frames=frames, policy=policy, tlb_size=8)
    sim.run(TRACE)
    return sim.stats.hits


def test_phase1_fifo_still_reports_45_percent():
    assert fifo_cache.simulate_fifo(PAGES, 10) == pytest.approx(0.45)


def test_phase1_lru_still_reports_50_6_percent():
    assert phase1_traces.simulate(lru_cache.LRUCache, PAGES, 10) == pytest.approx(0.506)


def test_phase1_optimal_still_reports_69_6_percent():
    assert optimal_cache.simulate_optimal(PAGES, 10) == pytest.approx(0.696)


@pytest.mark.parametrize("policy,hits", [("FIFO", 225), ("LRU", 253), ("Optimal", 348)])
def test_the_engine_reproduces_every_phase1_hit_count(policy, hits):
    assert engine_hits(policy) == hits
