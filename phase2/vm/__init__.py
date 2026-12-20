"""Virtual memory simulation engine (CET212 phase 2)."""

from .address import AddressConfig, level_bits_for, parse_level_bits
from .pagetable import PageTable
from .tlb import TLB
from .memory import PhysicalMemory, Frame
from .policies import POLICIES, make_policy
from .engine import Simulator, Step
from .traces import make_trace, make_page_trace, PATTERNS, PAGE_SIZE
from .emat import emat_memory_ns, emat_total_ms

__all__ = [
    "AddressConfig", "level_bits_for", "parse_level_bits", "PageTable", "TLB",
    "PhysicalMemory", "Frame", "POLICIES", "make_policy", "Simulator", "Step",
    "make_trace", "make_page_trace", "PATTERNS", "PAGE_SIZE", "emat_memory_ns", "emat_total_ms",
]
