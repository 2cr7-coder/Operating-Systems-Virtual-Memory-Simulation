import pytest

from vm.emat import breakdown, emat_fault_ms, emat_memory_ns, emat_total_ms


def test_walk_cost_without_a_tlb():
    assert emat_memory_ns(0.0, 100.0, levels=2, hit_rate=0.0) == 300.0


def test_tlb_lookup_is_paid_on_every_access():
    assert emat_memory_ns(1.0, 100.0, levels=2, hit_rate=0.0) == 301.0


def test_a_hit_replaces_the_walk_with_one_access():
    assert emat_memory_ns(1.0, 100.0, levels=2, hit_rate=1.0) == 101.0


def test_the_documented_tlb_gain():
    assert round(emat_memory_ns(1.0, 100.0, levels=2, hit_rate=0.452), 1) == 210.6


def test_fault_cost_per_access():
    assert emat_fault_ms(247, 500, 8.0) == pytest.approx(3.952)


def test_dirty_writeback_adds_to_the_fault_cost():
    assert emat_fault_ms(10, 100, 8.0, dirty_evictions=5, writeback_ms=4.0) == pytest.approx(1.0)


def test_total_emat_of_the_documented_run():
    total = emat_total_ms(1.0, 100.0, levels=2, hit_rate=0.452, faults=247, accesses=500)
    assert round(total, 2) == 3.95
