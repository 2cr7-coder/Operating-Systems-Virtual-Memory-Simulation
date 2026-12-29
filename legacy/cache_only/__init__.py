"""The earlier cache-only version, unchanged.

These files are the first version of the project: three policies over page
numbers, no addresses, no page table, no TLB.  They stay exactly as they were so
that the parity command can prove this engine reproduces their numbers.
"""

from . import fifo_cache, lru_cache, optimal_cache, traces  # noqa: F401

__all__ = ["fifo_cache", "lru_cache", "optimal_cache", "traces"]
