import pytest

from vm.memory import PhysicalMemory


def test_free_frames_come_in_order():
    memory = PhysicalMemory(3)
    assert memory.free_frame().index == 0
    memory.load(memory.frames[0], 1, 0)
    assert memory.free_frame().index == 1
    memory.load(memory.frames[1], 2, 1)
    assert memory.free_frame().index == 2


def test_full_memory_has_no_free_frame():
    memory = PhysicalMemory(2)
    memory.load(memory.frames[0], 1, 0)
    memory.load(memory.frames[1], 2, 1)
    assert memory.full is True
    assert memory.free_frame() is None


def test_resident_finds_the_frame():
    memory = PhysicalMemory(2)
    memory.load(memory.frames[1], 9, 0)
    assert memory.resident(9).index == 1
    assert memory.resident(8) is None


def test_load_sets_the_frame_fields():
    memory = PhysicalMemory(1)
    frame = memory.load(memory.frames[0], 4, 7)
    assert (frame.page, frame.loaded, frame.last, frame.ref) == (4, 7, 7, True)


def test_load_resets_the_access_count():
    memory = PhysicalMemory(1)
    frame = memory.load(memory.frames[0], 4, 7)
    assert frame.accesses == 0


def test_touch_updates_last_and_count():
    memory = PhysicalMemory(1)
    frame = memory.load(memory.frames[0], 4, 0)
    memory.touch(frame, 5)
    assert (frame.last, frame.accesses) == (5, 1)


def test_write_sets_the_dirty_bit():
    memory = PhysicalMemory(1)
    frame = memory.load(memory.frames[0], 4, 0)
    memory.touch(frame, 1, write=True)
    assert frame.dirty is True


def test_evict_clears_the_frame_and_returns_the_page():
    memory = PhysicalMemory(1)
    frame = memory.load(memory.frames[0], 4, 0)
    assert memory.evict(frame) == 4
    assert frame.page is None
    assert frame.loaded == -1


def test_capacity_must_be_positive():
    with pytest.raises(ValueError):
        PhysicalMemory(0)
