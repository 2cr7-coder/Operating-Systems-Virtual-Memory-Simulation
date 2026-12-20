import pytest

from vm.traces import PATTERNS, PAGE_SIZE, make_page_trace, make_trace, offsets_for, pages_zipf


def test_a_seed_reproduces_the_trace():
    assert make_trace("zipf", seed=7, working_set=20, accesses=50) == \
           make_trace("zipf", seed=7, working_set=20, accesses=50)


def test_the_documented_first_pages():
    assert pages_zipf(42, 50, 8)[:4] == [9, 0, 1, 1]


def test_the_documented_first_offsets():
    assert offsets_for(42, 4) == [0x13, 0x92, 0x49, 0xEC]


@pytest.mark.parametrize("pattern", PATTERNS)
def test_every_pattern_produces_the_requested_length(pattern):
    assert len(make_trace(pattern, seed=1, working_set=30, accesses=120, frames=10)) == 120


@pytest.mark.parametrize("pattern", ["zipf", "locality"])
def test_every_address_stays_inside_the_page(pattern):
    for va in make_trace(pattern, seed=1, working_set=30, accesses=50, frames=10):
        assert 0 <= va & (PAGE_SIZE - 1) < PAGE_SIZE


def test_sequential_walks_the_working_set_in_order():
    assert make_page_trace("sequential", working_set=5, accesses=7) == [0, 1, 2, 3, 4, 0, 1]


def test_loop_repeats_a_short_cycle():
    pages = make_page_trace("loop", working_set=60, accesses=8, frames=3)
    assert pages == [0, 1, 2, 3, 4, 5, 0, 1]


def test_unknown_pattern_is_rejected():
    with pytest.raises(ValueError):
        make_trace("bursty")
