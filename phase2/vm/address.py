"""Virtual address decomposition and physical address construction.

A virtual address is split into a page number (VPN) and an offset.  The offset
is copied through translation untouched; only the page number changes.  The VPN
can itself be split over several page-table levels.
"""

from dataclasses import dataclass


def level_bits_for(vpn_bits, levels):
    """Split ``vpn_bits`` over ``levels`` levels, low levels first (MSB first).

    8 bits over 2 levels -> (4, 4); over 3 levels -> (3, 3, 2);
    over 4 levels -> (2, 2, 2, 2).
    """
    if levels < 1:
        raise ValueError("levels must be >= 1")
    if levels > vpn_bits:
        raise ValueError("levels cannot exceed the number of VPN bits")
    base, extra = divmod(vpn_bits, levels)
    return tuple(base + 1 if i < extra else base for i in range(levels))


def parse_level_bits(spec):
    """Parse a ``4+4`` level specification into a tuple of bit widths."""
    if not spec:
        raise ValueError("level-bits must look like 4+4")
    parts = [p.strip() for p in str(spec).split("+")]
    if any(not p for p in parts):
        raise ValueError(f"bad level-bits specification: {spec!r}")
    bits = tuple(int(p) for p in parts)
    if any(b <= 0 for b in bits):
        raise ValueError("every level needs at least one bit")
    return bits


@dataclass(frozen=True)
class AddressConfig:
    """Sizes and level split of the virtual address space."""

    offset_bits: int = 8
    vpn_bits: int = 8
    level_bits: tuple = (8,)

    def __post_init__(self):
        if self.offset_bits <= 0 or self.vpn_bits <= 0:
            raise ValueError("address widths must be positive")
        if sum(self.level_bits) != self.vpn_bits:
            raise ValueError(
                f"level bits {self.level_bits} do not add up to {self.vpn_bits} VPN bits"
            )
        if any(b <= 0 for b in self.level_bits):
            raise ValueError("every level needs at least one bit")

    @classmethod
    def build(cls, offset_bits=8, vpn_bits=8, levels=1, level_bits=None):
        """Build a config, deriving the level split when only ``levels`` is given."""
        bits = parse_level_bits(level_bits) if level_bits else level_bits_for(vpn_bits, levels)
        return cls(offset_bits=offset_bits, vpn_bits=vpn_bits, level_bits=tuple(bits))

    @property
    def page_size(self):
        return 1 << self.offset_bits

    @property
    def levels(self):
        return len(self.level_bits)

    @property
    def page_count(self):
        return 1 << self.vpn_bits

    @property
    def address_space(self):
        return 1 << (self.vpn_bits + self.offset_bits)

    def split(self, va):
        """Return ``(page, offset)`` for a virtual address."""
        if va < 0 or va >= self.address_space:
            raise ValueError(f"address 0x{va:X} is outside the virtual address space")
        return va >> self.offset_bits, va & (self.page_size - 1)

    def indices(self, page):
        """Return the per-level page-table indices of ``page``, MSB first."""
        if page < 0 or page >= self.page_count:
            raise ValueError(f"page {page} is outside the virtual address space")
        out = []
        shift = self.vpn_bits
        for bits in self.level_bits:
            shift -= bits
            out.append((page >> shift) & ((1 << bits) - 1))
        return out

    def physical(self, frame, offset):
        """Build the physical address from a frame number and an offset."""
        if frame < 0:
            raise ValueError("frame must be non-negative")
        if offset < 0 or offset >= self.page_size:
            raise ValueError("offset does not fit in the page")
        return frame * self.page_size + offset
