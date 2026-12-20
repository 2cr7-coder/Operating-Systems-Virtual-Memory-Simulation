"""The simulator: addresses in, translations and frames out.

One access, in order:

1. split the virtual address into page and offset;
2. ask the TLB;
3. on a TLB miss, walk the page table;
4. on a page-table miss, take a fault: choose a victim, evict it, drop its TLB
   entry, install the new mapping;
5. fill the TLB, update the frame's bookkeeping, and build the physical address.
"""

from dataclasses import dataclass

from .address import AddressConfig
from .memory import PhysicalMemory
from .pagetable import PageTable
from .policies import make_policy
from .tlb import TLB


@dataclass
class Step:
    """One access, with everything the trace printout shows."""

    index: int
    va: int
    page: int
    offset: int
    tlb_hit: bool
    walk: list
    fault: bool
    frame: int
    pa: int
    evicted: int = None
    dirty_evicted: bool = False


@dataclass
class Stats:
    accesses: int = 0
    hits: int = 0
    faults: int = 0
    evictions: int = 0
    dirty_writebacks: int = 0
    tlb_hits: int = 0
    tlb_misses: int = 0
    writes: int = 0

    @property
    def hit_rate(self):
        return self.hits / self.accesses if self.accesses else 0.0

    @property
    def fault_rate(self):
        return self.faults / self.accesses if self.accesses else 0.0

    @property
    def tlb_hit_rate(self):
        total = self.tlb_hits + self.tlb_misses
        return self.tlb_hits / total if total else 0.0

    def as_dict(self):
        return {
            "accesses": self.accesses,
            "hits": self.hits,
            "faults": self.faults,
            "hit_rate": self.hit_rate,
            "fault_rate": self.fault_rate,
            "evictions": self.evictions,
            "dirty_writebacks": self.dirty_writebacks,
            "tlb_hits": self.tlb_hits,
            "tlb_misses": self.tlb_misses,
            "tlb_hit_rate": self.tlb_hit_rate,
            "writes": self.writes,
        }


class Simulator:
    """One address space, one physical memory, one policy, one TLB."""

    def __init__(self, config=None, frames=10, policy="lru", tlb_size=8, entry_bytes=8):
        self.config = config or AddressConfig()
        self.memory = PhysicalMemory(frames)
        self.page_table = PageTable(self.config, entry_bytes=entry_bytes)
        self.policy = make_policy(policy, frames)
        self.tlb = TLB(tlb_size)
        self.stats = Stats()
        self.steps = []

    # -- access ------------------------------------------------------------
    def access(self, va, write=False, future=None):
        """Run one access and return its :class:`Step`."""
        stats = self.stats
        tick = stats.accesses
        stats.accesses += 1
        if write:
            stats.writes += 1

        page, offset = self.config.split(va)
        step = Step(index=tick, va=va, page=page, offset=offset,
                    tlb_hit=False, walk=[], fault=False, frame=-1, pa=-1)

        frame_index = self.tlb.lookup(page)
        if frame_index is not None:
            step.tlb_hit = True
            stats.tlb_hits += 1
            frame = self.memory.frames[frame_index]
            stats.hits += 1
        else:
            stats.tlb_misses += 1
            step.walk = self.page_table.walk(page)
            frame_index = self.page_table.lookup(page)
            if frame_index is None:
                step.fault = True
                stats.faults += 1
                frame = self._fault(page, tick, future, step)
            else:
                frame = self.memory.frames[frame_index]
                stats.hits += 1
            self.tlb.insert(page, frame.index)

        self.memory.touch(frame, tick, write=write)
        self.policy.on_access(frame.index, page, tick)
        step.frame = frame.index
        step.pa = self.config.physical(frame.index, offset)
        self.steps.append(step)
        return step

    def _fault(self, page, tick, future, step):
        stats = self.stats
        frame = self.memory.free_frame()
        if frame is None:
            victim = self.policy.choose_victim(self.memory, tick, future)
            frame = self.memory.frames[victim]
            dirty = frame.dirty
            evicted_page = self.memory.evict(frame)
            self.page_table.invalidate(evicted_page)
            self.tlb.invalidate(evicted_page)
            self.policy.on_evict(victim, evicted_page, tick)
            stats.evictions += 1
            step.evicted = evicted_page
            if dirty:
                stats.dirty_writebacks += 1
                step.dirty_evicted = True
        self.memory.load(frame, page, tick)
        self.page_table.install(page, frame.index)
        self.policy.on_load(frame.index, page, tick)
        return frame

    # -- batch -------------------------------------------------------------
    def run(self, trace, writes=None):
        """Run a whole trace (list of virtual addresses)."""
        pages = [self.config.split(va)[0] for va in trace]
        optimal = getattr(self.policy, "name", "") == "Optimal"
        for i, va in enumerate(trace):
            write = bool(writes[i]) if writes else False
            future = pages[i + 1:] if optimal else None
            self.access(va, write=write, future=future)
        return self.stats

    # -- views -------------------------------------------------------------
    @property
    def page_table_bytes(self):
        return self.page_table.bytes_allocated

    def frame_table(self):
        return self.memory.snapshot()

    def summary(self):
        data = self.stats.as_dict()
        data["page_table_bytes"] = self.page_table_bytes
        data["page_table_tables"] = self.page_table.table_count
        data["frames"] = self.memory.capacity
        data["policy"] = self.policy.name
        data["tlb_size"] = self.tlb.size
        data["levels"] = self.config.levels
        data["level_bits"] = list(self.config.level_bits)
        return data
