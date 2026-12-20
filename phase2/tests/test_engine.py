import pytest

from vm.address import AddressConfig
from vm.engine import Simulator
from vm.traces import PAGE_SIZE, make_trace


def run(trace, frames=10, policy="lru", tlb_size=8, config=None):
    sim = Simulator(config or AddressConfig(), frames=frames, policy=policy,
                    tlb_size=tlb_size)
    sim.run(trace)
    return sim


def test_translation_builds_the_physical_address():
    sim = Simulator(AddressConfig.build(levels=2), frames=6, policy="lru")
    for page in range(5):
        sim.access(page * PAGE_SIZE)
    step = sim.access(0x1A3C)
    assert (step.page, step.offset, step.frame, step.pa) == (26, 60, 5, 0x053C)


def test_first_access_to_a_page_is_a_fault():
    sim = Simulator(AddressConfig(), frames=2)
    assert sim.access(0x0100).fault is True


def test_second_access_to_a_page_is_a_hit():
    sim = Simulator(AddressConfig(), frames=2)
    sim.access(0x0100)
    step = sim.access(0x0107)
    assert step.fault is False
    assert step.pa == 0x0007


def test_a_tlb_hit_does_not_walk_the_page_table():
    sim = Simulator(AddressConfig(), frames=2, tlb_size=4)
    sim.access(0x0100)
    step = sim.access(0x0101)
    assert step.tlb_hit is True
    assert step.walk == []


def test_a_tlb_miss_reports_the_walk():
    sim = Simulator(AddressConfig.build(levels=2), frames=2, tlb_size=4)
    step = sim.access(16 * PAGE_SIZE)      # page 16 -> L0[1], L1[0]
    assert step.walk == ["L0[1]", "L1[0]"]


def test_eviction_drops_the_stale_tlb_entry():
    """[0, 1, 0, 2, 0] with 2 frames: the last access must not trust the old entry."""
    trace = [0, 1, 0, 2, 0]
    sim = Simulator(AddressConfig(), frames=2, policy="fifo", tlb_size=4)
    sim.run([page * PAGE_SIZE for page in trace])
    last = sim.steps[-1]
    assert last.fault is True
    assert sim.stats.faults == 4
    assert sim.tlb.invalidations == 2


def test_page_table_always_agrees_with_the_frames():
    sim = Simulator(AddressConfig.build(levels=2), frames=5, policy="lru")
    trace = make_trace("zipf", seed=3, working_set=30, accesses=200)
    for va in trace:
        sim.access(va)
        for frame in sim.memory.frames:
            if frame.page is not None:
                assert sim.page_table.lookup(frame.page) == frame.index


def test_stats_add_up():
    sim = run(make_trace("zipf", seed=1, working_set=20, accesses=100))
    stats = sim.stats
    assert stats.hits + stats.faults == stats.accesses == 100
    assert stats.tlb_hits + stats.tlb_misses == 100


def test_a_capacity_above_the_working_set_faults_once_per_page():
    trace = make_trace("zipf", seed=1, working_set=10, accesses=200)
    sim = run(trace, frames=32)
    assert sim.stats.faults == 10


def test_one_frame_faults_on_every_page_change():
    trace = make_trace("sequential", seed=1, working_set=10, accesses=50)
    sim = run(trace, frames=1)
    assert sim.stats.faults == 50


def test_optimal_is_never_worse_than_the_others():
    trace = make_trace("zipf", seed=5, working_set=40, accesses=300)
    optimal = run(trace, policy="optimal").stats.faults
    for policy in ("fifo", "lru", "clock", "lfu"):
        assert optimal <= run(trace, policy=policy).stats.faults


def test_the_page_table_is_a_cost_and_not_a_policy():
    trace = make_trace("zipf", seed=42, working_set=50, accesses=500)
    faults = {levels: run(trace, config=AddressConfig.build(levels=levels)).stats.faults
              for levels in (1, 2, 3, 4)}
    assert len(set(faults.values())) == 1


def test_the_tlb_never_beats_the_page_hit_rate():
    trace = make_trace("zipf", seed=42, working_set=50, accesses=500)
    for size in (1, 2, 4, 8, 16, 32):
        sim = run(trace, tlb_size=size)
        assert sim.stats.tlb_hit_rate <= sim.stats.hit_rate + 1e-9


@pytest.mark.parametrize("policy,faults", [
    ("fifo", 275), ("lru", 247), ("optimal", 152), ("clock", 252), ("lfu", 209),
])
def test_the_documented_fault_counts(policy, faults):
    trace = make_trace("zipf", seed=42, working_set=50, accesses=500)
    assert run(trace, policy=policy).stats.faults == faults


def test_clock_lands_between_lru_and_fifo():
    trace = make_trace("zipf", seed=42, working_set=50, accesses=500)
    lru = run(trace, policy="lru").stats.faults
    clock = run(trace, policy="clock").stats.faults
    fifo = run(trace, policy="fifo").stats.faults
    assert lru < clock < fifo
