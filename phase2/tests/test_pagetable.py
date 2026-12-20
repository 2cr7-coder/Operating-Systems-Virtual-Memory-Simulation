import pytest

from vm.address import AddressConfig
from vm.pagetable import PageTable


def filled(levels=2, pages=49, bits=None):
    config = AddressConfig.build(levels=levels, level_bits=bits)
    table = PageTable(config)
    for page in range(pages):
        table.install(page, page % 10)
    return table


def test_single_level_table_costs_the_whole_index_space():
    table = PageTable(AddressConfig())
    assert table.bytes_allocated == 2048
    assert table.table_count == 1


def test_two_level_table_costs_only_what_was_reached():
    table = filled(levels=2)
    assert table.bytes_allocated == 640


def test_three_level_table_costs_less_again():
    table = filled(levels=3)
    assert table.bytes_allocated == 608



def test_install_then_lookup():
    table = PageTable(AddressConfig.build(levels=2))
    table.install(26, 5)
    assert table.lookup(26) == 5


def test_lookup_of_absent_page_is_none():
    table = PageTable(AddressConfig.build(levels=2))
    assert table.lookup(26) is None


def test_install_replaces_the_mapping():
    table = PageTable(AddressConfig())
    table.install(7, 1)
    table.install(7, 2)
    assert table.lookup(7) == 2
    assert table.entries_used == 1


def test_invalidate_returns_the_frame():
    table = PageTable(AddressConfig())
    table.install(7, 3)
    assert table.invalidate(7) == 3
    assert table.lookup(7) is None


def test_invalidate_of_absent_page_is_none():
    table = PageTable(AddressConfig())
    assert table.invalidate(7) is None


def test_invalidating_one_page_keeps_its_neighbours():
    table = PageTable(AddressConfig.build(levels=2))
    table.install(26, 1)
    table.install(27, 2)
    table.invalidate(26)
    assert table.lookup(27) == 2


def test_pages_in_one_group_share_a_table():
    table = PageTable(AddressConfig.build(levels=2))
    for page in range(16):
        table.install(page, page)
    # root plus one second-level table, all 16 pages in the same L0 entry
    assert table.table_count == 2


def test_a_new_group_allocates_a_new_table():
    table = PageTable(AddressConfig.build(levels=2))
    table.install(0, 0)
    assert table.table_count == 2
    table.install(16, 1)
    assert table.table_count == 3


@pytest.mark.parametrize("page,path", [
    (26, ["L0[1]", "L1[10]"]),
    (0, ["L0[0]", "L1[0]"]),
    (9, ["L0[0]", "L1[9]"]),
])
def test_walk_path_names_every_level(page, path):
    table = PageTable(AddressConfig.build(levels=2))
    assert table.walk(page) == path


def test_walk_path_for_three_levels():
    table = PageTable(AddressConfig.build(levels=3))
    assert table.walk(26) == ["L0[0]", "L1[6]", "L2[2]"]


def test_entries_used_counts_leaf_entries_only():
    table = filled(levels=2, pages=10)
    assert table.entries_used == 10


def test_reset_frees_every_table():
    table = filled(levels=2)
    table.reset()
    assert table.bytes_allocated == 128
    assert table.lookup(1) is None


def test_entry_size_must_be_positive():
    with pytest.raises(ValueError):
        PageTable(AddressConfig(), entry_bytes=0)
