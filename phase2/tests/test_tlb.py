import pytest

from vm.tlb import TLB


def test_lookup_miss_counts_a_miss():
    tlb = TLB(4)
    assert tlb.lookup(7) is None
    assert (tlb.hits, tlb.misses) == (0, 1)


def test_lookup_hit_returns_the_frame():
    tlb = TLB(4)
    tlb.insert(7, 3)
    assert tlb.lookup(7) == 3
    assert tlb.hits == 1


def test_hit_rate_is_hits_over_accesses():
    tlb = TLB(4)
    tlb.insert(1, 0)
    tlb.lookup(1)
    tlb.lookup(2)
    assert tlb.hit_rate == 0.5


def test_lru_entry_leaves_first():
    tlb = TLB(2)
    tlb.insert(1, 0)
    tlb.insert(2, 1)
    tlb.lookup(1)          # page 1 is now the most recent
    tlb.insert(3, 2)       # page 2 is the least recent
    assert tlb.lookup(2) is None
    assert tlb.lookup(1) == 0


def test_insert_reports_the_page_it_dropped():
    tlb = TLB(1)
    tlb.insert(1, 0)
    assert tlb.insert(2, 1) == 1


def test_invalidate_removes_the_entry():
    tlb = TLB(4)
    tlb.insert(5, 2)
    assert tlb.invalidate(5) is True
    assert tlb.lookup(5) is None


def test_invalidate_of_absent_page_is_false():
    assert TLB(4).invalidate(5) is False


def test_invalidate_counts():
    tlb = TLB(4)
    tlb.insert(5, 2)
    tlb.invalidate(5)
    assert tlb.invalidations == 1


def test_flush_empties_the_tlb():
    tlb = TLB(4)
    tlb.insert(1, 0)
    tlb.insert(2, 1)
    assert tlb.flush() == 2
    assert len(tlb) == 0


def test_zero_sized_tlb_is_disabled():
    tlb = TLB(0)
    tlb.insert(1, 0)
    assert tlb.lookup(1) is None
    assert len(tlb) == 0


def test_negative_size_is_rejected():
    with pytest.raises(ValueError):
        TLB(-1)
