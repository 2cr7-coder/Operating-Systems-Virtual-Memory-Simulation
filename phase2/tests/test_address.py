import pytest

from vm.address import AddressConfig, level_bits_for, parse_level_bits


@pytest.mark.parametrize("va,page,offset", [
    (0x1A3C, 26, 60),
    (0x0000, 0, 0),
    (0x00FF, 0, 255),
    (0x0100, 1, 0),
    (0xFFFF, 255, 255),
])
def test_split_returns_page_and_offset(va, page, offset):
    config = AddressConfig()
    assert config.split(va) == (page, offset)


def test_offset_is_the_low_byte():
    config = AddressConfig()
    page, offset = config.split(0x1A3C)
    assert offset == 0x3C
    assert page == 0x1A


@pytest.mark.parametrize("frame,offset,pa", [
    (5, 60, 0x053C),
    (0, 0, 0x0000),
    (1, 0x92, 0x0192),
    (2, 0xEC, 0x02EC),
])
def test_physical_address_is_frame_times_page_size_plus_offset(frame, offset, pa):
    config = AddressConfig()
    assert config.physical(frame, offset) == pa


def test_offset_is_not_translated():
    config = AddressConfig()
    _page, offset = config.split(0x1A3C)
    assert config.physical(5, offset) & 0xFF == offset


@pytest.mark.parametrize("levels,bits", [
    (1, (8,)),
    (2, (4, 4)),
    (3, (3, 3, 2)),
    (4, (2, 2, 2, 2)),
])
def test_level_bits_split_the_vpn(levels, bits):
    assert level_bits_for(8, levels) == bits


def test_level_bits_always_add_up():
    for levels in range(1, 9):
        assert sum(level_bits_for(8, levels)) == 8


@pytest.mark.parametrize("spec,bits", [("4+4", (4, 4)), ("8", (8,)), ("3+3+2", (3, 3, 2))])
def test_parse_level_bits(spec, bits):
    assert parse_level_bits(spec) == bits


def test_parse_level_bits_rejects_empty_parts():
    with pytest.raises(ValueError):
        parse_level_bits("4+")


def test_level_bits_must_fill_the_vpn():
    with pytest.raises(ValueError):
        AddressConfig(vpn_bits=8, level_bits=(4, 4, 4))


def test_levels_cannot_exceed_vpn_bits():
    with pytest.raises(ValueError):
        level_bits_for(4, 8)


@pytest.mark.parametrize("page,indices", [
    (26, [1, 10]),
    (0, [0, 0]),
    (255, [15, 15]),
])
def test_two_level_indices(page, indices):
    config = AddressConfig.build(levels=2)
    assert config.indices(page) == indices


def test_three_level_indices_of_page_26():
    config = AddressConfig.build(levels=3)
    assert config.indices(26) == [0, 6, 2]


def test_page_size_follows_offset_bits():
    assert AddressConfig(offset_bits=12).page_size == 4096


def test_address_space_covers_both_fields():
    assert AddressConfig().address_space == 65536


def test_split_rejects_addresses_outside_the_space():
    with pytest.raises(ValueError):
        AddressConfig().split(0x10000)


def test_physical_rejects_offset_beyond_page_size():
    with pytest.raises(ValueError):
        AddressConfig().physical(1, 256)


def test_physical_rejects_negative_frame():
    with pytest.raises(ValueError):
        AddressConfig().physical(-1, 0)
