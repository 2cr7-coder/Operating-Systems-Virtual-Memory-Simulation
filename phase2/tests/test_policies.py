import pytest

from vm.memory import PhysicalMemory
from vm.policies import (
    POLICIES, Clock, FIFO, LFU, LRU, Optimal, make_policy,
)


def machine(*pages):
    """A memory with one frame per page, loaded in order."""
    memory = PhysicalMemory(len(pages))
    for tick, page in enumerate(pages):
        if page is not None:
            memory.load(memory.frames[tick], page, tick)
    return memory


def test_fifo_evicts_the_oldest_loaded_page():
    memory = machine(4, 5, 6)
    assert FIFO(3).choose_victim(memory, 9) == 0


def test_fifo_ignores_recent_use():
    memory = machine(4, 5, 6)
    memory.touch(memory.frames[0], 8)
    assert FIFO(3).choose_victim(memory, 9) == 0


def test_lru_evicts_the_least_recently_used_page():
    memory = machine(4, 5, 6)
    memory.touch(memory.frames[0], 7)
    memory.touch(memory.frames[1], 8)
    assert LRU(3).choose_victim(memory, 9) == 2


def test_optimal_evicts_the_page_used_farthest_ahead():
    memory = machine(4, 5, 6)
    assert Optimal(3).choose_victim(memory, 0, future=[5, 4, 6]) == 2


def test_optimal_evicts_a_page_never_used_again():
    memory = machine(4, 5, 6)
    assert Optimal(3).choose_victim(memory, 0, future=[5, 6]) == 0


def test_clock_takes_the_first_clear_reference_bit():
    memory = machine(4, 5, 6)
    memory.frames[0].ref = False
    assert Clock(3).choose_victim(memory, 0) == 0


def test_clock_gives_a_referenced_page_a_second_chance():
    memory = machine(4, 5, 6)
    for frame in memory.frames:
        frame.ref = True
    memory.frames[1].ref = False
    victim = Clock(3).choose_victim(memory, 0)
    assert victim == 1
    assert memory.frames[0].ref is False


def test_clock_hand_moves_after_a_choice():
    memory = machine(4, 5, 6)
    memory.frames[0].ref = False
    policy = Clock(3)
    assert policy.choose_victim(memory, 0) == 0
    assert policy.hand == 1


def test_lfu_evicts_the_least_frequent_page():
    memory = machine(4, 5, 6)
    for _ in range(3):
        memory.touch(memory.frames[0], 5)
    memory.touch(memory.frames[1], 5)
    assert LFU(3).choose_victim(memory, 9) == 2


def test_lfu_breaks_ties_by_load_order():
    memory = machine(4, 5, 6)
    assert LFU(3).choose_victim(memory, 9) == 0


@pytest.mark.parametrize("name", ["fifo", "lru", "optimal", "clock", "lfu"])
def test_make_policy_builds_every_policy(name):
    policy = make_policy(name, 4)
    assert policy.frames == 4
    assert policy.name.lower() == name


def test_make_policy_is_case_insensitive():
    assert make_policy("LRU", 2).name == "LRU"


def test_unknown_policy_is_rejected():
    with pytest.raises(ValueError):
        make_policy("mru", 2)


@pytest.mark.parametrize("policy_cls", [FIFO, LRU, Optimal, Clock, LFU])
def test_a_policy_needs_at_least_one_frame(policy_cls):
    with pytest.raises(ValueError):
        policy_cls(0)


@pytest.mark.parametrize("policy_cls", [FIFO, Clock])
def test_a_single_frame_machine_always_returns_frame_zero(policy_cls):
    memory = machine(4)
    assert policy_cls(1).choose_victim(memory, 1, future=[]) == 0
