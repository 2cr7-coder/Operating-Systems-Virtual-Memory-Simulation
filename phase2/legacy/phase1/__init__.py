"""Phase 1 of the project, unchanged.

These files are the submitted phase 1 work: three policies over page numbers,
no addresses, no page table, no TLB.  They stay exactly as they were so that the
parity command can prove the phase 2 engine reproduces their numbers.
"""

from . import fifo_cache, lru_cache, optimal_cache, traces  # noqa: F401

__all__ = ["fifo_cache", "lru_cache", "optimal_cache", "traces"]
